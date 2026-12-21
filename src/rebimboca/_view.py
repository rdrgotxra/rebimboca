"""Keep an architectural view independent of its presentation."""

from . import _context, styles
from ._selection import Selection, selection
from ._store import GeometrySource
from ._style import _MISSING, Contribution, Style, _Dependencies


def _empty(layer: Contribution):
    """Only a blank style can be replaced without redrawing."""
    return (
        isinstance(layer, Style)
        and not layer.sources
        and not layer._element
        and not layer._view
    )


def _is_visible(props):
    return props.get("visible", True) and props.get("opacity") != 0


class View:
    """Compose a working style and a temporary overlay.

    Both layers override shared defaults. Selection feedback applies
    last, only during presentation.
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

    def __init__(
        self, *, source=(), exclude=(), style=_MISSING, overlay=_MISSING
    ):
        self._viewport = None
        self._observed = _Dependencies(set(), set())
        self._source = Selection._bind(source)
        self._rebind()
        self.exclude = exclude
        if style is _MISSING:
            style = Style()
        if overlay is _MISSING:
            overlay = Style()
        self._composition = Style(styles.default, style, overlay)
        _context.views.add(self)

    @property
    def style(self):
        """The working representation, below the temporary overlay."""
        _, style, _ = self._composition.sources
        return style

    @style.setter
    def style(self, value):
        self._compose(style=value, overlay=self.overlay)

    @style.deleter
    def style(self):
        self.style = Style()

    @property
    def overlay(self):
        """The temporary intervention above the working style."""
        _, _, overlay = self._composition.sources
        return overlay

    @overlay.setter
    def overlay(self, value):
        self._compose(style=self.style, overlay=value)

    @overlay.deleter
    def overlay(self):
        self.overlay = Style()

    def _compose(self, *, style, overlay):
        """Replace one layer, preserving the other layer's identity."""
        if style is self.style and overlay is self.overlay:
            return
        previous, value = (
            (self.overlay, overlay)
            if style is self.style
            else (self.style, style)
        )
        self._composition = Style(styles.default, style, overlay)
        if self._viewport is not None:
            self._observe(self._dependencies())
            if not (_empty(previous) and _empty(value)):
                self._refresh()

    @property
    def source(self):
        """The frozen union of explicit elements and file products."""
        return self._source()

    @source.setter
    def source(self, value):
        source = Selection._bind(value)
        previous = self.source
        changed = source() != previous
        self._source = source
        if changed:
            self._rebind()
            if (
                self._viewport is not None
                and self._geometry.files
                and source().isdisjoint(previous)
            ):
                self._viewport.reset_framing()
            self._refresh()

    @source.deleter
    def source(self):
        self.source = ()

    @property
    def exclude(self):
        """Current elements excluded before applying styles."""
        return self._exclude()

    @exclude.setter
    def exclude(self, value):
        previous = getattr(self, "_exclude", None)
        self._exclude = Selection._bind(value)
        if previous is not None and previous() != self.exclude:
            self._refresh()

    @exclude.deleter
    def exclude(self):
        self.exclude = ()

    def _rebind(self):
        """Bind the current source to stores without triangulating."""
        self._geometry = GeometrySource(self.source)

    def _apply_update(self, models, changed, delta=frozenset()):
        """Rebind even closed views. Only open views need a redraw."""
        source_changed = self._source in changed
        if source_changed:
            self._rebind()
        if self._viewport is None:
            return False

        if source_changed or models is None:
            self._viewport.reset_framing()
            return True

        if not models.isdisjoint(self._geometry.files):
            if self._geometry.fully_covered_by(models, self.exclude):
                self._viewport.reset_framing()
            return True

        # An appearance change alone must preserve the camera.
        return (
            self._exclude in changed
            or not changed.isdisjoint(self._observed.selections)
            or not delta.isdisjoint(self.source)
        )

    def __repr__(self):
        """Summarize content, style, overlay and open state."""
        return (
            f"View(source={len(self.source)}, "
            f"exclude={len(self.exclude)}, "
            f"style={self.style!r}, overlay={self.overlay!r}, "
            f"open={self._viewport is not None})"
        )

    def __contains__(self, element):
        """Return whether the element belongs to the view's content."""
        return element in self.source and element not in self.exclude

    def resolve(self, element=_MISSING):
        """Resolve the composition without cursor feedback."""
        if element is not _MISSING and element not in self:
            return {"visible": False}
        return self._composition.resolve(element)

    def _visible(self):
        """Resolve visibility before requesting triangles."""
        visible = {}
        selected = selection()
        for element in self.source:
            if element in self.exclude:
                continue
            props = self.resolve(element)
            if not _is_visible(props):
                continue
            if element in selected:
                props.update(styles.selected.resolve(element))
                if not _is_visible(props):
                    continue
            visible[element] = props
        return visible

    def render(self, size=(800, 600)):
        """Return a fitted RGBA image as a NumPy array."""
        from ._viewport import render

        return render(self, size)

    def _dependencies(self):
        """Collect subscriptions when opening or replacing a layer."""
        dependencies = self._composition._collect_dependencies()
        dependencies.styles.add(styles.selected)
        return dependencies

    def _observe(self, dependencies):
        """Keep shared subscriptions and release obsolete ones."""
        previous = self._observed.styles
        current = dependencies.styles
        for style in previous - current:
            style._observers.discard(self)
        for style in current - previous:
            style._observers.add(self)
        self._observed = dependencies

    def _refresh(self, *, view_only=False):
        if self._viewport is not None:
            self._viewport.update(self, view_only=view_only)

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
            self._observe(_Dependencies(set(), set()))
            self._viewport = None
