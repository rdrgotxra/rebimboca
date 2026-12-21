"""Measure IFC mesh layouts in separate processes on one Linux host."""

import argparse
import json
import resource
from pathlib import Path
from statistics import median
from time import perf_counter

import ifcopenshell as ifc
import numpy as np
import pygfx as gfx
from rendercanvas.offscreen import RenderCanvas

from rebimboca._ifc import products, triangulate
from rebimboca._materials import Part
from rebimboca._meshes import Layout, by_material, by_surface


def _parts(shapes, materials):
    return {k: Part(shapes[k], material) for k, material in materials.items()}


def elapsed(start):
    return round(1000 * (perf_counter() - start), 2)


def measure(path, layout, output):
    """Time separate stages and verify actual face picking."""
    data = {"model": path.name, "layout": layout.__name__}
    start = perf_counter()
    model = ifc.open(str(path))
    source = list(products(model))
    data["open_ms"] = elapsed(start)
    data["products"] = len(source)
    start = perf_counter()
    raw = triangulate(model, source)
    data["geometry_ms"] = elapsed(start)
    shapes = {
        (e, surface): triangles
        for e in sorted(raw, key=lambda e: e.id())
        for surface, triangles in raw[e].items()
    }
    data["elements"] = len(raw)
    data["triangles"] = sum(len(o.geometry.indices) for o in shapes.values())
    data["missing"] = sorted({e.is_a() for e in source if e not in raw})
    base = gfx.MeshPhongMaterial(color="#c1c9d2", pick_write=True)
    accent = gfx.MeshPhongMaterial(color="tomato", pick_write=True)
    colors = dict.fromkeys(shapes, base)
    start = perf_counter()
    layout = Layout(layout)
    layout.update(_parts(shapes, colors))
    data["build_ms"] = elapsed(start)
    data["meshes"] = len(layout.group.children)
    canvas = RenderCanvas(size=(480, 360), pixel_ratio=1)
    renderer = gfx.WgpuRenderer(canvas, pixel_ratio=1)
    data["adapter"] = renderer.device.adapter.info["device"]
    scene = gfx.Scene()
    scene.add(layout.group, gfx.AmbientLight(intensity=2))
    camera = gfx.OrthographicCamera()
    camera.show_object(layout.group, view_dir=(-1, 1, -0.8), up=(0, 0, 1))
    canvas.request_draw(lambda: renderer.render(scene, camera))
    start = perf_counter()
    frame = np.asarray(canvas.draw()).copy()
    data["first_ms"] = elapsed(start)
    assert frame[..., 3].any()
    np.save(output.with_suffix(".npy"), frame)
    hits = {}
    for y, x in np.argwhere(frame[..., 3] > 200)[
        :: max(1, int((frame[..., 3] > 200).sum() / 20))
    ]:
        info = renderer.get_pick_info((int(x), int(y)))
        e = layout.pick(
            info["world_object"],
            info.get("face_index", -1),
            info.get("instance_index"),
        )
        if e is not None:
            hits[f"{x},{y}"] = e[0].id()
    assert hits
    data["hits"] = hits
    picked = model.by_id(next(iter(hits.values())))
    tenth = set(sorted(raw, key=lambda e: e.id())[::10])
    for name, change in (
        ("frame", {}),
        ("one", {p: accent for p in shapes if p[0] == picked}),
        ("tenth", {p: accent for p in shapes if p[0] in tenth}),
    ):
        prepare = []
        draw = []
        for _ in range(5):
            start = perf_counter()
            if change:
                layout.update(_parts(shapes, colors | change))
            prepare.append(elapsed(start))
            start = perf_counter()
            canvas.draw()
            draw.append(elapsed(start))
            if change:
                layout.update(_parts(shapes, colors))
                canvas.draw()
        data[name] = {
            "update_ms": prepare,
            "draw_ms": draw,
            "median_ms": median(a + b for a, b in zip(prepare, draw)),
        }
    data["peak_mib"] = round(
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
    )
    output.write_text(json.dumps(data, indent=2) + "\n")
    print(data)
    canvas.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("layout", choices=["bysurface", "batched"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    measure(
        args.model,
        by_surface if args.layout == "bysurface" else by_material,
        args.output,
    )
