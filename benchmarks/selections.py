"""Measure selection construction, publication and deferred reads."""

import gc
import json
import platform
import tracemalloc
from statistics import median
from time import perf_counter_ns

import rebimboca as bim


def elapsed(start):
    return (perf_counter_ns() - start) / 1_000_000


def measure(use, size=5000, depth=24):
    cursor = bim.Selection()
    cursor.set(range(size))
    allowed = (bim.presets.hidden.behavior[0] @ range(size)).selection
    gc.collect()
    tracemalloc.start()
    group = cursor
    for _ in range(depth):
        group = group & allowed
    retained, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    tracemalloc.start()
    snapshot = group()
    _, read_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(snapshot) == size
    del snapshot
    if use == "source":
        view = bim.View(source=group, selection=bim.Selection())
    elif use == "style":
        view = bim.View(
            source=range(size),
            selection=bim.Selection(),
            style=bim.Style(behavior=bim.presets.hidden.behavior[0] @ group),
        )
    else:
        view = None

    edits, reads, repeated = [], [], []
    for i in range(10):
        count = size - (1 if i % 2 == 0 else 0)
        start = perf_counter_ns()
        cursor.set(range(count))
        edit = elapsed(start)
        start = perf_counter_ns()
        if view is None:
            assert len(group()) == count
        else:
            visible, _ = view._representation()
            expected = count if use == "source" else size - count
            assert len(visible) == expected
        read = elapsed(start)
        start = perf_counter_ns()
        for _ in range(5):
            assert len(group()) == count
        repeat = elapsed(start) / 5
        if i >= 2:
            edits.append(edit)
            reads.append(read)
            repeated.append(repeat)
    return {
        "use": use,
        "size": size,
        "depth": depth,
        "retained_bytes": retained,
        "peak_bytes": peak,
        "read_peak_bytes": read_peak,
        "edit_ms": edits,
        "read_ms": reads,
        "repeat_ms": repeated,
        "median_edit_read_ms": median(
            a + b for a, b in zip(edits, reads, strict=True)
        ),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "cases": [
                    measure(use, depth=depth)
                    for depth in (1, 24)
                    for use in ("standalone", "source", "style")
                ],
            },
            indent=2,
        )
    )
