"""Share backgrounds and lighting for architectural studies."""

from ._environment import Environment as _Environment

__all__ = ["default", "night", "studio"]

default = _Environment(background="#e3e9ee")
studio = _Environment(
    background="#f5f2ec",
    ambient_intensity=0.8,
    sun_intensity=2,
    sun_direction=(3, -4, 5),
    shadows=True,
)
night = _Environment(
    background="#070c18",
    ambient_color="#a8bde8",
    ambient_intensity=0.45,
    sun_color="#d6e5ff",
    sun_intensity=0.8,
    sun_direction=(-3, 2, 2),
)
