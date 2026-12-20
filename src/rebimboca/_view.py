"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet

from . import styles
from ._geometry import Geometry, invalidate
from ._ifc import is_model
from ._selection import Selection, element_set, renew, selection, set_active
from ._style import _MISSING, Style, refresh_views

_views = WeakSet()
_updating = False


def select(*elements):
    """Replace the selection, or clear it with no arguments."""
    current = element_set(elements)
    delta = selection() ^ current
    if not delta:
        return
    changed = set_active(current)
    _refresh_affected(tuple(_views), frozenset(), changed, delta)


def update(model=_MISSING, *others):
    """Refresh all queries and invalidate all or selected IFC files."""
    global _updating
    if _updating:
        raise RuntimeError("Cannot call update() during an update")
    models = None
    if model is not _MISSING:
        files = (model, *others)
        if not all(is_model(file) for file in files):
            raise TypeError("Expected open IFC files")
        models = set(files)

    _updating = True
    try:
        _update(models)
    finally:
        _updating = False


def _update(models):
    views = tuple(_views)
    changed = renew()
    invalidate(models)
    _refresh_affected(views, models, changed)


def _refresh_affected(views, models, changed, delta=frozenset()):
    """Rebind all sources before the first viewport redraws."""
    affected = []
    for view in views:
        if view._apply_update(models, changed) or not delta.isdisjoint(
            view.source
        ):
            affected.append(view)
    refresh_views(affected)


_highlight = styles.selected @ selection


class Component:
    """Replace one of the public styles in the view's composition."""

    def __init__(self, position):
        self.position = position

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return instance._composition.sources[self.position]

    def __set__(self, instance, value):
        if not isinstance(value, Style):
            raise TypeError("Expected a Style. Compose with Style(a, b).")
        sources = list(instance._composition.sources)
        previous = sources[self.position]
        if previous is value:
            return
        sources[self.position] = value
        instance._composition = Style(*sources)
        if instance._viewport is not None:
            instance._observe(instance._dependencies())
            if any(s.sources or s._declared for s in (previous, value)):
                instance._refresh()

    def __delete__(self, instance):
        self.__set__(instance, Style())


class View:
    """Compose content and representation for one presentation.

    Content (`source`/`exclude`) decides which elements belong to the
    view; representation (`style`/`overlay`) decides how they look and
    is applied in order, last declaration winning per property.
    """

    __slots__ = (
        "__weakref__",
        "_composition",
        "_exclude",
        "_geometry",
        "_observed",
        "_source",
        "_viewport",
    )

    style = Component(0)
    overlay = Component(2)

    def __init__(
        self, *, source=(), exclude=(), style=styles.default, overlay=_MISSING
    ):
        self._viewport = None
        self._observed = set()
        self._source = Selection(source)
        self._rebind()
        self.exclude = exclude
        if overlay is _MISSING:
            overlay = Style()
        self._composition = Style(style, _highlight, overlay)
        _views.add(self)

    @property
    def source(self):
        """The frozen union of explicit elements and file products."""
        return self._source.elements

    @source.setter
    def source(self, value):
        source = Selection(value)
        changed = source.elements != self.source
        self._source = source
        if changed:
            self._rebind()
            self._refresh()

    @source.deleter
    def source(self):
        self.source = ()

    @property
    def exclude(self):
        """Current elements excluded before applying styles."""
        return self._exclude.elements

    @exclude.setter
    def exclude(self, value):
        previous = getattr(self, "_exclude", None)
        self._exclude = Selection(value)
        if previous is not None and previous.elements != self.exclude:
            self._refresh()

    @exclude.deleter
    def exclude(self):
        self.exclude = ()

    def _rebind(self):
        """Bind the current source to stores without triangulating."""
        self._geometry = Geometry(self.source)

    def _apply_update(self, models, changed):
        """Apply new selections and report whether to redraw."""
        source_changed = self._source in changed
        affected = (
            models is None
            or source_changed
            or self._exclude in changed
            or not models.isdisjoint(self._geometry.files)
            or any(
                s._scope in changed
                for layer in (self.style, self.overlay)
                for s in layer._iter_sources()
            )
        )
        if not affected:
            return False

        if source_changed:
            self._rebind()
        if self._viewport is not None and (
            source_changed
            or models is None
            or (models and self._geometry.only(models, self.exclude))
        ):
            self._viewport.reset_framing()
        return True

    def __repr__(self):
        """Summarize content, styles and open state."""
        return (
            f"View(source={len(self.source)}, "
            f"exclude={len(self.exclude)}, "
            f"style={self.style!r}, overlay={self.overlay!r}, "
            f"open={self._viewport is not None})"
        )

    def __contains__(self, element):
        """Return whether the element belongs to the view's content."""
        return element in self.source and element not in self.exclude

    def _resolve(self, element, origins=None, *, highlight=False):
        if element is not _MISSING and element not in self:
            return {"visible": False}
        result = {}
        for layer, style in zip(
            ("style", "selection", "overlay"), self._composition.sources
        ):
            if layer == "selection" and (
                not highlight or result.get("opacity") == 0
            ):
                continue
            style._apply(element, result, origins, layer)
        return result

    def resolve(self, element=_MISSING):
        """Resolve each property in sequence order, even when closed."""
        return self._resolve(element)

    def explain(self, element):
        """Explain membership and winning declarations."""
        reason = "included"
        if element not in self.source:
            reason = "outside"
        elif element in self.exclude:
            reason = "excluded"
        origins = {}
        resolved = self._resolve(element, origins)
        return {"content": reason, "resolved": resolved, "origins": origins}

    def render(self, size=(800, 600)):
        """Return a fitted RGBA image as a NumPy array."""
        from ._viewport import render

        return render(self, size)

    def _dependencies(self):
        # Repeated styles affect precedence but need one subscription.
        return set(self._composition._iter_sources())

    def _observe(self, dependencies):
        for node in self._observed - dependencies:
            node._observers.discard(self)
        for node in dependencies - self._observed:
            node._observers.add(self)
        self._observed = dependencies

    def _refresh(self):
        if self._viewport is not None:
            self._viewport.update(self)

    def show(self):
        """Open or reuse a viewport. Return its canvas in notebooks."""
        if self._viewport is not None:
            return self._viewport.show()

        from ._viewport import Viewport

        viewport = Viewport(self, on_close=self._closed)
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
