"""Compose declarative styles for architectural representation."""

from . import styles
from ._selection import Selection, selection
from ._style import Style
from ._view import View, select, update
from .styles import ghost, hidden, visible

__all__ = [
    "Selection",
    "Style",
    "View",
    "ghost",
    "hidden",
    "select",
    "selection",
    "styles",
    "update",
    "visible",
]
