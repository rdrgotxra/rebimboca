"""Declare shared visual presets with editable local declarations."""

from ._behavior import Behavior
from ._definition import Setting, _Restriction
from ._environment import Environment
from ._material import Material
from ._selection import selection
from ._style import Style

__all__ = [
    "alert",
    "default",
    "ghost",
    "hidden",
    "highlight",
    "selected",
    "visible",
]


class _Ghost(Material):
    """Use one unlit coverage mask across the entire context."""

    __slots__ = ()

    screen_mask = Setting(bool)


selected = Style(material=Material(color="#ff9d00", opacity=1))
default = Style(
    selected @ selection, environment=Environment(background="#e3e9ee")
)
highlight = Style(material=Material(color="#ffb000"))
hidden = Style(behavior=Behavior(visible=False))
visible = Style(behavior=Behavior(visible=True))
ghost = Style(
    material=_Ghost(
        color="#b6c2ce", model="unlit", screen_mask=True, opacity=0.25
    ),
    behavior=Behavior(selectable=False, cast_shadow=False),
)
alert = Style(material=Material(color="#ff6347"))


def _selection_rule(cursor):
    """Bind the default cursor contribution to a view."""
    for rule in reversed(default.composition):
        if (
            isinstance(rule, _Restriction)
            and len(rule.selections) == 1
            and rule.selection is selection
        ):
            return rule if cursor is selection else rule.source @ cursor
    return selected @ cursor
