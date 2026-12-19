# [Estudo] O tempo inclui a atualização e a leitura dos pixels.
# [Estudo] Alternar seleção e overlay exercita o caminho público de uma
# [Estudo] edição no shell.
"""Measure selection and overlays through the public API, offscreen."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import ifcopenshell as ifc
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport, styles
from rebimboca._meshes import by_material, by_surface


def measure(model, layout):
    """Measure edits including resolution and pixel readback."""
    view = bim.View(source=model)
    members = sorted(view.source, key=lambda e: e.id())
    results = {}
    with patch.object(_viewport, "by_surface", layout):
        view.show()
    try:
        canvas = view._viewport._canvas
        canvas.draw()
        for n in (1, 10):
            view.style = tuple(
                bim.Style(color=(i / n, 0.5, 0.8)) @ members[i::n]
                for i in range(n)
            )
            canvas.draw()
            hits, overlays = [], []
            for i in range(5):
                start = perf_counter()
                bim.select(members[i])
                canvas.draw()
                hits.append(round(1000 * (perf_counter() - start), 2))
                bim.select()
                canvas.draw()
                start = perf_counter()
                view.overlay = styles.ghost @ members[i::10]
                canvas.draw()
                overlays.append(round(1000 * (perf_counter() - start), 2))
                del view.overlay
                canvas.draw()
            results[n] = {"selection_ms": hits, "ghost_ms": overlays}
    finally:
        view.close()
        bim.select()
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
