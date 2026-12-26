"""Declare interventions on elements and views."""

from . import _validate
from ._definition import (
    Setting,
    _Definition,
    as_tuple,
)
from ._material import DEFAULT_SELECTABLE, Material

_FALLBACK_VISIBLE = True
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
        default=DEFAULT_SELECTABLE,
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

    def _direct_dependencies(self):
        return (*self.sources, *as_tuple(self.material))
