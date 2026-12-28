"""Declare shared visual presets with editable local declarations."""

from ._definition import Setting
from ._material import Material
from ._style import Display, Environment, Style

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

    screen_mask = Setting(
        bool,
        "element",
    )


default = Environment(background="#e3e9ee")
selected = Display(color="#ff9d00", opacity=1)
highlight = Display(color="#ffb000")
hidden = Display(visible=False)
visible = Display(visible=True)
ghost = Style(
    _Ghost(color="#b6c2ce", screen_mask=True),
    Display(opacity=0.25, selectable=False),
)
alert = Display(color="#ff6347")
