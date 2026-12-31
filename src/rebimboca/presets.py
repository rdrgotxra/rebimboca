"""Keep the original names for shared styles."""

from ._definition import _Restriction
from ._selection import selection
from .style import alert, default, ghost, hidden, highlight, selected, visible

__all__ = [
    "alert",
    "default",
    "ghost",
    "hidden",
    "highlight",
    "selected",
    "visible",
]


def _selection_rule(cursor):
    """Bind the default cursor contribution to a view."""
    for rule in reversed(default.composition):
        if (
            isinstance(rule, _Restriction)
            and len(rule.selections) == 1
            and rule.selection is selection
        ):
            return rule if cursor is selection else rule.source @ cursor
    return selected @ cursor
