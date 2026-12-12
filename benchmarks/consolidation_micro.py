"""Compare IFC ownership lookups and dense or run face masks."""

import argparse
import gc
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from weakref import WeakKeyDictionary

import ifcopenshell
import numpy as np


def measured(fn, repeats):
    fn()
    values = []
    for _ in range(repeats):
        start = perf_counter()
        fn()
        values.append((perf_counter() - start) * 1000)
    return {"samples_ms": values, "median_ms": median(values)}


def memberships(source, keys, repeats):
    pointer = source.file_pointer()
    expected = [True] * len(keys)
    probes = {
        "file_proxy_equality": lambda: [key.file == source for key in keys],
        "direct_pointer": lambda: [
            key.file_pointer() == pointer for key in keys
        ],
        "weak_cache_population": lambda: WeakKeyDictionary(
            {key: key.file_pointer() for key in keys}
        ),
        "ordinary_cache_population": lambda: {
            key: key.file_pointer() for key in keys
        },
    }
    weak = probes["weak_cache_population"]()
    ordinary = probes["ordinary_cache_population"]()
    probes.update(
        weak_cache_hit=lambda: [weak[key] == pointer for key in keys],
        ordinary_cache_hit=lambda: [ordinary[key] == pointer for key in keys],
    )
    results = {}
    for name, fn in probes.items():
        value = fn()
        if isinstance(value, list) and value != expected:
            raise AssertionError(f"Incorrect membership in {name}")
        results[name] = measured(fn, repeats)
    return results


def face_masks(dense, repeats):
    splits = np.flatnonzero(dense[1:] != dense[:-1]) + 1
    bounds = np.concatenate(([0], splits, [len(dense)]))
    runs = dense[bounds[:-1]]
    lengths = np.diff(bounds)
    ids = np.unique(runs)
    rng = np.random.default_rng(273)
    ordering = rng.permutation(ids)
    cases = []
    for fraction in (0, 0.01, 0.5, 0.99):
        count = max(1, round(len(ids) * fraction))
        keys = ordering[:count]

        def dense_mask(keys=keys):
            return np.isin(dense, keys)

        def run_mask(keys=keys):
            return np.repeat(np.isin(runs, keys), lengths)

        if not np.array_equal(dense_mask(), run_mask()):
            raise AssertionError("Face masks differed")
        cases.append(
            {
                "fraction": fraction,
                "selected_elements": count,
                "dense": measured(dense_mask, repeats),
                "runs": measured(run_mask, repeats),
            }
        )
    return {
        "faces": len(dense),
        "runs": len(runs),
        "dense_bytes": dense.nbytes,
        "id_and_offset_bytes": runs.nbytes + bounds.nbytes,
        "mask": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("extract_cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeats", default=7, type=int)
    args = parser.parse_args()
    with np.load(args.extract_cache) as data:
        dense = data["element_ids"]
    result = {"source": args.source.name, **face_masks(dense, args.repeats)}
    model = ifcopenshell.open(args.source)
    step_ids = np.unique(dense)
    keys = [model.by_id(int(step_id)) for step_id in step_ids]
    gc.collect()
    result["ownership_lookup"] = memberships(model, keys, args.repeats)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
