"""Declare interventions on elements and views."""

from typing import NamedTuple

from . import _validate
from ._definition import (
    Restriction,
    Setting,
    _Definition,
    as_tuple,
)
from ._material import DEFAULT_SHADING, Material
from ._selection import _ElementSet

_FALLBACK_VISIBLE = True
_FALLBACK_SELECTABLE = True
_FALLBACK_BACKGROUND = "white"


class Style(_Definition):
    """Compose representation rules, then apply local declarations."""

    __slots__ = ()

    visible = Setting(
        bool,
        "element",
        default=_FALLBACK_VISIBLE,
        doc="Whether the element is drawn.",
    )
    selectable = Setting(
        bool,
        "element",
        default=_FALLBACK_SELECTABLE,
        doc="Whether the pointer may select the element.",
    )
    opacity = Setting(
        _validate.opacity,
        "element",
        doc="Opacity override for the element.",
    )
    color = Setting(
        _validate.color,
        "element",
        doc="Uniform color replacing the IFC appearance.",
    )
    background = Setting(
        _validate.color,
        "view",
        default=_FALLBACK_BACKGROUND,
        doc="Background color for the view.",
    )
    material = Setting(
        Material._validate_sources,
        "element",
        doc="Surface finishes in application order.",
    )

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        visible=None,
        selectable=None,
        opacity=None,
        color=None,
        background=None,
        material=None,
        **extra,
    ):
        Style._validate_sources(sources)
        super().__init__(
            sources,
            name,
            description,
            visible=visible,
            selectable=selectable,
            opacity=opacity,
            color=color,
            background=background,
            material=material,
            **extra,
        )

    def _collect(self, result, values):
        for name, value in values.items():
            if name == "material" and name in result:
                result[name] = (*as_tuple(value), *as_tuple(result[name]))
            else:
                result.setdefault(name, value)


class _Appearance(NamedTuple):
    color: str | tuple
    opacity: float
    selectable: bool
    shading: str
    blend: str
    side: str


def appearance(finish, props, original):
    """Apply material properties over IFC, then style overrides."""
    color, opacity = original
    color = props.get("color", finish.get("color", color))
    if not isinstance(color, (str, tuple)):
        color = tuple(color)
    opacity = props.get("opacity", finish.get("opacity", opacity))
    blend = "weighted_blend" if opacity < 1 else "auto"
    masked = finish.get("screen_mask", False)
    return _Appearance(
        color,
        opacity,
        props.get("selectable", _FALLBACK_SELECTABLE),
        "unlit" if masked else finish.get("shading", DEFAULT_SHADING),
        "screen_bayer" if masked else finish.get("blend", blend),
        finish.get("side", "both"),
    )


class _Dependencies(NamedTuple):
    definitions: set[_Definition]
    selections: set[_ElementSet]


def dependencies(sources):
    """Collect bindings once, even for currently empty scopes."""
    definitions = set()
    selections = set()
    pending = list(sources)
    while pending:
        item = pending.pop()
        if isinstance(item, Restriction):
            selections.update(item.selections)
            item = item.source
        if not isinstance(item, _Definition) or item in definitions:
            continue
        definitions.add(item)
        pending.extend(item.sources)
        if isinstance(item, Style) and "material" in item._element:
            pending.extend(as_tuple(item.material))
    return _Dependencies(definitions, selections)
