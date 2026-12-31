"""Share finishes for physical models, context and highlights."""

from ._definition import Setting as _Setting
from ._material import Material as _Material

__all__ = [
    "acrylic",
    "alert",
    "cardboard",
    "concrete",
    "ghost",
    "glass",
    "highlight",
    "selected",
    "wood",
]


class _Ghost(_Material):
    """Use one unlit coverage mask across the entire context."""

    __slots__ = ()

    screen_mask = _Setting(bool)


selected = _Material(color="#ff9d00", opacity=1)
highlight = _Material(color="#ffb000")
alert = _Material(color="#ff6347")
ghost = _Ghost(color="#b6c2ce", model="unlit", screen_mask=True, opacity=0.25)
cardboard = _Material(color="#c4a77d", model="pbr", roughness=0.95, opacity=1)
acrylic = _Material(color="#c6e3eb", model="pbr", roughness=0.12, opacity=0.35)
glass = _Material(color="#afcfdf", model="pbr", roughness=0.06, opacity=0.2)
concrete = _Material(color="#bcbab4", model="pbr", roughness=0.9)
wood = _Material(color="#ac784f", model="pbr", roughness=0.65)
