"""Compare live scenes with an independent, deterministic model."""

import random
from collections import defaultdict

import pytest

import rebimboca as bim

KEYS = ("wall", "door", "roof")
DIRECT = {
    "background": ("white", ("white", "gray", "black")),
    "edge": (True, (True, False)),
    "opacity": (1.0, (0.0, 0.5, 1.0)),
}
INDEXED = {"color": ("red", "blue", None), "visible": (True, False)}
MISSING = object()


class Oracle:
    """Compute expected values without using Rebimboca's descriptors."""

    def __init__(self):
        self.parents = {}
        self.styles = {}
        self.values = defaultdict(dict)
        self.maps = defaultdict(dict)

    def resolve(self, node, declarations, name, default):
        if node is None:
            return default
        local = declarations.get(node, {})
        if name in local:
            return local[name]
        style = declarations.get(self.styles.get(node), {})
        if name in style:
            return style[name]
        return self.resolve(
            self.parents.get(node), declarations, name, default
        )

    def links(self, node):
        while node is not None:
            yield node
            node = self.parents.get(node)


def _check(oracle, bindings, context):
    for name, obj in bindings.items():
        for setting, (default, _) in DIRECT.items():
            expected = oracle.resolve(name, oracle.values, setting, default)
            assert getattr(obj, setting) == expected, (context, name, setting)

        for setting in INDEXED:
            mapping = getattr(obj, setting)
            expected = {}
            for key in KEYS:
                value = oracle.resolve(
                    name, oracle.maps, (setting, key), MISSING
                )
                assert mapping.get(key, MISSING) == value, (
                    context,
                    name,
                    setting,
                    key,
                )
                if value is not MISSING:
                    expected[key] = value
            assert dict(mapping) == expected, (context, name, setting)
            assert dict(mapping.items()) == expected, (context, name, setting)
            assert mapping[list(KEYS)] == expected, (context, name, setting)

        if name in oracle.parents:
            expected = oracle.resolve(name, oracle.values, "models", ())
            assert obj.models == expected, (context, name, "models")
            assert obj.style is bindings.get(oracle.styles[name]), context
            assert obj.parent is bindings.get(oracle.parents[name]), context

        dependents = {
            bindings[scene]
            for scene, parent in oracle.parents.items()
            if parent == name or oracle.styles[scene] == name
        }
        assert set(obj._dependents) == dependents, (
            context,
            name,
            "dependents",
        )


def _create(rnd, oracle, bindings, pool):
    name = f"scene{len(oracle.parents)}"
    parent = rnd.choice([None, *oracle.parents])
    style = rnd.choice([None, "style0", "style1"])
    models = rnd.choice(pool)
    if parent is not None and rnd.choice((True, False)):
        bindings[name] = bindings[parent].derive(
            *models, style=bindings.get(style)
        )
    else:
        bindings[name] = bim.Scene(
            *models, style=bindings.get(style), parent=bindings.get(parent)
        )
    oracle.parents[name] = parent
    oracle.styles[name] = style
    if models:
        oracle.values[name]["models"] = models


def _step(rnd, oracle, bindings, pool):
    action = rnd.randrange(12)
    name = rnd.choice(list(bindings))
    obj = bindings[name]
    if action == 0 and len(oracle.parents) < 7:
        _create(rnd, oracle, bindings, pool)
        return "create scene"
    if 1 <= action <= 5:
        scene = rnd.choice(list(oracle.parents))
        obj = bindings[scene]
        if action == 1:
            style = rnd.choice([None, "style0", "style1"])
            obj.style = bindings.get(style)
            oracle.styles[scene] = style
            return f"set {scene}.style to {style}"
        if action == 2:
            del obj.style
            oracle.styles[scene] = None
            return f"delete {scene}.style"
        if action == 3:
            parents = [
                p for p in oracle.parents if scene not in oracle.links(p)
            ]
            parent = rnd.choice([None, *parents])
            if parent is None:
                del obj.parent
            else:
                obj.parent = bindings[parent]
            oracle.parents[scene] = parent
            return f"set {scene} parent to {parent}"
        if action == 4:
            models = rnd.choice(pool)
            obj.models = models
            oracle.values[scene]["models"] = models
            return f"set {scene}.models"
        del obj.models
        oracle.values[scene].pop("models", None)
        return f"delete {scene}.models"

    if action in (6, 7):
        setting = rnd.choice(list(DIRECT))
        if action == 6:
            value = rnd.choice(DIRECT[setting][1])
            setattr(obj, setting, value)
            oracle.values[name][setting] = value
            return f"set {name}.{setting} to {value!r}"
        delattr(obj, setting)
        oracle.values[name].pop(setting, None)
        return f"delete {name}.{setting}"

    setting = rnd.choice(list(INDEXED))
    keys = rnd.sample(KEYS, rnd.randrange(1, len(KEYS) + 1))
    mapping = getattr(obj, setting)
    local = oracle.maps[name]
    if action in (8, 9):
        key = keys[0] if len(keys) == 1 else iter(keys)
        if action == 8:
            value = rnd.choice(INDEXED[setting])
            mapping[key] = value
            for item in keys:
                local[setting, item] = value
            return f"set {name}.{setting} on {keys!r} to {value!r}"
        del mapping[key]
        for item in keys:
            local.pop((setting, item), None)
        return f"delete {name}.{setting} on {keys!r}"

    for key in KEYS:
        local.pop((setting, key), None)
    if action == 10:
        values = {key: rnd.choice(INDEXED[setting]) for key in keys}
        setattr(obj, setting, values)
        for key, value in values.items():
            local[setting, key] = value
        return f"replace {name}.{setting} with {values!r}"
    delattr(obj, setting)
    return f"delete {name}.{setting}"


@pytest.mark.parametrize("seed", range(1000))
def test_fuzz_against_oracle(seed, ifc_file, other_ifc_file):
    rnd = random.Random(seed)
    bindings = {"style0": bim.Style(), "style1": bim.Style()}
    pool = ((), (ifc_file,), (other_ifc_file,), (other_ifc_file, ifc_file))
    oracle = Oracle()
    _create(rnd, oracle, bindings, pool)
    # Keep the original view to catch updates that only fresh reads see.
    live_mapping = bindings["scene0"].color
    for step in range(30):
        action = _step(rnd, oracle, bindings, pool)
        _check(oracle, bindings, f"seed={seed} step={step}: {action}")
        assert dict(live_mapping) == dict(bindings["scene0"].color), (
            seed,
            step,
            action,
        )
