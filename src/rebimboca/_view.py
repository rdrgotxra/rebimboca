"""Keep an architectural view independent of its presentation."""

from contextvars import ContextVar

from ._style import _MISSING, Style

# An embedding host can supply a viewport just for its own session.
_viewport_factory = ContextVar("viewport_factory", default=None)


class View:
    """Keep a base style and an optional overlay across openings."""

    __slots__ = (
        "__weakref__",
        "_composition",
        "_overlay",
        "_style",
        "_viewport",
    )

    def __init__(self, *, style=None, overlay=None):
        self._viewport = None
        self._set_styles(Style() if style is None else style, overlay)

    @property
    def style(self):
        """The base representation, independent of the overlay."""
        return self._style

    @style.setter
    def style(self, style):
        self._set_styles(style, self._overlay)

    @property
    def overlay(self):
        """An optional style applied after the base style."""
        return self._overlay

    @overlay.setter
    def overlay(self, overlay):
        if overlay is None:
            raise TypeError("Use del view.overlay to remove the overlay")
        self._set_styles(self._style, overlay)

    @overlay.deleter
    def overlay(self):
        if self._overlay is not None:
            self._set_styles(self._style, None)

    def _set_styles(self, style, overlay):
        if not isinstance(style, Style):
            raise TypeError("style expects Style")
        if overlay is not None and not isinstance(overlay, Style):
            raise TypeError("overlay expects Style")

        # Observe one root because the layers may share sources.
        composition = style if overlay is None else style | overlay
        if self._viewport is not None:
            self._composition._unsubscribe(self)
        self._style = style
        self._overlay = overlay
        self._composition = composition
        if self._viewport is not None:
            self._composition._subscribe(self)
            self._refresh()

    def resolve(self, element=_MISSING):
        """Resolve both layers, even when the view is closed."""
        return self._composition.resolve(element)

    def _refresh(self):
        if self._viewport is not None:
            self._viewport.update(self.resolve())

    def show(self):
        """Open or reuse a viewport. Return its canvas in notebooks."""
        if self._viewport is not None:
            return self._viewport.show()

        factory = _viewport_factory.get()
        if factory is None:
            from ._viewport import Viewport

            factory = Viewport
        viewport = factory(self.resolve(), on_close=self._closed)
        self._viewport = viewport
        try:
            self._composition._subscribe(self)
            return viewport.show()
        except Exception:
            viewport.close()
            raise

    def close(self):
        """Close the presentation without discarding the view."""
        if self._viewport is not None:
            self._viewport.close()

    def _closed(self, viewport):
        if self._viewport is viewport:
            self._composition._unsubscribe(self)
            self._viewport = None
