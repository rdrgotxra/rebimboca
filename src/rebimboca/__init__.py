"""Compose declarative styles for architectural representation."""

from . import presets
from ._runtime import update
from ._selection import ActiveSelection, Selection
from ._style import Style
from ._view import View

__all__ = [
    "ActiveSelection",
    "Selection",
    "Style",
    "View",
    "presets",
    "update",
]
