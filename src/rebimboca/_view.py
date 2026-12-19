"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet

from ._geometry import Geometry, invalidate
from ._ifc import is_model, products
from ._style import _MISSING, Style, _elements, element_set, resolve_sequence

_views = WeakSet()
_selection = frozenset()


def selection():
    """Return the current application selection."""
    return _selection


def select(*elements):
    """Replace the selection, or clear it with no arguments."""
    global _selection
    previous = _selection
    _selection = element_set(elements)
    changed = previous ^ _selection
    _refresh_views(v for v in _views if not changed.isdisjoint(v.source))


def _refresh_views(views):
    errors = []
    for view in tuple(views):
        try:
            view._refresh()
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if errors:
        raise ExceptionGroup("View updates failed", errors)


def update(model):
    """Refresh products and geometry after in-memory IFC edits."""
    if not is_model(model):
        raise TypeError("Expected an open IFC file")
    current = frozenset(products(model))
    invalidate(model)
    affected = []
    for view in tuple(_views):
        groups = view._geometry.files
        if model not in view._models and model not in groups:
            continue
        if view._viewport is not None and all(
            file == model or elements <= view.exclude
            for file, (_, elements) in groups.items()
        ):
            view._viewport.reset_framing()
        if model in view._models:
            view._models[model] = current
            source = view._explicit.union(*view._models.values())
            if source != view.source:
                view._geometry = Geometry(source)
                view._source = source
        affected.append(view)
    _refresh_views(affected)


def style_sequence(value):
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
    """Normalize a collection and notify its View when it changes."""

    def __init__(self, normalize):
        self.normalize = normalize

    def __set_name__(self, owner, name):
        self._name = f"_{name}"

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return getattr(instance, self._name)

    def __set__(self, instance, value):
        value = self.normalize(value)
        if getattr(instance, self._name, _MISSING) == value:
            return
        setattr(instance, self._name, value)
        instance._on_change(self)

    def __delete__(self, instance):
        self.__set__(instance, ())


class _Source(Component):
    """Keep file origins even when membership is unchanged."""

    def __set__(self, instance, value):
        explicit = set()
        models = {}
        for item in _elements(value, set()):
            if is_model(item):
                models[item] = frozenset(products(item))
            else:
                explicit.add(item)
        explicit = frozenset(explicit)
        source = explicit.union(*models.values())
        if getattr(instance, self._name, _MISSING) != source:
            instance._geometry = Geometry(source)
        instance._explicit = explicit
        instance._models = models
        super().__set__(instance, source)


class View:
    """Compose content and representation for one presentation.

    Content (`source`/`exclude`) decides which elements belong to the
    view; representation (`style`/`overlay`) decides how they look and
    is applied in order, last declaration winning per property.
    """

    __slots__ = (
        "__weakref__",
        "_exclude",
        "_explicit",
        "_geometry",
        "_models",
        "_observed",
        "_overlay",
        "_source",
        "_style",
        "_viewport",
    )

    source = _Source(frozenset)
    exclude = Component(element_set)
    style = Component(style_sequence)
    overlay = Component(style_sequence)

    def __init__(self, *, source=(), exclude=(), style=(), overlay=()):
        self._viewport = None
        self._observed = set()
        self.source = source
        self.exclude = exclude
        self.style = style
        self.overlay = overlay
        _views.add(self)

    def __repr__(self):
        """Summarize content, representation counts and open state."""
        return (
            f"View(source={len(self.source)}, "
            f"exclude={len(self.exclude)}, "
            f"style={len(self.style)}, overlay={len(self.overlay)}, "
            f"open={self._viewport is not None})"
        )

    def __contains__(self, element):
        """Return whether the element belongs to the view's content."""
        return element in self.source and element not in self.exclude

    def resolve(self, element=_MISSING):
        """Resolve each property in sequence order, even when closed."""
        if element is not _MISSING and element not in self:
            return {"visible": False}
        return resolve_sequence(self.style + self.overlay, element)

    def explain(self, element):
        """Explain membership and winning declarations."""
        reason = "included"
        if element not in self.source:
            reason = "outside"
        elif element in self.exclude:
            reason = "excluded"
        origins = {}
        if reason == "included":
            for name in ("style", "overlay"):
                for index, style in enumerate(getattr(self, name)):
                    for key in style.resolve(element):
                        owner = next(
                            node
                            for node in style._lineage()
                            if key in node._declared
                        )
                        origins[key] = (name, index, owner)
        return {
            "content": reason,
            "resolved": self.resolve(element),
            "origins": origins,
        }

    def render(self, size=(800, 600)):
        """Return a fitted RGBA image as a NumPy array."""
        from ._viewport import render

        return render(self, size)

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

    def _on_change(self, component):
        if self._viewport is None:
            return
        if component in (View.style, View.overlay):
            self._observe(self._dependencies())
        self._refresh()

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
