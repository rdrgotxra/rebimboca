"""Share visibility and interaction rules for view content."""

from ._behavior import Behavior as _Behavior

__all__ = ["ghost", "hidden", "visible"]

hidden = _Behavior(visible=False)
visible = _Behavior(visible=True)
ghost = _Behavior(selectable=False, cast_shadow=False)
