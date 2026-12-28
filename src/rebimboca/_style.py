"""Declare interventions on elements and views."""

from . import _validate
from ._definition import Setting, _Definition, validate_sources
from ._material import DEFAULT_SELECTABLE, Material

_FALLBACK_VISIBLE = True
_FALLBACK_BACKGROUND = "white"


class Style(_Definition):
    """Compose styles and finishes, then apply local settings."""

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
        **extra,
    ):
        validate_style(sources)
        super().__init__(
            sources,
            name,
            description,
            visible=visible,
            selectable=selectable,
            opacity=opacity,
            color=color,
            background=background,
            **extra,
        )


def validate_style(value):
    """Accept the same contributions in a view and a composed style."""
    return validate_sources(value, Style, Material)
