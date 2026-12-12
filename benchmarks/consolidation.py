"""Measure setter, refresh, representation and offscreen frame costs."""

import argparse
import json
from collections import Counter
from contextlib import ExitStack
from functools import partial, wraps
from hashlib import sha256
from operator import delitem, setitem
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import ifcopenshell
import numpy as np
import pygfx as gfx
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _graphics, _models, _viewport
from rebimboca._ifc_importer import extract, organize

FRACTIONS = {
    "one": 0,
    "1%": 0.01,
    "10%": 0.1,
    "50%": 0.5,
    "99%": 0.99,
}
STAGES = (
    (bim.Scene, "_on_change", "notification"),
    (bim.Scene, "_refresh", "refresh"),
    (bim.Scene, "_mesh_inputs", "inputs"),
    (_graphics.Graphics, "sync", "sync"),
    (_graphics.Graphics, "_groups", "resolution"),
    (_graphics, "_subset", "derived_geometry"),
)


def elapsed(start):
    return (perf_counter() - start) * 1000


def record_call(timers, owner, name, stage):
    original = getattr(owner, name)

    @wraps(original)
    def timed(*args, **kwargs):
        start = perf_counter()
        result = original(*args, **kwargs)
        # The generator's resolution work runs during consumption.
        if stage == "resolution":
            result = tuple(result)
        timers[stage] += elapsed(start)
        return result

    return patch.object(owner, name, timed)


def read_extraction(path, cache, threads):
    start = perf_counter()
    source = ifcopenshell.open(path)
    read_ms = elapsed(start)
    if cache is None:
        start = perf_counter()
        data = extract(source, threads=threads)
        return source, data, read_ms, elapsed(start)

    with np.load(cache) as arrays:
        data = {key: arrays[key] for key in arrays}
    meta = json.loads(cache.with_suffix(".json").read_text())
    data["styles"] = tuple((key, tuple(rgba)) for key, rgba in meta["styles"])
    return source, data, read_ms, meta["extract_ms"]


def select_targets(source, data, cases):
    """Choose reproducible IFC keys outside the timed operations."""
    ids = np.unique(data["element_ids"])
    rng = np.random.default_rng(273)
    ids = rng.permutation(ids)
    cases = set(cases)
    targets = {}
    for label, fraction in FRACTIONS.items():
        if label in cases:
            size = max(1, round(len(ids) * fraction))
            entities = [source.by_id(int(step_id)) for step_id in ids[:size]]
            targets[label] = (entities[0] if size == 1 else entities, size)
    if "source" in cases:
        targets["source"] = source, len(ids)
    if "style" in cases:
        eligible = [
            (int(np.count_nonzero(data["style_ids"] == row)), step_id, row)
            for row, (step_id, _) in enumerate(data["styles"])
            if step_id is not None
        ]
        if eligible:
            _, step_id, row = max(eligible)
            elements = np.unique(data["element_ids"][data["style_ids"] == row])
            targets["style"] = source.by_id(step_id), len(elements)
    return targets


def draw(scenes):
    for scene in scenes:
        canvas = scene._viewport._canvas
        if canvas.draw() is None:
            raise RuntimeError("Offscreen canvas did not produce a bitmap")


def measurement(scenes, timers, label, count, operation, gpu, action):
    timers.clear()
    begin = perf_counter()
    action()
    wall_ms = elapsed(begin)
    notification = timers["notification"]
    refresh = timers["refresh"]
    sync = timers["sync"]
    resolution = timers["resolution"]
    subset = timers["derived_geometry"]
    result = {
        "case": label,
        "elements": count,
        "operation": operation,
        "wall_ms": wall_ms,
        "descriptor_before_notify_ms": max(0, wall_ms - notification),
        "propagation_ms": max(0, notification - refresh),
        "mesh_inputs_ms": timers["inputs"],
        "sync_ms": sync,
        "groups_resolution_ms": resolution,
        "subset_geometry_ms": subset,
        "remaining_sync_ms": max(0, sync - resolution - subset),
        "meshes": [len(s._viewport._graphics.meshes) for s in scenes],
        "faces_drawable": [
            sum(
                mesh.geometry.indices.nitems
                for mesh in s._viewport._graphics.meshes.values()
                if mesh.visible
            )
            for s in scenes
        ],
    }
    if gpu:
        start = perf_counter()
        draw(scenes)
        result["offscreen_frame_ms"] = elapsed(start)
    return result


def exercise(scenes, mapping, targets, args, baseline):
    timers = Counter()
    gpu_backend = None
    first, second = (
        gfx.MeshPhongMaterial(color=color, pick_write=True)
        for color in ("#b3744a", "#5592b5")
    )
    available = [
        (owner, name, stage)
        for owner, name, stage in STAGES
        if hasattr(owner, name)
    ]
    with ExitStack() as stack:
        for owner, name, stage in available:
            stack.enter_context(record_call(timers, owner, name, stage))
        start = perf_counter()
        for scene in scenes:
            scene.show()
        opening_ms = elapsed(start)
        first_frame = None
        if args.gpu:
            start = perf_counter()
            draw(scenes)
            first_frame = elapsed(start)
            draw(scenes)
            gpu_backend = dict(gfx.renderers.wgpu.get_shared().adapter.info)
        timings = []
        for index in range(args.repeats):
            for label, (keys, count) in targets.items():
                operations = (
                    [
                        ("hide", setitem, (keys, False)),
                        ("restore", delitem, (keys,)),
                    ]
                    if args.visible
                    else [
                        ("assign", setitem, (keys, first)),
                        ("replace", setitem, (keys, second)),
                        ("reaffirm", setitem, (keys, second)),
                        ("delete", delitem, (keys,)),
                    ]
                )
                for operation, perform, arguments in operations:
                    result = measurement(
                        scenes,
                        timers,
                        label,
                        count,
                        operation,
                        args.gpu,
                        partial(perform, mapping, *arguments),
                    )
                    timings.append({"repeat": index, **result})
                if label == "source" and baseline is not None:
                    mapping[keys] = baseline
        return {
            "show_ms": opening_ms,
            "first_offscreen_frame_ms": first_frame,
            "adapter": gpu_backend,
            "samples": timings,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--size", type=int, default=200)
    parser.add_argument("--scenes", type=int, default=1)
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--visible", action="store_true")
    parser.add_argument("--original-appearance", action="store_true")
    parser.add_argument(
        "--cases",
        nargs="+",
        choices=[*FRACTIONS, "style", "source"],
        default=["one", "1%", "10%", "50%", "99%", "style", "source"],
    )
    args = parser.parse_args()

    source, data, read_ms, extract_ms = read_extraction(
        args.file, args.cache, args.threads
    )
    start = perf_counter()
    geometries = organize(data, "aggregate")
    organize_ms = elapsed(start)
    targets = select_targets(source, data, args.cases)
    model = bim.Scene(source)
    base = gfx.MeshPhongMaterial(color="#b6bfca", pick_write=True)
    if not args.original_appearance:
        model.material[source] = base
    scenes = [model, *(model.derive() for _ in range(args.scenes - 1))]
    mapping = model.visible if args.visible else model.material

    class Canvas(RenderCanvas):
        def __init__(self, **kwargs):
            kwargs["size"] = (args.size, args.size)
            super().__init__(**kwargs)

    with ExitStack() as stack:
        stack.enter_context(patch.object(_viewport, "RenderCanvas", Canvas))
        stack.enter_context(
            patch.object(
                _viewport.gfx, "OrbitController", lambda *a, **kw: None
            )
        )
        stack.enter_context(
            patch.dict(
                _models._converters, {ifcopenshell.file: lambda _: geometries}
            )
        )
        if not args.gpu:
            stack.enter_context(
                patch.object(
                    _viewport.gfx, "WgpuRenderer", lambda canvas: canvas
                )
            )
        try:
            result = exercise(
                scenes,
                mapping,
                targets,
                args,
                None if args.original_appearance or args.visible else base,
            )
        finally:
            for scene in scenes:
                scene.close()
    package = Path(bim.__file__).parent
    args.output.write_text(
        json.dumps(
            {
                "source": args.file.name,
                "parameters": {
                    k: v.name if isinstance(v, Path) else v
                    for k, v in vars(args).items()
                },
                "code_sha256": {
                    path.name: sha256(path.read_bytes()).hexdigest()
                    for path in sorted(package.glob("*.py"))
                },
                "elements": len(np.unique(data["element_ids"])),
                "faces": len(data["indices"]),
                "read_ms": read_ms,
                "extract_ms": extract_ms,
                "organize_ms": organize_ms,
                **result,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
