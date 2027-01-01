"""Measure CPU resolution with repeated surfaces, without geometry."""

import json
import platform
from statistics import median
from time import perf_counter

import pygfx

import rebimboca as bim
from rebimboca._material import Palette


class Surface:
    """Stand in for a distinct IFC finish without shading data."""

    Styles = ()


def measure(model, material):
    view = bim.View(source=model.keys(), style=bim.Style(material=material))
    palette = Palette()
    samples = []
    for _ in range(9):
        if hasattr(view, "_invalidate"):
            view._invalidate()
        start = perf_counter()
        visible = view._visible()
        split = perf_counter()
        parts = palette.resolve(visible, model)
        end = perf_counter()
        assert len(parts) == len(model)
        samples.append(
            [round((split - start) * 1000, 3), round((end - split) * 1000, 3)]
        )
    return {
        "median_ms": [median(times) for times in zip(*samples[2:])],
        "samples_ms": samples,
    }


def run():
    surfaces = [Surface() for _ in range(100)]
    shapes = {i: {surfaces[i % 10]: None} for i in range(5000)}
    flat = bim.Material(shading="flat")
    cases = {"ifc": None, "flat": flat}
    if hasattr(flat, "resolve"):
        for count in (1, 10, 100):
            rules = tuple(
                bim.Material(color="blue") @ s for s in surfaces[:count]
            )
            cases[f"surfaces_{count}"] = (flat, *rules)
        cases["mixed_10"] = (
            *cases["surfaces_10"],
            bim.Material(color="green") @ range(50),
        )
        cases["highlight_100"] = (
            *cases["surfaces_100"],
            bim.presets.highlight.material[0] @ range(50),
        )
    return {
        "python": platform.python_version(),
        "pygfx": pygfx.__version__,
        "platform": platform.platform(),
        "columns": ["view_visible", "palette_resolve"],
        "warmup": 2,
        "results": {
            name: measure(shapes, value) for name, value in cases.items()
        },
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
