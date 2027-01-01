"""Time individual view queries on synthetic data."""

import json
import platform
from statistics import median
from time import perf_counter

import rebimboca as bim


def measure(size):
    cursor = bim.Selection()
    cursor.set(range(size))
    scope = cursor & range(size)
    view = bim.View(
        source=range(size),
        style=bim.Style(behavior=bim.presets.hidden.behavior[0] @ scope),
    )
    times = []
    for i in range(8):
        start = perf_counter()
        results = [view.resolve(item) for item in view.source]
        elapsed = (perf_counter() - start) * 1000
        assert len(results) == size and all(not r["visible"] for r in results)
        if i >= 2:
            times.append(elapsed)
    return {"size": size, "times_ms": times, "median_ms": median(times)}


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "cases": [measure(size) for size in (500, 5000)],
            },
            indent=2,
        )
    )
