"""Translate IFC surface styles into view-local mesh materials."""

from collections.abc import Mapping
from inspect import signature

import pygfx as gfx

from ._ifc import appearance
from ._meshes import Finish


def _variant(base, color, opacity):
    if base.pick_write and color is None and opacity is None:
        return base
    # Shallow copies share uniforms. Reconstruct through public options
    # so picking or a local overlay cannot mutate another view.
    options = {}
    for cls in type(base).__mro__:
        for name, parameter in signature(cls).parameters.items():
            if parameter.kind not in (
                parameter.KEYWORD_ONLY,
                parameter.POSITIONAL_OR_KEYWORD,
            ):
                continue
            if name == "alpha_config" and base.alpha_mode != "custom":
                continue
            if hasattr(base, name):
                options[name] = getattr(base, name)
        if cls is gfx.Material:
            break
    options["pick_write"] = True
    if color is not None:
        options.update(color=color, color_mode="uniform")
    if opacity is not None:
        options["opacity"] = opacity
    return type(base)(**options)


class Palette:
    """Reuse material variants for as long as they are displayed."""

    def __init__(self):
        self._cache = {}

    def resolve(self, view, shapes, active):
        """Return triangle parts and finishes for one presentation."""
        mapping = view.resolve().get("materials")
        cache = {}
        originals = {}
        parts = {}
        finishes = {}
        for element, shape in shapes.items():
            if shape is None or element in view.exclude:
                continue
            props = view.resolve(element)
            color = props.get("color")
            opacity = props.get("opacity")
            if not props.get("visible", True) or opacity == 0:
                continue
            selected = element in active
            if selected:
                color, opacity = "#ff9d00", 1
            if color is not None:
                color = tuple(gfx.Color(color))

            for surface, triangles in shape.parts.items():
                base = mapping
                if isinstance(mapping, Mapping):
                    base = mapping.get(surface)
                if selected:
                    base = None
                if base is None:
                    if surface not in originals:
                        originals[surface] = appearance(surface)
                    original, alpha = originals[surface]
                    key = (
                        None,
                        original if color is None else color,
                        alpha if opacity is None else opacity,
                    )
                else:
                    key = base, color, opacity
                if key not in cache:
                    material = self._cache.get(key)
                    if material is None:
                        material = _make(*key)
                    cache[key] = material
                part = element, surface
                parts[part] = triangles
                group = surface, color, opacity, selected
                finishes[part] = Finish(group, cache[key])
        self._cache = cache
        return parts, finishes


def _make(base, color, opacity):
    if base is not None:
        return _variant(base, color, opacity)
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        flat_shading=True,
        side="both",
        pick_write=True,
    )
