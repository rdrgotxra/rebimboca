"""Measure cursor changes, frame preparation and offscreen drawing.

Run `poetry run python -m benchmarks.feedback model.ifc` per revision.
The first draw includes geometry preparation. Timings are milliseconds.
"""

import sys
from pathlib import Path
from statistics import median
from time import perf_counter

import ifcopenshell as ifc
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import style


def sample(view, port, element):
    start = perf_counter()
    view.selection.set(element)
    selected = perf_counter()
    view._representation()
    prepared = perf_counter()
    port.canvas.draw()
    end = perf_counter()
    return selected - start, prepared - selected, end - prepared, end - start


def measure(path):
    model = ifc.open(str(path))
    cursor = bim.Selection()
    view = bim.View(model, selection=cursor)
    start = perf_counter()
    port = view.present(RenderCanvas(size=(320, 240), pixel_ratio=1))
    try:
        port.canvas.draw()
        print(path.name, len(view.source), len(port._parts))
        print("first draw", round(1000 * (perf_counter() - start), 1))
        elements = sorted({e for e, _ in port._parts}, key=lambda e: e.id())
        if len(elements) < 12:
            raise ValueError("Expected at least 12 rendered elements")
        colors = bim.element("Name").map(
            lambda name: "red" if len(name) % 2 else "blue"
        )
        print("case selection prepare draw total")
        for label, layer in (
            ("plain", None),
            ("maquette", style.maquette),
            ("class", style.ghost @ "IfcWall"),
            ("query", bim.Style(color=colors)),
            ("cursor", style.alert @ cursor),
        ):
            cursor.set()
            view.style = layer
            port.canvas.draw()
            rows = [sample(view, port, e) for e in elements[:12]][2:]
            columns = zip(*rows, strict=True)
            print(label, *(round(1000 * median(c), 3) for c in columns))
    finally:
        port.close()


if __name__ == "__main__":
    for filename in sys.argv[1:]:
        measure(Path(filename))
