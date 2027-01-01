"""Measure cursor edits across four views of a local IFC file.

Run once per revision using the same file and Python environment.
Pass --offscreen to attach four 320 by 240 canvases. Draw only pending
presentations. The draw interval includes layout and pixel readback.
"""

import argparse
import json
import platform
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter

import ifcopenshell as ifc
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim


def elapsed(start):
    return round((perf_counter() - start) * 1000, 5)


def sample(views, ports, cursor, element, hidden):
    start = perf_counter()
    cursor.set(element)
    selected = perf_counter()
    rebuilt = sum(view._frame is None for view in views)
    frames = [view._representation() for view in views]
    prepared = perf_counter()
    pending = [port for port in ports if port._pending]
    for port in pending:
        port.canvas.draw()
    draw_ms = elapsed(prepared)
    total = elapsed(start)
    for view, (visible, _) in zip(views, frames, strict=True):
        assert len(visible) == len(view.source) - hidden
        assert (element not in visible) == hidden
    return {
        "selection_ms": (selected - start) * 1000,
        "prepare_ms": (prepared - selected) * 1000,
        "draw_ms": draw_ms,
        "total_ms": total,
        "rebuilt": rebuilt,
        "drawn": len(pending),
    }


def measure(path, offscreen, ifc_class="IfcBeam"):
    start = perf_counter()
    model = ifc.open(path)
    report = {
        "file": path.name,
        "ifc_class": ifc_class,
        "bytes": path.stat().st_size,
        "open_ms": elapsed(start),
        "python": platform.python_version(),
        "os": platform.platform(),
        "versions": {
            name: version(name)
            for name in ("ifcopenshell", "pygfx", "rendercanvas", "wgpu")
        },
    }
    cursor = bim.Selection()
    targets = model.by_type(ifc_class)
    rule = bim.presets.hidden.behavior[0] @ (cursor & targets)
    views = [
        bim.View(
            source=model,
            selection=bim.Selection(),
            style=bim.Style(behavior=rule),
        )
        for _ in range(4)
    ]
    start = perf_counter()
    shapes = views[0]._geometry.shapes()
    report["cold_geometry_ms"] = elapsed(start)
    members = sorted((e for e in shapes if shapes[e]), key=lambda e: e.id())
    report["products"] = len(shapes)
    report["represented"] = len(members)
    hits = [e for e in members if e.is_a(ifc_class)][:2]
    misses = [e for e in members if not e.is_a(ifc_class)][:2]
    if len(hits) < 2 or len(misses) < 2:
        raise ValueError(
            f"Choose --ifc-class with two matches and two misses: {ifc_class}"
        )
    for view in views:
        _, reused = view._representation()
        assert all(reused[e] is shapes[e] for e in members)
    ports = []
    try:
        if offscreen:
            import pygfx as gfx

            for view in views:
                canvas = RenderCanvas(size=(320, 240), pixel_ratio=1)
                ports.append(view.present(canvas))
                canvas.draw()
            report["adapter"] = dict(
                gfx.renderers.wgpu.get_shared().adapter.info
            )
        for name, pair, hidden in (
            ("unchanged", misses, False),
            ("changed", hits, True),
        ):
            rows = [
                sample(views, ports, cursor, pair[i % 2], hidden)
                for i in range(10)
            ][2:]
            report[name] = {
                "ids": [e.id() for e in pair],
                "median": {
                    key: median(row[key] for row in rows) for key in rows[0]
                },
                "samples": rows,
            }
        return report
    finally:
        for port in ports:
            port.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--offscreen", action="store_true")
    parser.add_argument("--ifc-class", default="IfcBeam")
    args = parser.parse_args()
    print(
        json.dumps(
            measure(args.path, args.offscreen, args.ifc_class), indent=2
        )
    )
