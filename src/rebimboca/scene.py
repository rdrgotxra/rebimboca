"""Offer shared backgrounds and lighting for unrestricted use."""

from ._style import Style as _Style

__all__ = ["night", "studio"]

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
