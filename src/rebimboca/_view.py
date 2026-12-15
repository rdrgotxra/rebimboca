"""Keep an architectural view independent of its presentation."""

from ._style import _MISSING, Style, resolve_sequence


def _coerce_styles(value):
    """Normalize a Style or an iterable of Styles into a tuple."""
    if isinstance(value, Style):
        return (value,)
    try:
        styles = tuple(value)
    except TypeError:
        raise TypeError(
            "styles expects a Style or an iterable of Styles"
        ) from None
    for style in styles:
        if not isinstance(style, Style):
            raise TypeError("styles expects Style instances")
    return styles


class Styles:
    """Validate and store one ordered sequence of styles on a View."""

    def __init__(self):
        self.name = None
        self.storage = None

    def __set_name__(self, owner, name):
        self.name = name
        self.storage = f"_{name}"

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return getattr(instance, self.storage)

    def __set__(self, instance, value):
        setattr(instance, self.storage, _coerce_styles(value))
        instance._recompose()

    def __delete__(self, instance):
        setattr(instance, self.storage, ())
        instance._recompose()


class View:
    """Compose a base style and overlays in order."""

    __slots__ = (
        "__weakref__",
        "_observed",
        "_overlay",
        "_style",
        "_viewport",
    )

    style = Styles()
    overlay = Styles()

    def __init__(self, *, style=(), overlay=()):
        self._viewport = None
        self._observed = set()
        self._style = ()
        self._overlay = ()
        self.style = style
        self.overlay = overlay

    def __repr__(self):
        """Summarize the style and overlay counts and the open state."""
        return (
            f"View(style={len(self.style)}, overlay={len(self.overlay)}, "
            f"open={self._viewport is not None})"
        )

    def resolve(self, element=_MISSING):
        """Resolve each property in sequence order, even when closed."""
        return resolve_sequence(self.style + self.overlay, element)

    def _dependencies(self):
        return {
            node
            for style in self.style + self.overlay
            for node in style._lineage()
        }

    def _observe(self, dependencies):
        for node in self._observed - dependencies:
            node._observers.discard(self)
        for node in dependencies - self._observed:
            node._observers.add(self)
        self._observed = dependencies

    def _recompose(self):
        if self._viewport is not None:
            self._observe(self._dependencies())
            self._refresh()

    def _refresh(self):
        if self._viewport is not None:
            self._viewport.update(self.resolve())

    def show(self):
        """Open or reuse a viewport. Return its canvas in notebooks."""
        if self._viewport is not None:
            return self._viewport.show()

        from ._viewport import Viewport

        viewport = Viewport(self.resolve(), on_close=self._closed)
        self._viewport = viewport
        try:
            self._observe(self._dependencies())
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
            self._observe(set())
            self._viewport = None
