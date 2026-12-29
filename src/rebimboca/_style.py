"""Declare view conditions and ordered content compositions."""

from . import _validate
from ._definition import (
    Composition,
    Setting,
    _Definition,
    as_tuple,
)
from ._material import Material

_FALLBACK_BACKGROUND = "white"


class Style(_Definition):
    """Organize materials, styles and restrictions in application order.

    Assign global conditions such as background here. Use a Material
    for content. Restricting a style with @ skips all view conditions.
    """

    __slots__ = ()
    _domain = "view"
    composition = Composition(Material, restrictions=True)

    background = Setting(
        _validate.color,
        default=_FALLBACK_BACKGROUND,
        doc="Background color for the view.",
    )

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        background=None,
        **extra,
    ):
        super().__init__(
            sources,
            name,
            description,
            background=background,
            **extra,
        )


def validate_style(value):
    """Accept the same contributions in a view and a composed style."""
    Style.composition.validate(as_tuple(value))
    return value
