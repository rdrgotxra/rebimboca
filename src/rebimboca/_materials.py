"""Translate IFC surface styles into view-local mesh materials."""

from inspect import signature

import pygfx as gfx

from ._ifc import appearance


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
    """Reuse IFC materials and interpret user declarations per cycle."""

    def __init__(self):
        self._originals = {}

    def resolve(self, view, shapes, active):
        """Return triangle parts and finishes for one presentation."""
        interpreted = {}
        cache = {}
        originals = {}
        variants = {}
        parts = {}
        finishes = {}
        for element, shape in shapes.items():
            if shape is None:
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

            declaration = None if selected else props.get("material")
            for surface, triangles in shape.items():
                base = declaration
                if callable(declaration):
                    token = id(declaration), surface
                    if token not in interpreted:
                        interpreted[token] = _interpret(declaration, surface)
                    base = interpreted[token]
                if base is None:
                    if surface not in originals:
                        originals[surface] = appearance(surface)
                    original, alpha = originals[surface]
                    key = (
                        original if color is None else color,
                        alpha if opacity is None else opacity,
                    )
                    if key not in cache:
                        material = self._originals.get(key)
                        if material is None:
                            material = _make(*key)
                        cache[key] = material
                    material = cache[key]
                else:
                    # User materials can change between draws.
                    key = base, color, opacity
                    if key not in variants:
                        variants[key] = _variant(*key)
                    material = variants[key]
                part = element, surface
                parts[part] = triangles
                finishes[part] = material
        self._originals = cache
        return parts, finishes


def _interpret(function, surface):
    material = function(surface)
    if material is not None and not isinstance(
        material, gfx.MeshAbstractMaterial
    ):
        raise TypeError(
            "Expected interpreter to return a mesh material or None"
        )
    return material


def _make(color, opacity):
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        flat_shading=True,
        side="both",
        pick_write=True,
    )
