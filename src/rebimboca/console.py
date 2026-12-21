"""Use the native console with a shared cursor and named objects."""

from . import ActiveSelection, Selection, Style, presets, update
from ._inspect import describe_view
from ._session import session
from ._style import _MISSING
from ._view import View as _View

__all__ = [
    "ActiveSelection",
    "Selection",
    "Style",
    "View",
    "presets",
    "session",
    "update",
]


class View(_View):
    """A view in the console session, with a default window."""

    __slots__ = ()

    def __init__(
        self,
        *,
        selection=session.selection,
        source=(),
        exclude=(),
        style=_MISSING,
        overlay=_MISSING,
    ):
        super().__init__(
            selection=selection,
            source=source,
            exclude=exclude,
            style=style,
            overlay=overlay,
        )
        session._live.add(self)

    def __repr__(self):
        name = session.views._name(self)
        prefix = f"views[{name!r}] = " if name else ""
        return prefix + describe_view(self, names=session.styles)

    def show(self):
        """Open or reuse the default window."""
        from ._viewport import show

        return show(self)
