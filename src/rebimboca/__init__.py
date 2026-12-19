"""Compose declarative styles for architectural representation."""

from . import styles
from ._style import Style
from ._view import View, select, selection, update
from .styles import ghost, hidden, selected, visible

__all__ = [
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
