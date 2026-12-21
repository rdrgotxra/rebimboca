"""Compose declarative styles for architectural representation."""

from . import styles
from ._selection import Selection
from ._session import session
from ._style import Style
from ._view import View
from .styles import ghost, hidden, visible

presets = styles
select = session.select
selection = session.selection
update = session.update

__all__ = [
    "Selection",
    "Style",
    "View",
    "ghost",
    "hidden",
    "presets",
    "select",
    "selection",
    "session",
    "styles",
    "update",
    "visible",
]
