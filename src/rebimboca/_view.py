"""Keep an architectural view independent of its presentation."""

from ._models import models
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
    """Compose base and overlay sequences in order."""

    __slots__ = (
        "__weakref__",
        "_base",
        "_observed",
        "_overlay",
        "_viewport",
    )

    base = Styles()
    overlay = Styles()

    def __init__(self, *, base=(), overlay=()):
        self._viewport = None
        self._observed = set()
        self._base = ()
        self._overlay = ()
        self.base = base
        self.overlay = overlay

    def __repr__(self):
        """Summarize the base and overlay counts and the open state."""
        return (
            f"View(base={len(self.base)}, overlay={len(self.overlay)}, "
            f"open={self._viewport is not None})"
        )

    def resolve(self, element=_MISSING):
        """Resolve each property in sequence order, even when closed."""
        return resolve_sequence(self.base + self.overlay, element)

    def _rules(self):
        """Return ordered (scope, effects) pairs for the graphics."""
        return tuple(
            (style.scope, style._resolve_element())
            for style in self.base + self.overlay
        )

    def _dependencies(self):
        return {
            node
            for style in self.base + self.overlay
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
            self._viewport.sync(models, self._rules())

    def show(self):
        """Open or reuse a viewport. Return its canvas in notebooks."""
        if self._viewport is not None:
            return self._viewport.show()

        from ._viewport import Viewport

        viewport = Viewport(self.resolve(), on_close=self._closed)
        self._viewport = viewport
        try:
            self._observe(self._dependencies())
            models._observers.add(self)
            viewport.sync(models, self._rules())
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
            models._observers.discard(self)
            self._viewport = None
