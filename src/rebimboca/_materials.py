"""Translate IFC surface styles into view-local mesh materials."""

from functools import lru_cache, partial
from inspect import Parameter, signature
from typing import NamedTuple

import pygfx as gfx

from ._definition import resolve
from ._geometry import Occurrence
from ._ifc import surface_appearance
from ._material import DEFAULT_SHADING, Material, split
from ._style import _FALLBACK_SELECTABLE, dependencies


class Part(NamedTuple):
    """One visible occurrence with its resolved graphical material."""

    occurrence: Occurrence
    material: gfx.MeshAbstractMaterial


@lru_cache(maxsize=64)
def _material_options(material_type):
    """Find constructor keywords once per pygfx material class."""
    names = set()
    for cls in material_type.__mro__:
        for name, parameter in signature(cls).parameters.items():
            if parameter.kind in (
                Parameter.KEYWORD_ONLY,
                Parameter.POSITIONAL_OR_KEYWORD,
            ):
                names.add(name)
        if cls is gfx.Material:
            break
    return tuple(sorted(names))


def _variant(base, color, opacity, selectable=True):
    """Rebuild from current properties to avoid sharing uniforms."""
    if base.pick_write == selectable and color is None and opacity is None:
        return base
    options = {}
    for name in _material_options(type(base)):
        if name == "alpha_config" and base.alpha_mode != "custom":
            continue
        if hasattr(base, name):
            options[name] = getattr(base, name)
    options["pick_write"] = selectable
    if color is not None:
        options.update(color=color, color_mode="uniform")
    if opacity is not None:
        options["opacity"] = opacity
    try:
        return type(base)(**options)
    except TypeError as error:
        raise TypeError(
            f"Cannot reconstruct {type(base).__name__} for picking or "
            "local effects. Expose constructor options as attributes, "
            "or use pick_write=True without color, opacity or selectable "
            "overrides."
        ) from error


_CACHE_LIMIT = 1024


class Palette:
    """Reuse IFC materials and interpret user declarations per cycle."""

    def __init__(self):
        self._materials = {}
        self.interpreted = set()

    def _cached(self, key, factory):
        material = self._materials.get(key)
        if material is None:
            material = factory()
            self._materials[key] = material
            if len(self._materials) > _CACHE_LIMIT:
                self._materials.pop(next(iter(self._materials)))
        return material

    def resolve(self, visible, shapes):
        """Return triangle parts and finishes for one presentation."""
        interpreted = {}
        appearances = {}
        signatures = {}
        parts = {}
        finishes = _finishes(shapes.keys())
        self.interpreted = set()
        for element, shape in shapes.items():
            if shape is None:
                continue
            props = visible[element]
            color = props.get("color")
            opacity = props.get("opacity")
            selectable = props.get("selectable", _FALLBACK_SELECTABLE)
            if color is not None:
                color = tuple(gfx.Color(color))

            declaration = props.get("material")
            fallback, rules = split(declaration)
            for surface, occurrence in shape.items():
                finish = finishes(rules, element, surface)
                base = None
                if not finish and fallback is not None:
                    base = _interpret(fallback, surface, interpreted)
                    if isinstance(base, Material):
                        self.interpreted.add(base)
                        finish = finishes((base,), element, surface)
                        base = None
                if finish:
                    key = _finish_key(finish, color, opacity, selectable)
                    material = self._cached(
                        ("finish", *key), partial(_make, *key)
                    )
                elif base is None:
                    key = _base_appearance(
                        surface, color, opacity, selectable, appearances
                    )
                    material = self._cached(
                        ("base", *key), lambda key=key: _make(*key)
                    )
                else:
                    signature = signatures.get(base)
                    if signature is None:
                        signature = signatures[base] = _signature(base)
                    key = (
                        "variant",
                        base,
                        signature,
                        color,
                        opacity,
                        selectable,
                    )
                    material = self._cached(
                        key,
                        partial(_variant, base, color, opacity, selectable),
                    )
                parts[element, surface] = Part(occurrence, material)
        return parts


def _finishes(elements):
    """Reuse answers within one draw when only the surface matters."""
    tables = {}
    snapshots = {}

    def lookup(rules, element, surface):
        if not rules:
            return None
        if rules not in tables:
            scopes = dependencies(rules).selections
            by_element = any(
                not elements.isdisjoint(scope()) for scope in scopes
            )
            tables[rules] = None if by_element else {}
        table = tables[rules]
        if table is None:
            return resolve(
                rules, element, surface=surface, snapshots=snapshots
            )
        if surface not in table:
            table[surface] = resolve(
                rules, surface=surface, snapshots=snapshots
            )
        return table[surface]

    return lookup


def _finish_key(finish, color, opacity, selectable):
    if color is None:
        color = finish.get("color", "white")
        if not isinstance(color, str):
            color = tuple(gfx.Color(color))
    return (
        color,
        finish.get("opacity", 1) if opacity is None else opacity,
        selectable,
        finish.get("shading", DEFAULT_SHADING),
        finish.get("blend"),
        finish.get("side", "both"),
    )


def native(finish):
    """Create a standalone native snapshot, outside the view cache."""
    return _make(*_finish_key(finish, None, None, False))


def _signature(base):
    """Snapshot the live material options used to rebuild a variant."""
    values = []
    for name in _material_options(type(base)):
        if name == "alpha_config" and base.alpha_mode != "custom":
            continue
        if hasattr(base, name):
            values.append((name, _freeze(getattr(base, name))))
    return tuple(values)


def _freeze(value):
    if isinstance(value, (str, bytes, int, float, bool, type(None))):
        return value
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, dict):
        return tuple(
            sorted((_freeze(k), _freeze(v)) for k, v in value.items())
        )
    try:
        hash(value)
    except TypeError:
        return repr(value)
    return value


def _base_appearance(surface, color, opacity, selectable, appearances):
    if surface not in appearances:
        appearances[surface] = surface_appearance(surface)
    original, alpha = appearances[surface]
    return (
        original if color is None else color,
        alpha if opacity is None else opacity,
        selectable,
    )


def _interpret(declaration, surface, interpreted):
    if not callable(declaration):
        return declaration
    token = id(declaration), surface
    if token in interpreted:
        return interpreted[token]
    material = declaration(surface)
    if material is not None and not isinstance(
        material, (Material, gfx.MeshAbstractMaterial)
    ):
        raise TypeError("Expected interpreter to return a material or None")
    interpreted[token] = material
    return material


def _make(
    color,
    opacity,
    selectable=True,
    shading=DEFAULT_SHADING,
    blend=None,
    side="both",
):
    # Weighted blending keeps translucent batches independent of order.
    alpha_mode = "weighted_blend" if opacity < 1 else "auto"
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        alpha_mode=blend or alpha_mode,
        flat_shading=shading == "flat",
        side=side,
        pick_write=selectable,
    )
