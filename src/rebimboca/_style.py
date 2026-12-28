"""Compose materials and declare behavior and view conditions."""

from . import _validate
from ._definition import (
    Composition,
    Setting,
    _Definition,
    as_tuple,
)
from ._material import DEFAULT_SELECTABLE, Material

_FALLBACK_VISIBLE = True
_FALLBACK_BACKGROUND = "white"


class Style(_Definition):
    """Compose sources and control visibility, picking and the view."""

    __slots__ = ("_view",)
    _domains = ("content", "view")
    composition = Composition(Material, restrictions=True)

    visible = Setting(
        bool,
        default=_FALLBACK_VISIBLE,
        doc="Whether the targeted content is drawn.",
    )
    selectable = Setting(
        bool,
        default=DEFAULT_SELECTABLE,
        doc="Whether the pointer may select the element.",
    )
    background = Setting(
        _validate.color,
        scope="view",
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
        background=None,
        **extra,
    ):
        super().__init__(
            sources,
            name,
            description,
            visible=visible,
            selectable=selectable,
            background=background,
            **extra,
        )


def validate_style(value):
    """Accept the same contributions in a view and a composed style."""
    Style.composition.validate(as_tuple(value))
    return value
