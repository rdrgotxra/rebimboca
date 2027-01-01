"""Offer shared styles for architectural studies."""

from . import _ifc
from ._definition import Setting as _Setting
from ._query import surface as _surface
from ._selection import selection as _selection
from ._style import Style as _Style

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
cardboard = _Style(color="#c4a77d", model="pbr", roughness=0.95, opacity=1)
acrylic = _Style(color="#c6e3eb", model="pbr", roughness=0.12, opacity=0.35)
glass = _Style(color="#afcfdf", model="pbr", roughness=0.06, opacity=0.2)
concrete = _Style(color="#bcbab4", model="pbr", roughness=0.9)
wood = _Style(color="#ac784f", model="pbr", roughness=0.65)

hidden = _Style(visible=False)
visible = _Style(visible=True)
default = _Style(selected @ _selection, background="#e3e9ee")

studio = _Style(
    background="#f5f2ec",
    ambient_intensity=0.8,
    sun_intensity=2,
    sun_direction=(3, -4, 5),
    shadows=True,
)
night = _Style(
    background="#070c18",
    ambient_color="#a8bde8",
    ambient_intensity=0.45,
    sun_color="#d6e5ff",
    sun_intensity=0.8,
    sun_direction=(-3, 2, 2),
)


def _transparent(surface):
    return (
        hasattr(surface, "Styles") and _ifc.surface_appearance(surface)[1] < 1
    )


maquette = _Style(cardboard, acrylic @ _surface(_transparent))
