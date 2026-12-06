"""Differential fuzz with an independent oracle.

The oracle is written by hand: the test **records** what it declared and
**rebuilds** the precedence chain on its own. It never reads
`_declared`, `_sources` or `_parent` — if it did, a bug in the
implementation would slip through on both sides.

The tree is built through the public API (`Scene`, `Style`, `derive`),
and every observable state is checked after *each* operation.
"""

import random

import ifcopenshell
import pytest

import rebimboca as bim

KEYS = ("a", "b", "c", "d")
MISSING = "<missing>"

COLOR_SET = "color_set"
COLOR_DEL = "color_del"
COLOR_MAP = "color_map"
COLOR_CLEAR = "color_clear"
BG_SET = "bg_set"
BG_DEL = "bg_del"
MODELS_SET = "models_set"
MODELS_DEL = "models_del"
STYLE_SET = "style_set"

OPERATIONS = (
    COLOR_SET,
    COLOR_DEL,
    COLOR_MAP,
    COLOR_CLEAR,
    BG_SET,
    BG_DEL,
    MODELS_SET,
    MODELS_DEL,
    STYLE_SET,
)

SEEDS = 30
STEPS = 30


def _files(rnd, count):
    return tuple(ifcopenshell.file(schema="IFC4") for _ in range(count))


def _build(rnd):
    """Build the tree through the public API and record what was done."""
    pool = _files(rnd, 2)
    reg = {
        "name": {},
        "parent": {},
        "style": {},
        "color": {},
        "bg": {},
        "models": {},
    }

    def register(obj, name, parent=None, style=None):
        reg["name"][obj] = name
        reg["parent"][obj] = parent
        reg["style"][obj] = style
        reg["color"][obj] = {}

    styles = []
    for i in range(rnd.randint(1, 2)):
        style = bim.Style()
        register(style, f"style{i}")
        styles.append(style)

    root = bim.Scene()
    register(root, "root")
    scenes = [root]

    for i in range(rnd.randint(2, 5)):
        base = rnd.choice(scenes)
        style = rnd.choice(styles) if rnd.random() < 0.5 else None
        models = None

        if rnd.random() < 0.35:
            models = tuple(rnd.sample(pool, rnd.randint(0, len(pool))))
            derived = base.derive(*models, style=style)
        else:
            derived = base.derive(style=style)

        register(derived, f"scene{i}", parent=base, style=style)

        # derive(*()) is the same as derive(): zero positional models
        # does not create a local declaration (inheritance still applies).
        if models:
            reg["models"][derived] = models

        scenes.append(derived)

    return scenes, styles, pool, reg


def _chain(obj, reg):
    """Oracle for precedence: Scene, its Style, parent, parent's Style..."""
    sources = []

    while obj is not None:
        sources.append(obj)

        if reg["style"][obj] is not None:
            sources.append(reg["style"][obj])

        obj = reg["parent"][obj]

    return sources


def _expected_color(obj, key, reg):
    for source in _chain(obj, reg):
        if key in reg["color"][source]:
            return reg["color"][source][key]

    return MISSING


def _expected_direct(obj, name, default, reg):
    for source in _chain(obj, reg):
        if source in reg[name]:
            return reg[name][source]

    return default


def _apply(rnd, scenes, styles, pool, reg, op):
    target = rnd.choice(scenes + styles)

    if op == COLOR_SET:
        key, value = rnd.choice(KEYS), rnd.random()
        target.color[key] = value
        reg["color"][target][key] = value
    elif op == COLOR_DEL:
        key = rnd.choice(KEYS)
        del target.color[key]
        reg["color"][target].pop(key, None)
    elif op == COLOR_MAP:
        new = {
            key: rnd.random()
            for key in rnd.sample(KEYS, rnd.randint(0, len(KEYS)))
        }
        target.color = new
        reg["color"][target] = dict(new)
    elif op == COLOR_CLEAR:
        del target.color
        reg["color"][target].clear()
    elif op == BG_SET:
        value = rnd.choice(("white", "gray", "black"))
        target.background = value
        reg["bg"][target] = value
    elif op == BG_DEL:
        del target.background
        reg["bg"].pop(target, None)
    elif op == MODELS_SET and target in scenes:
        value = rnd.sample(pool, rnd.randint(0, len(pool)))
        target.models = tuple(value)
        reg["models"][target] = tuple(value)
    elif op == MODELS_DEL and target in scenes:
        del target.models
        reg["models"].pop(target, None)
    elif op == STYLE_SET and target in scenes:
        new = rnd.choice(styles + [None])
        target.style = new
        reg["style"][target] = new


def _check(scenes, styles, reg, context):
    for obj in scenes + styles:
        name = reg["name"][obj]

        for key in KEYS:
            real = obj.color.get(key, MISSING)
            expected = _expected_color(obj, key, reg)
            assert real == expected, (
                f"{context}: color[{key!r}] on {name}: "
                f"real={real!r} expected={expected!r}"
            )

        assert obj.background == _expected_direct(obj, "bg", "white", reg), (
            f"{context}: background on {name}"
        )

    for scene in scenes:
        name = reg["name"][scene]
        assert scene.models == _expected_direct(scene, "models", (), reg), (
            f"{context}: models on {name}"
        )
        assert scene.style is reg["style"][scene], (
            f"{context}: style on {name}"
        )


@pytest.mark.parametrize("seed", range(SEEDS))
def test_fuzz_against_oracle(seed):
    rnd = random.Random(seed)
    scenes, styles, pool, reg = _build(rnd)

    # Obtained before any operation: it must stay live.
    mapping = scenes[0].color

    for step in range(STEPS):
        op = rnd.choice(OPERATIONS)
        _apply(rnd, scenes, styles, pool, reg, op)
        _check(scenes, styles, reg, f"seed={seed} step={step} op={op}")

    expected = {
        key: value
        for key in KEYS
        if (value := _expected_color(scenes[0], key, reg)) != MISSING
    }
    assert dict(mapping) == expected
    assert dict(mapping) == dict(mapping.items())


def test_fuzz_reaches_interesting_states():
    """If the fuzz never reaches these states, it proves almost nothing."""
    saw_style_color = saw_child_overriding = saw_inherited_models = False

    for seed in range(SEEDS):
        rnd = random.Random(seed)
        scenes, styles, pool, reg = _build(rnd)

        for _ in range(STEPS):
            _apply(rnd, scenes, styles, pool, reg, rnd.choice(OPERATIONS))

        if any(reg["color"][style] for style in styles):
            saw_style_color = True

        for scene in scenes:
            parent = reg["parent"][scene]

            if parent is not None and any(
                key in reg["color"][scene] and key in reg["color"][parent]
                for key in KEYS
            ):
                saw_child_overriding = True

            if (
                parent is not None
                and scene not in reg["models"]
                and scene.models
            ):
                saw_inherited_models = True

    assert saw_style_color, "the fuzz never declared a color in a Style"
    assert saw_child_overriding, (
        "the fuzz never made a child override its parent"
    )
    assert saw_inherited_models, "the fuzz never exercised inherited models"
