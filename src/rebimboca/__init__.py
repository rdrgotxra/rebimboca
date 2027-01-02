"""Compose and inspect live architectural representations."""

from . import camera, material, scene, style
from ._camera import Camera
from ._definition import Setting
from ._query import element, surface
from ._runtime import update
from ._selection import Selection, selection
from ._style import Style
from ._view import View

__all__ = [
    "Camera",
    "Selection",
    "Setting",
    "Style",
    "View",
    "camera",
    "element",
    "material",
    "scene",
    "selection",
    "style",
    "surface",
    "update",
]


def _protect_catalogs():
    """Keep the most specific name for each shared preset."""
    for catalog in (style, material, scene, camera):
        module = catalog.__name__.split(".")[-1]
        for name in catalog.__all__:
            getattr(catalog, name)._preset = f"{module}.{name}"


_protect_catalogs()
