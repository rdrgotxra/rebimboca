"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet, ref

from . import _runtime, _style, _validate, presets
from ._camera import Camera
from ._definition import as_tuple, dependencies, resolve_style
from ._ifc import GeometrySource
from ._selection import Selection, _Source, evaluating_queries, inputs
from ._selection import selection as default_selection


def _is_visible(props):
    return (
        props.get("visible", _style._FALLBACK_VISIBLE)
        and props.get("opacity") != 0
    )


def _validate_camera(value):
    if value is not None and not isinstance(value, Camera):
        raise TypeError("Expected a Camera")
    return value


class _ViewSource(_Source):
    """A source that reuses its view's confirmed content."""

    def __init__(self, view, value):
        super().__init__(value)
        self._owner = ref(view)

    def __call__(self):
        view = self._owner()
        if view is None or view.source is not self or evaluating_queries():
            return super().__call__()
        return view._content

    def __contains__(self, element):
        return element in self()


class View:
    """Compose styles and materials in order over the shared default.

    The style starts at None. Assigning None or deleting it restores
    the contributions below it. Selection feedback applies last,
    only during presentation.
    """

    __slots__ = (
        "__weakref__",
        "_camera",
        "_content",
        "_dependencies",
        "_description",
        "_frame",
        "_geometry",
        "_name",
        "_presentations",
        "_selection",
        "_source",
        "_source_inputs",
        "_style",
        "_style_inputs",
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
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._camera = _validate_camera(camera)
        if selection is None:
            selection = default_selection
        if not isinstance(selection, Selection):
            raise TypeError("Expected a Selection")
        self._selection = selection
        self._presentations = WeakSet()
        self._source = _ViewSource(self, source)
        self._source_inputs = inputs((self._source,))
        self._content = self._source._snapshot()
        self._geometry = GeometrySource(self._content)
        self._style = _style.validate_style(style)
        self._bind_layers()
        _runtime._live_views.add(self)

    @property
    def style(self):
        """A style, material, restriction, flat tuple, or None."""
        return self._style

    @style.setter
    def style(self, value):
        previous = self._style
        current = _style.validate_style(value)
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
        value = _validate_camera(value)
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
        """The live source. Call it for a frozen snapshot."""
        return self._source

    @source.setter
    def source(self, value):
        if value is self._source:
            return
        source = _ViewSource(self, value)
        current = source._snapshot()
        self._source = source
        self._source_inputs = inputs((source,))
        if self._rebind(current):
            _runtime.refresh((self,))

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

    def _layers(self):
        return (presets.default, *as_tuple(self._style))

    def _groups(self):
        """Return the element groups this view observes."""
        return (
            *self._source_inputs,
            self.selection,
            *self._style_inputs,
        )

    def _feedback(self, element, resolved, selected=None):
        """Return feedback layers that apply above content, in order."""
        if selected is None:
            selected = self.selection()
        if not _is_visible(resolved) or element not in selected:
            return ()
        return (("selection", presets.selected),)

    def _style_changed(self, previous, value):
        self._bind_layers()
        layers = (*as_tuple(previous), *as_tuple(value))
        if any(not layer._is_empty() for layer in layers):
            _runtime.refresh((self,))

    def _rebind(self, current, *, external=False):
        """Commit source membership and geometry as a pair."""
        previous = self._content
        self._content = current
        if current == previous:
            return False
        self._geometry = GeometrySource(current)
        if (external or self._geometry.files) and current.isdisjoint(previous):
            self._reset_framing()
        return True

    def _apply_update(self, models, changed, delta, scope_changed):
        """Decide whether to redraw and whether to reset framing."""
        if not models.isdisjoint(self._geometry.files):
            if self._geometry.all_included_in(models):
                self._reset_framing()
            return True

        # Appearance and incremental changes preserve the camera.
        if self.selection in changed and not delta.isdisjoint(self._content):
            return True
        if changed.isdisjoint(self._style_inputs):
            return False
        if self._frame is None and not self._presentations:
            return False
        if scope_changed is None:
            return True
        return any(scope_changed(scope) for scope in self._dependencies.scopes)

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
        return resolve_style(
            self._layers(), element, view_only=element is None
        ).settings

    def explain(self, element=None, *, surface=None):
        """Trace applicable declarations, including cursor feedback."""
        from ._inspect import explain

        return explain(self, element, surface)

    def _detach(self, presentation):
        self._presentations.discard(presentation)
        if not self._presentations:
            self._invalidate()

    def _invalidate(self, view_only=False):
        if not view_only:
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
        # Elements matching the same style scopes share a result.
        # The palette still tests material scopes for each target.
        scopes = [
            scope._snapshot(snapshots)
            for scope in self._dependencies.style_scopes
        ]
        base = {}
        highlighted = {}
        key = ()
        for element in self._content:
            if scopes:
                key = tuple(
                    i for i, group in enumerate(scopes) if element in group
                )
            if key not in base:
                base[key] = resolve_style(layers, element, snapshots=snapshots)
            props = base[key]
            if not _is_visible(props.settings):
                continue
            for _, feedback in self._feedback(
                element, props.settings, selected
            ):
                if key not in highlighted:
                    highlighted[key] = resolve_style(
                        (*layers, feedback), element, snapshots=snapshots
                    )
                props = highlighted[key]
            if _is_visible(props.settings):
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
        self._dependencies = dependencies(roots)
        self._style_inputs = inputs(self._dependencies.scopes)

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
