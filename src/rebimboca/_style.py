"""Declare interventions on elements and views."""

from typing import NamedTuple

from . import _validate
from ._definition import (
    Restriction,
    Setting,
    _Definition,
    as_tuple,
)
from ._material import split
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
        _validate.material,
        "element",
        doc="Mesh material or surface interpreter.",
        volatile=True,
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
        for item in sources:
            _validate.contribution(item)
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

    def _notify(self, setting):
        if setting.name == "material" and self._users:
            for view in tuple(self._users):
                view._bind_layers()
        super()._notify(setting)

    def _collect(self, result):
        for name, value in self._element.items():
            if name == "material" and name in result:
                result[name] = combine(value, result[name])
            else:
                result.setdefault(name, value)


def combine(lower, upper):
    """Keep lower finishes until a complete native replacement."""
    fallback, _ = split(upper)
    if fallback is not None:
        return upper
    return (*as_tuple(lower), *as_tuple(upper))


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
            selections.add(item.selection)
            selections.update(item.additional)
            item = item.source
        if not isinstance(item, _Definition) or item in definitions:
            continue
        definitions.add(item)
        pending.extend(item.sources)
        if isinstance(item, Style) and "material" in item._element:
            pending.extend(as_tuple(item.material))
    return _Dependencies(definitions, selections)
