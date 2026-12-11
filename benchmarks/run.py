"""Measure three IFC layouts using the same Rebimboca scene pipeline.

Run with: poetry run python -m benchmarks.run --help
"""

import argparse
import gc
import json
import math
import platform
from collections import Counter
from functools import partial, wraps
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import ifcopenshell
import numpy as np
import pygfx as gfx
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _models, _viewport
from rebimboca._graphics import Graphics
from rebimboca._ifc_importer import extract, organize

LAYOUTS = ("aggregate", "style", "element")


def timed(action):
    started = perf_counter()
    result = action()
    return result, (perf_counter() - started) * 1e3


def percentiles(samples):
    median, p95, p99 = np.percentile(samples, [50, 95, 99]).tolist()
    return {"median_ms": median, "p95_ms": p95, "p99_ms": p99}


def process_memory():
    """Return process-wide Linux RSS and lifetime high-water mark."""
    path = Path("/proc/self/status")
    if not path.is_file():
        return {}
    wanted = {"VmRSS": "rss_kib", "VmHWM": "peak_rss_kib"}
    return {
        wanted[key]: int(value.split()[0])
        for line in path.read_text().splitlines()
        for key, _, value in [line.partition(":")]
        if key in wanted
    }


def cpu_model():
    path = Path("/proc/cpuinfo")
    if path.is_file():
        for line in path.read_text().splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "model name":
                return value.strip()
    return platform.processor() or None


def source_digests():
    package = Path(bim.__file__).parent
    return {
        p.name: sha256(p.read_bytes()).hexdigest()
        for p in sorted(package.glob("*.py"))
    }


def describe(source, extracted):
    counts = Counter(extracted["style_ids"].tolist())
    return {
        "schema": source.schema_identifier,
        "elements": len(np.unique(extracted["element_ids"])),
        "vertices": len(extracted["positions"]),
        "faces": len(extracted["indices"]),
        "source_style_table_entries": len(extracted["styles"]),
        "source_styles_used": len(counts) - (-1 in counts),
        "unstyled_faces": counts[-1],
    }


def load(path, threads):
    source, read_ms = timed(lambda: ifcopenshell.open(path))
    extracted, extract_ms = timed(lambda: extract(source, threads=threads))
    return source, extracted, {"read_ms": read_ms, "extract_ms": extract_ms}


def distributions(ids, count, seed):
    """Assign each style at least once using a seeded permutation."""
    if not 1 <= count <= len(ids):
        raise ValueError(f"Need 1 to {len(ids)} assignments, got {count}")
    values = np.arange(len(ids), dtype=np.int32) % count
    return np.random.default_rng(seed).permutation(values)


def synthetic_styles(extracted, count, seed):
    if count is None:
        return extracted
    ids, index = np.unique(extracted["element_ids"], return_inverse=True)
    labels = distributions(ids, count, seed)
    return {
        **extracted,
        "style_ids": labels[index],
        "styles": ((None, (0.75, 0.75, 0.75, 1.0)),) * count,
    }


def retained_array_bytes(arrays):
    storage = {}
    for array in arrays:
        while isinstance(array.base, np.ndarray):
            array = array.base
        storage[id(array)] = array.nbytes
    return sum(storage.values())


def mesh_resources(viewports, geometries):
    """Count unique Python resources held by the viewports."""
    meshes = [
        mesh for vp in viewports for mesh in vp._graphics.meshes.values()
    ]
    geometries = set(geometries) | {mesh.geometry for mesh in meshes}
    buffers = {
        buffer
        for geometry in geometries
        for name in ("positions", "normals", "indices", "colors", "texcoords")
        if isinstance(buffer := getattr(geometry, name, None), gfx.Buffer)
    }
    metadata = (
        array
        for geometry in geometries
        for array in getattr(geometry, "_rebimboca", {}).values()
        if isinstance(array, np.ndarray)
    )
    face_maps = (
        faces
        for vp in viewports
        for _, _, faces in vp._graphics._regions.values()
        if faces is not None
    )
    return {
        "geometry_objects": len(geometries),
        "meshes_total": len(meshes),
        "meshes_per_scene": [len(vp._graphics.meshes) for vp in viewports],
        "mesh_materials": len({id(mesh.material) for mesh in meshes}),
        "unique_buffers": len(buffers),
        "buffer_bytes": sum(buffer.nbytes for buffer in buffers),
        "face_metadata_bytes": retained_array_bytes(metadata),
        "derived_face_map_bytes": retained_array_bytes(face_maps),
    }


def groups(source, ids, count, seed):
    labels = distributions(ids, count, seed)
    return [
        [source.by_id(int(i)) for i in ids[labels == label]]
        for label in range(count)
    ]


def assign_palette(scene, source, group_list, palette):
    if len(palette) == 1:
        scene.material[source] = palette[0]
    elif palette:
        scene.material = {
            entity: material
            for group, material in zip(group_list, palette, strict=True)
            for entity in group
        }


def independent_camera(viewport, center, radius, angle):
    offset = np.array([math.cos(angle), math.sin(angle), 0.65]) * radius
    viewport.camera.local.position = center + offset
    viewport.camera.world.reference_up = (0, 0, 1)
    viewport.camera.look_at(center)


def orbit(viewports, positions, warmup, frames):
    lower, upper = positions.min(axis=0), positions.max(axis=0)
    center = (lower + upper) / 2
    radius = float(np.linalg.norm(upper - lower)) * 1.35
    times = []
    for index in range(-warmup, frames):
        angle = 2 * math.pi * index / frames
        for vp in viewports:
            independent_camera(vp, center, radius, angle)
        _, duration = timed(lambda: draw_all(viewports))
        if index >= 0:
            times.append(duration)
    return times


def draw_all(viewports):
    images = [vp._canvas.draw() for vp in viewports]
    if any(image is None for image in images):
        raise RuntimeError("Offscreen canvas did not produce a bitmap")
    return images


def pick_sample(viewport, source, extracted):
    """Read known visible pixels through pygfx and resolve STEP ids."""
    bitmap = viewport._canvas.draw()
    if bitmap is None:
        raise RuntimeError("Missing picking frame")
    height, width = bitmap.shape[:2]
    candidates = np.argwhere(np.any(bitmap[..., :3] != 255, axis=-1))
    samples = []
    stride = max(1, len(candidates) // 24)
    for y, x in candidates[::stride][:24]:
        if x >= width or y >= height:
            continue
        info, pick_ms = timed(
            partial(viewport._renderer.get_pick_info, (int(x), int(y)))
        )
        hit, resolve_ms = timed(partial(viewport._graphics.pick_info, info))
        if hit is None:
            continue
        face = hit["original_face"]
        element_id = hit["element_id"]
        if (
            hit["source"] is not source
            or extracted["element_ids"][face] != element_id
            or extracted["item_ids"][face] != hit["item_id"]
        ):
            raise AssertionError("Picked face does not match extraction")
        samples.append(
            {
                "pixel": [int(x), int(y)],
                "local_face": hit["face_index"],
                "source_face": face,
                "element_id": element_id,
                "ifc_class": hit["entity"].is_a(),
                "pick_ms": pick_ms,
                "resolve_ms": resolve_ms,
            }
        )
    return samples


def edit_samples(scene, source, ids, viewports, sync, args):
    rng = np.random.default_rng(args.seed)
    replacement = gfx.MeshPhongMaterial(color="#d67547", pick_write=True)
    updates = []
    for fraction in args.fractions:
        count = max(1, round(fraction * len(ids)))
        entities = [
            source.by_id(int(step_id))
            for step_id in rng.choice(ids, size=count, replace=False)
        ]
        before = scene._declared.get("material", {}).copy()
        for operation, action in (
            (
                "assign",
                partial(scene.material.__setitem__, entities, replacement),
            ),
            (
                "replace",
                partial(
                    scene.material.__setitem__,
                    entities,
                    gfx.MeshPhongMaterial(color="#5783c1", pick_write=True),
                ),
            ),
            (
                "reaffirm",
                lambda entities=entities: scene.material.__setitem__(
                    entities, scene.material[entities[0]]
                ),
            ),
            ("delete", partial(scene.material.__delitem__, entities)),
        ):
            previous_sync = len(sync)
            _, update_ms = timed(action)
            sample = {
                "elements": count,
                "operation": operation,
                "update_ms": update_ms,
                "mesh_sync_ms": sum(sync[previous_sync:]),
            }
            if not args.cpu_only:
                _, sample["frame_ms"] = timed(lambda: draw_all(viewports))
            updates.append(sample)
        scene.material = before
    style_ids = {
        step_id
        for geometry in _models.get_geometries(source)
        for step_id, _ in geometry._rebimboca["styles"]
        if step_id is not None
    }
    if style_ids:
        style = source.by_id(min(style_ids))
        previous_sync = len(sync)
        _, update_ms = timed(
            lambda: scene.material.__setitem__(style, replacement)
        )
        sample = {
            "operation": "remap_style",
            "update_ms": update_ms,
            "mesh_sync_ms": sum(sync[previous_sync:]),
        }
        if not args.cpu_only:
            _, sample["frame_ms"] = timed(lambda: draw_all(viewports))
        updates.append(sample)
        del scene.material[style]
    meshes = viewports[-1]._graphics.meshes
    if meshes:
        material = next(iter(meshes.values())).material
        previous_color = material.color
        _, mutate_ms = timed(partial(setattr, material, "color", "#598fa1"))
        _, reshow_ms = timed(scene.show)
        sample = {
            "operation": "mutate_native_material",
            "update_ms": mutate_ms,
            "reshow_ms": reshow_ms,
        }
        if not args.cpu_only:
            _, sample["frame_ms"] = timed(lambda: draw_all(viewports))
        updates.append(sample)
        material.color = previous_color
    return updates


def run_case(source, extracted, geometries, count, args):
    """Measure initialization, warm frames and edits on real scenes."""
    ids = np.unique(extracted["element_ids"])
    scene = bim.Scene(source, background="white")
    scenes = [scene, *(scene.derive() for _ in range(args.scenes - 1))]
    if count:
        split = groups(source, ids, count, args.seed)
        for number, representation in enumerate(scenes):
            color = ("#8496a6", "#637b90", "#9d8a68")[number]
            palette = [
                gfx.MeshPhongMaterial(
                    color=color,
                    wireframe=args.heterogeneous and index % 3 == 1,
                    opacity=0.55
                    if args.heterogeneous and index % 3 == 2
                    else 1,
                    pick_write=True,
                )
                for index in range(count)
            ]
            assign_palette(representation, source, split, palette)

    init = []
    sync = []
    fit = []
    native_init = _viewport.Viewport.__init__
    native_sync = Graphics.sync
    native_fit = _viewport.Viewport.fit

    @wraps(native_init)
    def measured_init(*args, **kwargs):
        _, elapsed = timed(lambda: native_init(*args, **kwargs))
        init.append(elapsed)

    @wraps(native_sync)
    def measured_sync(*args, **kwargs):
        result, elapsed = timed(lambda: native_sync(*args, **kwargs))
        sync.append(elapsed)
        return result

    @wraps(native_fit)
    def measured_fit(*args, **kwargs):
        viewport = args[0]
        if reference_fit:
            _sphere, elapsed = timed(
                partial(
                    viewport.camera.show_object,
                    viewport._graphics.group,
                    view_dir=(-1, 1, -1),
                    up=(0, 0, 1),
                )
            )
        else:
            _, elapsed = timed(lambda: native_fit(*args, **kwargs))
        fit.append(elapsed)

    class Canvas(RenderCanvas):
        def __init__(self, **kwargs):
            super().__init__(**{**kwargs, "size": (args.size, args.size)})

    gpu = not args.cpu_only
    reference_fit = args.reference_fit
    with (
        patch.object(_viewport, "RenderCanvas", Canvas),
        patch.object(
            _viewport.gfx,
            "WgpuRenderer",
            _viewport.gfx.WgpuRenderer if gpu else lambda canvas: canvas,
        ),
        patch.object(_viewport.gfx, "OrbitController", lambda *a, **kw: None),
        patch.object(_viewport.Viewport, "__init__", measured_init),
        patch.object(_viewport.Viewport, "fit", measured_fit),
        patch.object(Graphics, "sync", measured_sync),
    ):
        try:
            _, show_ms = timed(lambda: [s.show() for s in scenes])
            viewports = [s._viewport for s in scenes]
            result = {
                "show_ms": show_ms,
                "viewport_init_ms": list(init),
                "mesh_sync_startup_ms": list(sync),
                "fit_ms": list(fit),
                "first_camera": {
                    "position": viewports[0].camera.world.position.tolist(),
                    "width": viewports[0].camera.width,
                    "height": viewports[0].camera.height,
                },
                "resources": mesh_resources(viewports, geometries),
                "memory_after_show": process_memory(),
            }
            if gpu:
                _, result["first_offscreen_frame_ms"] = timed(
                    lambda: draw_all(viewports)
                )
                frames = orbit(
                    viewports, extracted["positions"], args.warmup, args.frames
                )
                result["orbit_frame_ms"] = frames
                result["orbit_summary"] = percentiles(frames)
                result["offscreen_fps"] = 1e3 / np.mean(frames)
                result["picking"] = pick_sample(
                    viewports[0], source, extracted
                )
            if args.edits:
                result["edits"] = edit_samples(
                    scenes[-1],
                    source,
                    ids,
                    viewports,
                    sync,
                    args,
                )
            _, result["reshow_ms"] = timed(lambda: [s.show() for s in scenes])
            result["memory_after_edits"] = process_memory()
            return result
        finally:
            for current in scenes:
                current.close()


def settings():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--layouts", nargs="+", choices=LAYOUTS, default=LAYOUTS
    )
    parser.add_argument(
        "--materials",
        nargs="+",
        type=int,
        default=[1, 10],
        help="Requested graphical materials (0: IFC originals)",
    )
    parser.add_argument(
        "--original-styles",
        type=int,
        help="Replace IFC styles with this synthetic count",
    )
    parser.add_argument(
        "--style-seed",
        type=int,
        help="Seed the original partition separately from the palette",
    )
    parser.add_argument("--scenes", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--size", type=int, default=240)
    parser.add_argument("--frames", type=int, default=12)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--seed", type=int, default=3781)
    parser.add_argument(
        "--phase", choices=["shared", "complete"], default="shared"
    )
    parser.add_argument("--edits", action="store_true")
    parser.add_argument(
        "--fractions", nargs="+", type=float, default=[0, 0.01, 0.1, 0.5, 1.0]
    )
    parser.add_argument("--heterogeneous", action="store_true")
    parser.add_argument("--cpu-only", action="store_true")
    parser.add_argument(
        "--reference-fit",
        action="store_true",
        help="Use pygfx's mesh-by-mesh fit for comparison",
    )
    args = parser.parse_args()
    if min(args.threads, args.frames, args.repeats, args.size) < 1:
        parser.error("Threads, frames, repetitions and size must be positive")
    if any(not 0 <= fraction <= 1 for fraction in args.fractions):
        parser.error("Selection fractions must be in [0, 1]")
    if args.warmup < 0 or min(args.materials) < 0:
        parser.error("Warmup and material counts must be nonnegative")
    return args


def main():
    args = settings()
    style_seed = args.seed if args.style_seed is None else args.style_seed
    print("Reading and tessellating", args.source.name, flush=True)
    source, original, startup = load(args.source, args.threads)
    extracted = synthetic_styles(original, args.original_styles, style_seed)
    report = {
        "source": {
            "name": args.source.name,
            "file_bytes": args.source.stat().st_size,
            **describe(source, original),
        },
        "experiment": describe(source, extracted),
        "parameters": {
            k: v.name if isinstance(v, Path) else v
            for k, v in vars(args).items()
        },
        "tessellation": {
            "use_world_coords": True,
            "weld_vertices": False,
            "apply_default_materials": False,
            "exclude": ["IfcOpeningElement"],
        },
        "rebimboca_sha256": source_digests(),
        "system": {
            "os": platform.platform(),
            "cpu": cpu_model(),
            "versions": {
                name: version(name)
                for name in (
                    "ifcopenshell",
                    "numpy",
                    "pygfx",
                    "wgpu",
                    "rendercanvas",
                )
            },
            "python": platform.python_version(),
        },
        "initial_input": startup,
        "runs": [],
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    for repetition in range(args.repeats):
        for layout in args.layouts:
            for count in args.materials:
                if args.phase == "complete" and report["runs"]:
                    source, original, startup = load(args.source, args.threads)
                    extracted = synthetic_styles(
                        original, args.original_styles, style_seed
                    )
                gc.collect()
                start_memory = process_memory()
                geometries, organize_ms = timed(
                    partial(organize, extracted, layout)
                )
                converter = {
                    ifcopenshell.file: lambda _source, geometries=geometries: (
                        geometries
                    )
                }
                with patch.dict(_models._converters, converter):
                    result = run_case(
                        source, extracted, geometries, count, args
                    )
                _models._converted.pop(id(source), None)
                sample = {
                    "layout": layout,
                    "repetition": repetition,
                    "requested_materials": count,
                    "input_load": startup if args.phase == "complete" else {},
                    "organize_ms": organize_ms,
                    "memory_before_organize": start_memory,
                    **result,
                }
                report["runs"].append(sample)
                if not args.cpu_only:
                    shared = gfx.renderers.wgpu.get_shared()
                    report["system"]["wgpu_adapter"] = dict(
                        shared.adapter.info
                    )
                args.output.write_text(json.dumps(report, indent=2) + "\n")
                print(layout, count, repetition, "done", flush=True)


if __name__ == "__main__":
    main()
