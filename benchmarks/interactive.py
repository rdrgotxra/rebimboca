"""Measure selection and style changes offscreen."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import ifcopenshell as ifc
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport, presets
from rebimboca._meshes import by_material, by_surface


def measure(model, layout):
    """Measure edits including resolution and pixel readback."""
    view = bim.View(source=model)
    members = sorted(view.source, key=lambda e: e.id())
    results = {}
    with patch.object(_viewport, "by_surface", layout):
        view.show()
    try:
        canvas = _viewport._windows[view]._canvas
        canvas.draw()
        for n in (1, 10):
            rules = [
                bim.Style(color=(i / n, 0.5, 0.8)) @ members[i::n]
                for i in range(n)
            ]
            base = rules[0]
            for rule in rules[1:]:
                base = base | rule
            view.style = base
            canvas.draw()
            hits, ghosts = [], []
            for i in range(5):
                start = perf_counter()
                bim.selection.set(members[i])
                canvas.draw()
                hits.append(round(1000 * (perf_counter() - start), 2))
                bim.selection.set()
                canvas.draw()
                start = perf_counter()
                view.style = base | (presets.ghost @ members[i::10])
                canvas.draw()
                ghosts.append(round(1000 * (perf_counter() - start), 2))
                view.style = base
                canvas.draw()
            results[n] = {"selection_ms": hits, "ghost_ms": ghosts}
    finally:
        view.close()
        bim.selection.set()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    model = ifc.open(str(args.model))
    report = {"model": args.model.name}
    with (
        patch.object(_viewport, "RenderCanvas", RenderCanvas),
        patch.object(_viewport.loop, "run", lambda: None),
    ):
        for layout in (by_surface, by_material):
            name = "Batched" if layout is by_material else "BySurface"
            report[name] = measure(model, layout)
            args.output.write_text(json.dumps(report, indent=2) + "\n")
