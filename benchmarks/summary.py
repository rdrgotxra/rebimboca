# [Estudo] Aqui lemos resultados salvos. Calcular medianas ajuda a
# [Estudo] reduzir a influência de medições isoladas muito lentas.
"""Compare paired JSON runs and optional NPY images."""

import json
import sys
from pathlib import Path
from statistics import median

import numpy as np


def summarize(folder, prefix):
    """Report paired frame equality, picking and pooled medians."""
    interactive = json.loads(
        (folder / f"{prefix}-interactive.json").read_text()
    )
    print(interactive["model"])
    layouts = tuple(name for name in interactive if name != "model")
    for suffix in ("", "-2"):
        files = [
            folder / f"{prefix}-{k}{suffix}.json"
            for k in map(str.lower, layouts)
        ]
        a, b = [json.loads(p.read_text()) for p in files]
        assert a["hits"] == b["hits"] and a["hits"]
        assert a["triangles"] == b["triangles"]
        if all(p.with_suffix(".npy").exists() for p in files):
            x, y = [np.load(p.with_suffix(".npy")) for p in files]
            np.testing.assert_array_equal(x, y)
            print("Identical frames")
        print(len(a["hits"]), "matching picks")
    for layout in layouts:
        runs = [
            json.loads(
                (folder / f"{prefix}-{layout.lower()}{s}.json").read_text()
            )
            for s in ("", "-2")
        ]
        print(layout)
        for key in (
            "open_ms",
            "geometry_ms",
            "build_ms",
            "first_ms",
            "peak_mib",
        ):
            print(key, round(median(d[key] for d in runs), 2))
        for key in ("frame", "one", "tenth"):
            pairs = (zip(d[key]["update_ms"], d[key]["draw_ms"]) for d in runs)
            print(
                key, round(median(a + b for run in pairs for a, b in run), 2)
            )
        for count, times in interactive[layout].items():
            print(count, {k: median(v) for k, v in times.items()})


if __name__ == "__main__":
    for prefix in ("C20", "ISS"):
        summarize(Path(sys.argv[1]), prefix)
