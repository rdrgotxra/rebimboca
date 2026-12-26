"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet

from . import _runtime, _style, _validate, presets
from ._definition import as_tuple, resolve
from ._selection import _ElementSet
from ._selection import selection as default_selection
from ._store import GeometrySource


def _is_visible(props):
    return (
        props.get("visible", _style._FALLBACK_VISIBLE)
        and props.get("opacity") != 0
    )


def _validate_style(value):
    for item in as_tuple(value):
        _validate.contribution(item)
    return value


class View:
    """Compose styles in order over the shared default.

    The style starts at None. Assigning None or deleting it restores
    the contributions below it. Selection feedback applies last,
    only during presentation.
    """

    __slots__ = (
        "__weakref__",
        "_camera",
        "_dependencies",
        "_description",
        "_frame",
        "_geometry",
        "_name",
        "_presentations",
        "_selection",
        "_source",
        "_source_seen",
        "_state",
        "_style",
        "_subscriptions",
    )

    def __init__(
        self,
        *,
        name=None,
        description=None,
        selection=None,
        source=None,
        style=None,
        camera=None,
    ):
        self._frame = None
        self._state = {}
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._camera = _validate.camera(camera)
        if selection is None:
            selection = default_selection
        self._selection = _validate.selection(selection)
        self._presentations = WeakSet()
        self._source = _ElementSet._bind(source)
        self._source_seen = self._source()
        self._rebind()
        self._style = _validate_style(style)
        self._subscriptions = set()
        self._bind_layers()
        _runtime._live_views.add(self)

    @property
    def style(self):
        """A style, restriction, tuple of contributions, or None."""
        return self._style

    @style.setter
    def style(self, value):
        previous = self._style
        current = _validate_style(value)
        if previous is current:
            return
        self._style = current
        self._style_changed(previous, current)

    @style.deleter
    def style(self):
        self.style = None

    @property
    def camera(self):
        """The explicit world camera, or None for each free camera."""
        return self._camera

    @camera.setter
    def camera(self, value):
        value = _validate.camera(value)
        if value is self._camera:
            return
        self._camera = value
        if self._presentations:
            _runtime.refresh((self,))

    @camera.deleter
    def camera(self):
        self.camera = None

    @property
    def source(self):
        """The current source snapshot; assignment binds a new set."""
        return self._source()

    @source.setter
    def source(self, value):
        previous = self.source
        self._source = _ElementSet._bind(value)
        self._source_changed(previous, self._source)

    @source.deleter
    def source(self):
        self.source = None

    @property
    def name(self):
        """The optional view label, also used for desktop windows."""
        return self._name

    @property
    def description(self):
        """The optional free-form description of this definition."""
        return self._description

    @description.setter
    def description(self, value):
        self._description = _validate.description(value)

    @property
    def selection(self):
        """The cursor shared by all presentations of this view."""
        return self._selection

    @selection.setter
    def selection(self, value):
        if value is not self._selection:
            raise AttributeError(
                "selection is a shared cursor and cannot be replaced"
            )

    def _reset_framing(self):
        for port in tuple(self._presentations):
            port.reset_framing()

    def _named_layers(self):
        """Return labeled content layers, lowest priority first."""
        return (("default", presets.default),) + tuple(
            ("style", item) for item in as_tuple(self._style)
        )

    def _layers(self):
        return (presets.default, *as_tuple(self._style))

    def _groups(self):
        """Return the element groups this view observes."""
        return (
            self._source,
            self.selection,
            *self._dependencies.selections,
        )

    def _feedback(self, element, resolved, selected=None):
        """Return feedback layers that apply above content, in order."""
        if selected is None:
            selected = self.selection()
        if not _is_visible(resolved) or element not in selected:
            return ()
        return (("selection", presets.selected),)

    def _decision_layers(self, element):
        """Return base props and priority-ordered layer roots."""
        resolved = self.resolve(element)
        feedback = self._feedback(element, resolved)
        return resolved, (*reversed(feedback), *reversed(self._named_layers()))

    def _style_changed(self, previous, value):
        self._bind_layers()
        layers = (*as_tuple(previous), *as_tuple(value))
        if any(not layer._is_empty() for layer in layers):
            self._refresh()

    def _source_changed(self, previous, source):
        self._subscribe()
        current = source()
        if current == previous:
            return
        self._source_seen = current
        self._rebind()
        if (
            self._presentations
            and self._geometry.files
            and current.isdisjoint(previous)
        ):
            self._reset_framing()
        self._refresh()

    def _rebind(self):
        """Bind the current source to stores without triangulating."""
        self._geometry = GeometrySource(self.source)

    def _apply_update(self, models, changed, delta=frozenset()):
        """Decide whether to redraw and whether to reset framing."""
        if self._source in changed:
            current = self._source()
            if current.isdisjoint(self._source_seen):
                self._reset_framing()
            self._source_seen = current
            return True

        if not models.isdisjoint(self._geometry.files):
            if self._geometry.all_included_in(models):
                self._reset_framing()
            return True

        # Appearance and incremental changes preserve the camera.
        return not changed.isdisjoint(self._dependencies.selections) or (
            self.selection in changed and not delta.isdisjoint(self.source)
        )

    def __repr__(self):
        from ._inspect import describe_view

        return describe_view(self)

    def __contains__(self, element):
        """Return whether the element belongs to the view's content."""
        return element in self.source

    def resolve(self, element=None):
        """Resolve the composition without cursor feedback."""
        if element is not None and element not in self:
            return {"visible": False}
        return self._resolved(element).copy()

    def _resolved(self, element, snapshots=None):
        """Share resolved declarations internally."""
        if element not in self._state:
            self._state[element] = resolve(
                self._layers(),
                element,
                snapshots=snapshots,
                view_only=element is None,
            )
        return self._state[element]

    def explain(self, element=None, *, surface=None):
        """Trace applicable declarations, including cursor feedback."""
        from ._inspect import explain

        return explain(self, element, surface)

    def _detach(self, presentation):
        self._presentations.discard(presentation)
        if not self._presentations:
            self._invalidate()

    def _invalidate(self, view_only=False):
        if view_only:
            self._state.pop(None, None)
        else:
            self._state.clear()
            self._frame = None

    def _representation(self):
        """Prepare visible content once for all canvases."""
        if self._frame is None:
            visible = self._visible()
            shapes = self._geometry.shapes(visible.keys())
            self._frame = visible, shapes
        return self._frame

    def _visible(self):
        """Resolve visibility before requesting triangles."""
        visible = {}
        layers = self._layers()
        snapshots = {}
        selected = self.selection()
        for element in self.source:
            props = self._resolved(element, snapshots)
            if not _is_visible(props):
                continue
            for _, feedback in self._feedback(element, props, selected):
                props = resolve(
                    (*layers, feedback), element, snapshots=snapshots
                )
            if _is_visible(props):
                visible[element] = props
        return visible

    def render(self, size=(800, 600)):
        """Return a fitted RGBA image as a NumPy array."""
        from ._presentation import render

        return render(self, size)

    def save(self, path, *, size=(800, 600)):
        """Render the view and write an RGBA PNG file."""
        from ._presentation import save

        save(self, path, size)

    def _bind_layers(self):
        """Collect composition dependencies, even when closed."""
        roots = [*self._layers(), presets.selected]
        for panel in self._presentations:
            roots.extend(getattr(panel, "_interpreted", ()))
        self._dependencies = _style.dependencies(roots)
        self._subscribe()

    def _subscribe(self):
        """Subscribe to direct inputs and the active cursor."""
        current = {
            *self._groups(),
            *self._dependencies.definitions,
        }
        for item in self._subscriptions - current:
            item._users.discard(self)
        for item in current - self._subscriptions:
            if item._users is None:
                item._users = WeakSet()
            item._users.add(self)
        self._subscriptions = current

    def _refresh(self):
        _runtime.refresh((self,))

    def show(self, *, size=(720, 540)):
        """Show a widget in Marimo or open a desktop window."""
        from ._viewport import show

        return show(self, size)

    def present(self, canvas):
        """Attach an independent presentation to a supplied canvas."""
        from ._presentation import Presentation

        return Presentation(self, canvas=canvas)

    def close(self):
        """Close every presentation and retain this definition."""
        for port in tuple(self._presentations):
            port.close()
