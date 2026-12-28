"""Declare interventions on elements and views."""

from . import _validate
from ._definition import Setting, _Contribution, _Definition, validate_sources
from ._material import DEFAULT_SELECTABLE, Material

_FALLBACK_VISIBLE = True
_FALLBACK_BACKGROUND = "white"


class Style(_Contribution):
    """Group layers into a reusable representation."""

    __slots__ = ()

    def __init__(self, *layers, name=None, description=None):
        super().__init__(validate_layers(layers), name, description)

    @property
    def layers(self):
        """Live contributions in application order."""
        return self._sources


class Display(_Definition):
    """Control element visibility, picking and appearance overrides."""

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

    def __init__(
        self,
        *bases,
        name=None,
        description=None,
        visible=None,
        selectable=None,
        opacity=None,
        color=None,
        **extra,
    ):
        super().__init__(
            validate_sources(bases, Display),
            name,
            description,
            visible=visible,
            selectable=selectable,
            opacity=opacity,
            color=color,
            **extra,
        )


class Environment(_Definition):
    """Set global conditions for the entire view."""

    __slots__ = ()

    background = Setting(
        _validate.color,
        "view",
        default=_FALLBACK_BACKGROUND,
        doc="Background color for the view.",
    )

    def __init__(
        self, *bases, name=None, description=None, background=None, **extra
    ):
        super().__init__(
            validate_sources(bases, Environment),
            name,
            description,
            background=background,
            **extra,
        )

    def __matmul__(self, target):
        raise TypeError("An Environment applies to the entire view")


def validate_layers(value):
    """Accept the same contributions in a view and a composed style."""
    return validate_sources(value, Style, Display, Environment, Material)
