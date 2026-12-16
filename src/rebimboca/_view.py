"""Keep an architectural view independent of its presentation."""

from ._style import _MISSING, Style, resolve_sequence, selection_set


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


class Component:
    """Normalize, store and observe one View attribute.

    All four View attributes share the same lifecycle: assignment
    normalizes and snapshots the value, any change recomposes the
    view (so an open viewport refreshes), and deletion resets it to
    its empty value. `style`/`overlay` and `source`/`exclude` differ
    only in normalization and empty value, so one descriptor serves
    them instead of four near-identical classes.
    """

    def __init__(self, normalize, empty):
        self.normalize = normalize
        self.empty = empty

    def __set_name__(self, owner, name):
        self.storage = f"_{name}"

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return getattr(instance, self.storage)

    def __set__(self, instance, value):
        setattr(instance, self.storage, self.normalize(value))
        instance._recompose()

    def __delete__(self, instance):
        setattr(instance, self.storage, self.empty)
        instance._recompose()


class View:
    """Compose content and representation for one presentation.

    Content (`source`/`exclude`) decides which elements belong to the
    view; representation (`style`/`overlay`) decides how they look and
    is applied in order, last declaration winning per property.
    """

    __slots__ = (
        "__weakref__",
        "_exclude",
        "_observed",
        "_overlay",
        "_source",
        "_style",
        "_viewport",
    )

    source = Component(selection_set, frozenset())
    exclude = Component(selection_set, frozenset())
    style = Component(_coerce_styles, ())
    overlay = Component(_coerce_styles, ())

    def __init__(self, *, source=(), exclude=(), style=(), overlay=()):
        self._viewport = None
        self._observed = set()
        self._source = frozenset()
        self._exclude = frozenset()
        self._style = ()
        self._overlay = ()
        self.source = source
        self.exclude = exclude
        self.style = style
        self.overlay = overlay

    def __repr__(self):
        """Summarize content, representation counts and open state."""
        return (
            f"View(source={len(self.source)}, "
            f"exclude={len(self.exclude)}, "
            f"style={len(self.style)}, overlay={len(self.overlay)}, "
            f"open={self._viewport is not None})"
        )

    def resolve(self, element=_MISSING):
        """Resolve each property in sequence order, even when closed."""
        if element is _MISSING:
            return resolve_sequence(self.style + self.overlay, element)
        # Content is a gate processed before representation: an
        # element outside `source` or inside `exclude` is not part of
        # the view, so no Style can revert the exclusion.
        if element not in self._source or element in self._exclude:
            return {"visible": False}
        return resolve_sequence(self.style + self.overlay, element)

    def _dependencies(self):
        # Repeated styles affect precedence but need one subscription.
        return {
            node
            for style in self.style + self.overlay
            for node in style._lineage()
        }

    def _observe(self, dependencies):
        # Diff subscriptions so only styles currently used are watched.
        for node in self._observed - dependencies:
            node._observers.discard(self)
        for node in dependencies - self._observed:
            node._observers.add(self)
        self._observed = dependencies

    def _recompose(self):
        # Only an open view has a viewport to observe and update.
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
            # Subscribe only while a viewport exists; a closed view
            # keeps its definition but not its observers.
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
