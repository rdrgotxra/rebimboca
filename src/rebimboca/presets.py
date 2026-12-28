"""Declare shared visual presets with editable local declarations."""

from ._definition import Setting
from ._material import Material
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


default = Style(background="#e3e9ee")
selected = Material(color="#ff9d00", opacity=1)
highlight = Material(color="#ffb000")
hidden = Material(visible=False)
visible = Material(visible=True)
ghost = _Ghost(
    color="#b6c2ce",
    screen_mask=True,
    opacity=0.25,
    selectable=False,
)
alert = Material(color="#ff6347")
