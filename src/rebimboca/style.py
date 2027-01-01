"""Offer shared styles for architectural studies."""

from . import _ifc
from ._definition import Setting as _Setting
from ._query import surface as _surface
from ._selection import selection as _selection
from ._style import Style as _Style
from .material import acrylic, cardboard, concrete, glass, wood
from .scene import night, studio

__all__ = [
    "acrylic",
    "alert",
    "cardboard",
    "concrete",
    "default",
    "ghost",
    "glass",
    "hidden",
    "highlight",
    "maquette",
    "night",
    "selected",
    "studio",
    "visible",
    "wood",
]


class _Ghost(_Style):
    """Use one unlit coverage mask across the entire context."""

    __slots__ = ()

    screen_mask = _Setting(bool)


selected = _Style(color="#ff9d00", opacity=1)
highlight = _Style(color="#ffb000")
alert = _Style(color="#ff6347")
ghost = _Ghost(
    color="#b6c2ce",
    model="unlit",
    screen_mask=True,
    opacity=0.25,
    selectable=False,
    cast_shadow=False,
)

hidden = _Style(visible=False)
visible = _Style(visible=True)
default = _Style(selected @ _selection, background="#e3e9ee")


def _transparent(surface):
    return (
        hasattr(surface, "Styles") and _ifc.surface_appearance(surface)[1] < 1
    )


maquette = _Style(cardboard, acrylic @ _surface(_transparent))
