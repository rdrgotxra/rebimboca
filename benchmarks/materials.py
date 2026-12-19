# [Estudo] Contamos as geometrias que mantiveram a identidade após uma
# [Estudo] troca de material. A contagem complementa o tempo de
# [Estudo] desenho.
"""Compare surface grouping and palette changes on one IFC file."""

import json
import sys
from time import perf_counter
from unittest.mock import patch

import ifcopenshell as ifc
import numpy as np
import pygfx as gfx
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
    white = gfx.MeshPhongMaterial(flat_shading=True)
    palette = {
        s: gfx.MeshPhongMaterial(
            color=((i + 1) / len(surfaces), 0.3, 0.5), flat_shading=True
        )
        for i, s in enumerate(surfaces)
    }
    interpret = palette.get
    paper = bim.Style(material=white)
    start = perf_counter()
    view = bim.View(source=model, style=paper)
    stats = {
        "layout": ("Batched" if layout is by_material else "BySurface"),
        "create_ms": elapsed(start),
    }
    stats["owner"] = "view" if hasattr(view, "_geometry") else "viewport"
    stats["products"] = len(view.source)
    try:
        with patch.object(_viewport, "by_surface", layout):
            start = perf_counter()
            view.show()
            port = view._viewport
            canvas = port._canvas
            group = port._layout.group
            frame = np.asarray(canvas.draw()).copy()
            stats["first_ms"] = elapsed(start)
            stats["uniform"] = len(group.children)
            stats["adapter"] = port._renderer.device.adapter.info["device"]
            before = {m.geometry for m in group.children}
            paper.material = interpret
            assert not np.array_equal(frame, canvas.draw())
            stats["mapped"] = len(group.children)
            stats["retained"] = sum(
                m.geometry in before for m in group.children
            )
            stats["switch_ms"] = []
            stats["sync_ms"] = []
            for value in (white, interpret) * 5:
                start = perf_counter()
                paper.material = value
                stats["sync_ms"].append(elapsed(start))
                canvas.draw()
                stats["switch_ms"].append(elapsed(start))
            hit = min(view.source, key=lambda e: e.id())
            stats["select_ms"] = []
            for _ in range(5):
                start = perf_counter()
                bim.select(hit)
                canvas.draw()
                stats["select_ms"].append(elapsed(start))
                bim.select()
                canvas.draw()
            view.close()
            start = perf_counter()
            view.show()
            view._viewport._canvas.draw()
            stats["reopen_ms"] = elapsed(start)
    finally:
        view.close()
        bim.select()
    return stats


if __name__ == "__main__":
    layouts = {"Batched": by_material, "BySurface": by_surface}
    with (
        patch.object(_viewport, "RenderCanvas", RenderCanvas),
        patch.object(_viewport.loop, "run", lambda: None),
    ):
        print(json.dumps(measure(ifc.open(sys.argv[1]), layouts[sys.argv[2]])))
