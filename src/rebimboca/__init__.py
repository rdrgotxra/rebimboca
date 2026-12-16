"""Compose declarative styles for architectural representation."""

from . import styles
from ._models import Model, models
from ._style import Style
from ._view import View
from .styles import ghost, hidden, visible

__all__ = [
    "Model",
    "Style",
    "View",
    "ghost",
    "hidden",
    "models",
    "styles",
    "visible",
]
