"""Compose shared styles from the material and behavior libraries."""

from . import _ifc
from . import behavior as _behavior
from . import environment as _environment
from . import material as _material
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

acrylic = _Style(material=_material.acrylic)
cardboard = _Style(material=_material.cardboard)
concrete = _Style(material=_material.concrete)
glass = _Style(material=_material.glass)
wood = _Style(material=_material.wood)
studio = _Style(environment=_environment.studio)
night = _Style(environment=_environment.night)
selected = _Style(material=_material.selected)
default = _Style(selected @ _selection, environment=_environment.default)
highlight = _Style(material=_material.highlight)
alert = _Style(material=_material.alert)
hidden = _Style(behavior=_behavior.hidden)
visible = _Style(behavior=_behavior.visible)
ghost = _Style(material=_material.ghost, behavior=_behavior.ghost)


def _transparent(surface):
    return (
        hasattr(surface, "Styles") and _ifc.surface_appearance(surface)[1] < 1
    )


maquette = _Style(
    material=(_material.cardboard, _material.acrylic @ _surface(_transparent))
)
