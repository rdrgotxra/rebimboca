"""Compose declarative styles for architectural representation."""

from . import styles
from ._context import select, update
from ._selection import Selection, selection
from ._style import Style
from ._view import View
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
