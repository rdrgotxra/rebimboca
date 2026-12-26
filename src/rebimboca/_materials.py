"""Materialize declarative styles and materials for pygfx."""

from functools import lru_cache, partial
from inspect import Parameter, signature
from typing import NamedTuple

import pygfx as gfx

from ._definition import (
    Restriction,
    _applicable,
    _Context,
    dependencies,
)
from ._geometry import Occurrence
from ._ifc import surface_appearance
from ._material import DEFAULT_SHADING, Material
from ._style import _FALLBACK_SELECTABLE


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


def _is_material_declaration(value):
    if isinstance(value, Material):
        return True
    if isinstance(value, Restriction):
        return isinstance(value.source, Material)
    if isinstance(value, tuple):
        return all(_is_material_declaration(item) for item in value)
    return False


def _declaration_sources(value):
    if isinstance(value, tuple):
        for item in value:
            yield from _declaration_sources(item)
    else:
        yield value


def _material_declaration(value, context, snapshots=None):
    """Resolve Material rules or a tuple of them for a context."""
    props = {}
    decisions = {}
    definitions = set()
    for definition, path in _applicable(
        _declaration_sources(value),
        context,
        paths=True,
        snapshots=snapshots,
    ):
        definitions.add(definition)
        for name, declared in definition._declarations(context).items():
            props.setdefault(name, declared)
            decisions.setdefault(name, []).append(
                {
                    "layer": "material",
                    "style": definition,
                    "definition": definition,
                    "path": path,
                    "value": declared,
                }
            )
    return props, decisions, definitions


class _Appearance(NamedTuple):
    props: dict
    decisions: dict
    fallback: object | None
    base: gfx.MeshAbstractMaterial | None
    definitions: set
    interpreted: tuple


def _layers_for(visible, element):
    if hasattr(visible, "sources") and element in visible.sources:
        return visible.sources[element]
    if hasattr(visible, "layers"):
        return visible.layers
    return None


def _material_declarations(layers, props, element, surface):
    if layers is None:
        declaration = props.get("material")
        if declaration is None:
            return ()
        return ((None, (), declaration),)
    context = _Context(element, surface)
    found = []
    for style, path in _applicable(layers, context, paths=True):
        declarations = style._declarations(context)
        if "material" in declarations:
            found.append((style, path, declarations["material"]))
    return tuple(found)


def _resolve_appearance(
    visible,
    element,
    surface,
    *,
    evaluate,
    interpreted=None,
    calls=None,
    snapshots=None,
):
    if interpreted is None:
        interpreted = {}
    props = visible[element]
    layers = _layers_for(visible, element)
    declarations = _material_declarations(layers, props, element, surface)
    context = _Context(element, surface)
    values = {}
    decisions = {}
    fallback = None
    base = None
    definitions = set()
    outputs = []
    for style, path, declaration in declarations:
        if declaration is None:
            continue
        if _is_material_declaration(declaration):
            material_props, material_decisions, material_defs = (
                _material_declaration(declaration, context, snapshots)
            )
            definitions.update(material_defs)
            for key, value in material_props.items():
                values.setdefault(key, value)
            for key, entries in material_decisions.items():
                decisions.setdefault(key, []).extend(entries)
            continue
        # Native materials and interpreters are complete for a context.
        # Higher declarative properties still take precedence.
        if callable(declaration):
            if not evaluate:
                fallback = fallback or declaration
                break
            if calls is not None:
                calls.add(declaration)
            result = _interpret(declaration, surface, interpreted)
            if result is None:
                break
            if _is_material_declaration(result):
                outputs.append(result)
                material_props, material_decisions, material_defs = (
                    _material_declaration(result, context, snapshots)
                )
                definitions.update(material_defs)
                for key, value in material_props.items():
                    values.setdefault(key, value)
                for key, entries in material_decisions.items():
                    decisions.setdefault(key, []).extend(entries)
                continue
            base = result
            break
        if isinstance(declaration, gfx.MeshAbstractMaterial):
            base = declaration
            break
    return _Appearance(
        values, decisions, fallback, base, definitions, tuple(outputs)
    )


def explain_appearance(visible, element, surface):
    """Describe the surface material without running interpreters."""
    resolved = _resolve_appearance(visible, element, surface, evaluate=False)
    return {
        "resolved": resolved.props,
        "decisions": resolved.decisions,
        "fallback": resolved.fallback,
    }


def explain_appearance_layers(layers, element, surface):
    """Describe a standalone style's surface material."""
    visible = _LayerVisible({element: {}}, layers)
    return explain_appearance(visible, element, surface)


class _LayerVisible(dict):
    def __init__(self, items, layers):
        super().__init__(items)
        self.layers = layers
        self.sources = {element: layers for element in self}


class Palette:
    """Reuse IFC materials and interpret user declarations per cycle."""

    def __init__(self):
        self._materials = {}
        self.materials = set()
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
        self.materials = set()
        self.interpreted = set()
        dynamic_styles = set()
        dynamic_selections = set()
        view = getattr(visible, "view", None)
        for element, shape in shapes.items():
            if shape is None:
                continue
            props = visible[element]
            color = props.get("color")
            if color is not None:
                color = tuple(gfx.Color(color))
            opacity = props.get("opacity")
            selectable = props.get("selectable", _FALLBACK_SELECTABLE)
            for surface, occurrence in shape.items():
                appearance = _resolve_appearance(
                    visible,
                    element,
                    surface,
                    evaluate=True,
                    interpreted=interpreted,
                    calls=self.interpreted,
                )
                self.materials.update(appearance.definitions)
                for output in appearance.interpreted:
                    deps = dependencies((output,))
                    self.materials.update(deps.styles)
                    dynamic_styles.update(deps.styles)
                    dynamic_selections.update(deps.selections)

                if appearance.props:
                    original, alpha = _appearance_of(surface, appearances)
                    material_color = appearance.props.get("color", original)
                    if color is not None:
                        material_color = color
                    material_opacity = appearance.props.get("opacity", alpha)
                    effective_opacity = (
                        opacity if opacity is not None else material_opacity
                    )
                    shading = appearance.props.get("shading", DEFAULT_SHADING)
                    blend = appearance.props.get("blend")
                    if blend is None:
                        blend = (
                            "weighted_blend"
                            if effective_opacity < 1
                            else "auto"
                        )
                    side = appearance.props.get("side", "both")
                    key = (
                        "material",
                        _freeze(material_color),
                        _freeze(effective_opacity),
                        selectable,
                        shading,
                        blend,
                        side,
                    )
                    material = self._cached(
                        key,
                        partial(
                            _make,
                            material_color,
                            effective_opacity,
                            selectable,
                            shading=shading,
                            blend=blend,
                            side=side,
                        ),
                    )
                elif appearance.base is not None:
                    base = appearance.base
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
                else:
                    key = _base_appearance(
                        surface, color, opacity, selectable, appearances
                    )
                    material = self._cached(
                        ("base", *key), lambda key=key: _make(*key)
                    )
                parts[element, surface] = Part(occurrence, material)
        if view is not None:
            view._bind_dynamic(dynamic_styles, dynamic_selections)
        return parts


def _appearance_of(surface, appearances):
    if surface not in appearances:
        appearances[surface] = surface_appearance(surface)
    return appearances[surface]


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
    if material is not None and not (
        _is_material_declaration(material)
        or isinstance(material, gfx.MeshAbstractMaterial)
    ):
        raise TypeError("Expected interpreter to return a material or None")
    interpreted[token] = material
    return material


def _make(
    color,
    opacity,
    selectable=True,
    *,
    shading=DEFAULT_SHADING,
    blend=None,
    side="both",
):
    if blend is None:
        blend = "weighted_blend" if opacity < 1 else "auto"
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        alpha_mode=blend,
        flat_shading=shading == "flat",
        side=side,
        pick_write=selectable,
    )
