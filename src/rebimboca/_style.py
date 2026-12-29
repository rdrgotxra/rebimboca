"""Group and distribute ordered contributions to content."""

from ._behavior import Behavior
from ._definition import Composition, _Content, _Node, as_tuple
from ._material import Material


class Style(_Content, _Node):
    """Group styles, materials, behaviors and restrictions in order."""

    __slots__ = ()
    composition = Composition(Material, Behavior, restrictions=True)

    def __init__(self, *sources, name=None, description=None, **extra):
        super().__init__(sources, name, description)
        if extra:
            self._unknown(next(iter(extra)))


def validate_style(value):
    """Accept the same contributions in a view and a composed style."""
    Style.composition.validate(as_tuple(value))
    return value
