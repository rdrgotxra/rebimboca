"""Measure IFC rule resolution and reuse of active material variants."""

import argparse
from statistics import median
from time import perf_counter

import ifcopenshell

import rebimboca as bim
from rebimboca._material import Palette


def measure(view, shapes):
    palette = Palette()
    samples = []
    previous = {}
    for _ in range(6):
        start = perf_counter()
        visible = view._visible()
        parts = palette.resolve(visible, shapes)
        samples.append((perf_counter() - start) * 1000)
        reused = sum(
            k in previous and previous[k].material is p.material
            for k, p in parts.items()
        )
        previous = parts
    groups = len(set(visible.values()))
    print(
        f"{median(samples[1:]):7.2f} ms, {groups} groups, "
        f"reused {reused}/{len(parts)}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*")
    for path in parser.parse_args().paths:
        view = bim.View(ifcopenshell.open(path))
        shapes = view._geometry.shapes()
        paint = bim.Material(color="#ff0000")
        for label, rule in (
            ("uniform", paint),
            ("class", paint @ (bim.element("class") == "IfcWall")),
            ("direct", paint @ (bim.element(lambda e: e.is_a()) == "IfcWall")),
            ("surface", paint @ (bim.surface("Name") == "Glass")),
        ):
            print(path, label, end=" ")
            view.style = bim.Style(material=rule)
            measure(view, shapes)
    print("10000 elements, even numbers", end=" ")
    even = bim.element(lambda e: e % 2 == 0)
    view = bim.View(
        range(10000),
        style=bim.Style(material=bim.Material(color="#123456") @ even),
    )
    measure(view, {e: {None: None} for e in view.source})
    for count in (1000, 1050):
        print(count, "colors", end=" ")
        paint = bim.Material(color=bim.element(lambda e: f"#{e:06x}"))
        view = bim.View(range(count), style=bim.Style(material=paint))
        measure(view, {e: {None: None} for e in view.source})


if __name__ == "__main__":
    main()
