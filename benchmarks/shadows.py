"""Measure warm IFC edits offscreen with and without shadows."""

import argparse
import json
from statistics import median
from time import perf_counter

import ifcopenshell
import numpy as np
import pygfx
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim


def measure(model):
    paint = bim.Material(color="ivory", opacity=1)
    scene = bim.Environment()
    view = bim.View(
        source=model, style=bim.Style(material=paint, environment=scene)
    )
    panel = view.present(RenderCanvas(size=(400, 300), pixel_ratio=1))
    results = {}
    try:
        for enabled in (False, True):
            scene.shadows = enabled
            for name, obj, attr, values in (
                ("paint", paint, "color", ("gray", "ivory")),
                ("sun", scene, "sun_direction", ((1, 1, 2), (3, -4, 8))),
            ):
                samples = []
                for value in values * 5:
                    start = perf_counter()
                    setattr(obj, attr, value)
                    image = np.asarray(panel.canvas.draw())
                    samples.append((perf_counter() - start) * 1000)
                    assert image.shape == (300, 400, 4)
                results[f"{name}_shadows_{enabled}"] = round(
                    median(samples[2:]), 2
                )
        return {
            "pygfx": pygfx.__version__,
            "elements": len(view.source()),
            "meshes": len(panel._layout.group.children),
            "median_ms": results,
        }
    finally:
        view.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ifc")
    args = parser.parse_args()
    print(json.dumps(measure(ifcopenshell.open(args.ifc))))
