"""Declare shared visual presets with editable local declarations."""

from ._behavior import Behavior
from ._definition import Setting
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
