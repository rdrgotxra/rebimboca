"""Keep an architectural view independent of its presentation."""

from ._style import Style


class View:
    """Associate a style with a view that can be opened and closed."""

    __slots__ = ("__weakref__", "_style", "_viewport")

    def __init__(self, *, style=None):
        self._viewport = None
        self.style = Style() if style is None else style

    @property
    def style(self):
        """The live style associated with this view."""
        return self._style

    @style.setter
    def style(self, style):
        if not isinstance(style, Style):
            raise TypeError("style expects Style")
        if self._viewport is not None:
            self._style._unsubscribe(self)
        self._style = style
        if self._viewport is not None:
            self._style._subscribe(self)
            self._refresh()

    def _refresh(self):
        if self._viewport is not None:
            self._viewport.update(self._style.resolve())

    def show(self):
        """Open or reuse a viewport. Return its canvas in notebooks."""
        if self._viewport is not None:
            return self._viewport.show()

        from ._viewport import Viewport

        viewport = Viewport(self._style.resolve(), on_close=self._closed)
        self._viewport = viewport
        try:
            self._style._subscribe(self)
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
            self._style._unsubscribe(self)
            self._viewport = None
