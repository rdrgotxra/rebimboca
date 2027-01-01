"""Compare surface grouping and palette changes on one IFC file."""

import json
import sys
from time import perf_counter
from unittest.mock import patch

import ifcopenshell as ifc
import numpy as np
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._meshes import by_material, by_surface


def elapsed(start):
    """Return milliseconds since start."""
    return round(1000 * (perf_counter() - start), 2)


def measure(model, layout):
    """Alternate uniform and mapped Phong finishes after warm-up."""
    surfaces = model.by_type("IfcSurfaceStyle")
    white = bim.Material(color="white", opacity=1, shading="flat")
    mapped = tuple(
        bim.Material(
            color=((i + 1) / len(surfaces), 0.3, 0.5),
            opacity=1,
            shading="flat",
        )
        @ surface
        for i, surface in enumerate(surfaces)
    )
    start = perf_counter()
    view = bim.View(source=model, style=bim.Style(material=white))
    stats = {
        "layout": ("Batched" if layout is by_material else "BySurface"),
        "create_ms": elapsed(start),
    }
    stats["products"] = len(view.source)
    try:
        with patch.object(_viewport, "by_surface", layout):
            start = perf_counter()
            view.show()
            port = _viewport._windows[view]
            canvas = port._canvas
            group = port._layout.group
            frame = np.asarray(canvas.draw()).copy()
            stats["first_ms"] = elapsed(start)
            stats["uniform"] = len(group.children)
            stats["adapter"] = port._renderer.device.adapter.info["device"]
            before = {m.geometry for m in group.children}
            view.style = bim.Style(material=mapped)
            assert not np.array_equal(frame, canvas.draw())
            stats["mapped"] = len(group.children)
            stats["retained"] = sum(
                m.geometry in before for m in group.children
            )
            stats["switch_ms"] = []
            stats["assignment_ms"] = []
            for value in (white, mapped) * 5:
                start = perf_counter()
                view.style = bim.Style(material=value)
                stats["assignment_ms"].append(elapsed(start))
                canvas.draw()
                stats["switch_ms"].append(elapsed(start))
            hit = min(view.source, key=lambda e: e.id())
            stats["select_ms"] = []
            for _ in range(5):
                start = perf_counter()
                bim.selection.set(hit)
                canvas.draw()
                stats["select_ms"].append(elapsed(start))
                bim.selection.set()
                canvas.draw()
            view.close()
            start = perf_counter()
            view.show()
            _viewport._windows[view]._canvas.draw()
            stats["reopen_ms"] = elapsed(start)
    finally:
        view.close()
        bim.selection.set()
    return stats


if __name__ == "__main__":
    layouts = {"Batched": by_material, "BySurface": by_surface}
    with (
        patch.object(_viewport, "RenderCanvas", RenderCanvas),
        patch.object(_viewport.loop, "run", lambda: None),
    ):
        print(json.dumps(measure(ifc.open(sys.argv[1]), layouts[sys.argv[2]])))
