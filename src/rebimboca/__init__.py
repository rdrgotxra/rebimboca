"""Compose declarative styles for architectural representation."""

from . import styles
from ._selection import Selection
from ._style import Style
from ._view import View, select, selection, update
from .styles import ghost, hidden, selected, visible

__all__ = [
    "Selection",
    "Style",
    "View",
    "ghost",
    "hidden",
    "select",
    "selected",
    "selection",
    "styles",
    "update",
    "visible",
]
