"""Compare the checkout's notifications with global invalidation."""

import json
import platform
from contextlib import nullcontext
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

import rebimboca as bim
from rebimboca import _runtime
from rebimboca._definition import _Definition


class Port:
    """Count requests and defer CPU preparation until draw."""

    def __init__(self):
        self.requests = 0

    def update(self, view, **kwargs):
        self.requests += 1


def measure(count, width, sharing, strategy):
    edit = bim.Style(opacity=0.5)
    shared = {"one": 1, "half": (count + 1) // 2, "all": count}[sharing]
    layers = [bim.Style() for _ in range(width)]
    ports = [Port() for _ in range(count)]
    views = []
    for i, port in enumerate(ports):
        layers[0] = edit if i < shared else bim.Style()
        view = bim.View(source=range(100), style=tuple(layers))
        views.append(view)
        view._presentations.add(port)
        view._representation()

    def notify_all(self, setting):
        _runtime.refresh(_runtime._live_views)

    notification = nullcontext()
    if strategy == "global":
        notification = patch.object(_Definition, "_notify", notify_all)
    edits, frames = [], []
    with notification:
        for cycle in range(6):
            start = perf_counter_ns()
            for i in range(20):
                edit.opacity = (i + 1) / 20
            split = perf_counter_ns()
            for current in views:
                current._representation()
            end = perf_counter_ns()
            if cycle:
                edits.append((split - start) / 20000)
                frames.append((end - split) / 1000000)
    expected = count if strategy == "global" else shared
    assert sum(p.requests for p in ports) == 120 * expected
    return {
        "views": count,
        "layers": width,
        "sharing": sharing,
        "strategy": strategy,
        "requests": expected,
        "edit_us": median(edits),
        "prepare_ms": median(frames),
        "edits": edits,
        "frames": frames,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "samples": [
                    measure(count, width, sharing, strategy)
                    for count in (1, 3, 10, 30)
                    for width in (5, 30, 100)
                    for sharing in ("one", "half", "all")
                    for strategy in ("current", "global")
                ],
            },
            indent=2,
        )
    )
