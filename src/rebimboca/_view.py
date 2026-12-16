"""Keep an architectural view independent of its presentation."""

from ._style import _MISSING, Style, resolve_sequence, selection_set


def _coerce_styles(value):
    """Capture a Style or an ordered iterable of Styles as a tuple."""
    if isinstance(value, Style):
        return (value,)
    if isinstance(value, (set, frozenset)):
        raise TypeError("Styles must be ordered")
    try:
        items = iter(value)
    except TypeError:
        raise TypeError("Expected a Style or an ordered iterable") from None
    styles = tuple(items)
    for style in styles:
        if not isinstance(style, Style):
            raise TypeError("Expected Style instances")
    return styles


class Component:
    """Normalize one View attribute and refresh on change."""

    def __init__(self, normalize, empty, *, observe=False):
        self.normalize = normalize
        self.empty = empty
        self.observe = observe

    def __set_name__(self, owner, name):
        self.storage = f"_{name}"

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return getattr(instance, self.storage)

    def __set__(self, instance, value):
        value = self.normalize(value)
        if getattr(instance, self.storage, _MISSING) == value:
            return
        setattr(instance, self.storage, value)
        instance._refresh(update_dependencies=self.observe)

    def __delete__(self, instance):
        self.__set__(instance, self.empty)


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
    style = Component(_coerce_styles, (), observe=True)
    overlay = Component(_coerce_styles, (), observe=True)

    def __init__(self, *, source=(), exclude=(), style=(), overlay=()):
        self._viewport = None
        self._observed = set()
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
        if element is not _MISSING and (
            element not in self.source or element in self.exclude
        ):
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
        for node in self._observed - dependencies:
            node._observers.discard(self)
        for node in dependencies - self._observed:
            node._observers.add(self)
        self._observed = dependencies

    def _refresh(self, *, update_dependencies=False):
        if self._viewport is None:
            return
        if update_dependencies:
            self._observe(self._dependencies())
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
