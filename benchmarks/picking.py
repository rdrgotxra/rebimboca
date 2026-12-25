"""Compare frame cost and mesh counts for translucent picking."""

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import ifcopenshell as ifc
import numpy as np
from ifcopenshell.api import context, geometry, root, unit
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim


def _model(count, repeated):
    model = ifc.file(schema="IFC4")
    root.create_entity(model, ifc_class="IfcProject")
    unit.assign_unit(model, length={"is_metric": True, "raw": "MILLIMETERS"})
    scene = context.add_context(model, context_type="Model")
    body = context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=scene,
    )
    shared = None
    if repeated:
        shared = geometry.add_wall_representation(
            model, context=body, length=2, thickness=0.2, height=3
        )
    for index in range(count):
        wall = root.create_entity(model, ifc_class="IfcWall")
        shape = shared or geometry.add_wall_representation(
            model,
            context=body,
            length=2 + (index % 5) * 0.1,
            thickness=0.2,
            height=3 + (index % 3) * 0.1,
        )
        geometry.assign_representation(
            model, product=wall, representation=shape
        )
        matrix = np.eye(4)
        matrix[:3, 3] = (index * 3.0, -2, 1)
        geometry.edit_object_placement(model, product=wall, matrix=matrix)
    return model


def measure(count, repeated, frames=12):
    build_start = perf_counter()
    model = _model(count, repeated)
    build_ms = (perf_counter() - build_start) * 1000
    view = bim.View(source=model, style=bim.Style(opacity=0.4))
    show_start = perf_counter()
    port = view.present(RenderCanvas(size=(640, 480), pixel_ratio=1))
    canvas = port.canvas
    canvas.draw()
    show_ms = (perf_counter() - show_start) * 1000
    layout = port._layout
    pick_group = getattr(layout, "pick_group", None)
    proxies = len(pick_group.children) if pick_group is not None else 0
    visual_meshes = len(layout.group.children)
    timing = []
    try:
        for _ in range(frames):
            start = perf_counter()
            canvas.draw()
            timing.append((perf_counter() - start) * 1000)
    finally:
        view.close()
    return {
        "walls": count,
        "repeated": repeated,
        "build_ms": round(build_ms, 2),
        "show_ms": round(show_ms, 2),
        "frame_ms": [round(value, 2) for value in timing],
        "frame_median_ms": round(median(timing), 2),
        "visual_meshes": visual_meshes,
        "proxy_meshes": proxies,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--walls", type=int, default=64)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = [
        measure(args.walls, repeated=True),
        measure(args.walls, repeated=False),
    ]
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
    else:
        print(text)
