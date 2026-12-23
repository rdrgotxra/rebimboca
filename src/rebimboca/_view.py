"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet, ref

from . import _runtime, _style, _validate, presets
from ._inventory import _live_views
from ._selection import _ElementSet, inputs
from ._selection import selection as default_selection
from ._store import GeometrySource


def _is_visible(props):
    return (
        props.get("visible", _style._FALLBACK_VISIBLE)
        and props.get("opacity") != 0
    )


class View:
    """Compose a working style and a temporary overlay.

    Both layers start at None. Assigning None or deleting a layer
    restores the contributions below it. Selection feedback applies
    last, only during presentation.
    """

    __slots__ = (
        "__weakref__",
        "_camera",
        "_dependencies",
        "_description",
        "_geometry",
        "_inherited",
        "_name",
        "_overlay",
        "_presentations",
        "_project_ref",
        "_selection",
        "_source",
        "_source_seen",
        "_style",
        "_subscriptions",
    )

    def __init__(
        self,
        *,
        project=None,
        name=None,
        description=None,
        selection=None,
        source=None,
        style=None,
        overlay=None,
        camera=None,
    ):
        if project is not None:
            from ._project import Project

            if not isinstance(project, Project):
                raise TypeError("Expected a Project")
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._camera = _validate.camera(camera)
        self._project_ref = ref(project) if project is not None else None
        if selection is None:
            selection = (
                project.selection if project is not None else default_selection
            )
        self._selection = _validate.selection(selection)
        self._presentations = WeakSet()
        self._inherited = project is not None and source is None
        if self._inherited:
            source = project._default_source()
        self._source = _ElementSet._bind(source)
        self._source_seen = self._source()
        self._rebind()
        if project is not None:
            project._validate_files(self)
        self._style = _validate.layer(style)
        self._overlay = _validate.layer(overlay)
        self._subscriptions = set()
        self._bind_layers()
        _live_views.add(self)
        if project is not None:
            project.views._add(self)

    def _set_layer(self, attribute, value):
        previous = getattr(self, attribute)
        current = _validate.layer(value)
        if previous is current:
            return
        setattr(self, attribute, current)
        self._layer_changed(previous, current)

    def _set_source(self, value):
        previous = self._source()
        project = self.project
        inherited = project is not None and value is None
        current = (
            project._default_source()
            if inherited
            else _ElementSet._bind(value)
        )
        if project is not None and not self._source_files(current) <= set(
            project.models
        ):
            raise ValueError("View source uses models outside the Project")
        self._source = current
        self._inherited = inherited
        self._source_changed(previous, current)

    @property
    def style(self):
        """The working representation, below the temporary overlay."""
        return self._style

    @style.setter
    def style(self, value):
        self._set_layer("_style", value)

    @style.deleter
    def style(self):
        self._set_layer("_style", None)

    @property
    def overlay(self):
        """The temporary intervention above the working style."""
        return self._overlay

    @overlay.setter
    def overlay(self, value):
        self._set_layer("_overlay", value)

    @overlay.deleter
    def overlay(self):
        self._set_layer("_overlay", None)

    @property
    def project(self):
        """The owning project, or None for a standalone view."""
        return None if self._project_ref is None else self._project_ref()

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
        self._set_source(value)

    @source.deleter
    def source(self):
        self._set_source(None)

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

    def _reset_framing(self):
        for port in tuple(self._presentations):
            port.reset_framing()

    def _named_layers(self):
        """Return labeled content layers, lowest priority first."""
        layers = (
            ("default", presets.default),
            ("style", self._style),
            ("overlay", self._overlay),
        )
        return tuple(pair for pair in layers if pair[1] is not None)

    def _layers(self):
        return tuple(layer for _, layer in self._named_layers())

    def _groups(self):
        """Return the element groups this view observes."""
        return (
            self._source,
            self.selection,
            *self._dependencies.selections,
        )

    def _source_files(self, source):
        snapshot = source()
        files = {model for group in inputs(source) for model in group._files}
        files.update(GeometrySource(snapshot).files)
        return files

    def _files(self):
        """Return every IFC file referenced by the source."""
        return set(self._geometry.files) | {
            model for group in inputs(self._source) for model in group._files
        }

    def _feedback(self, element, resolved, selected=None):
        """Return feedback layers that apply above content, in order."""
        if selected is None:
            selected = self.selection()
        if not _is_visible(resolved) or element not in selected:
            return ()
        return (("selection", presets.selected),)

    def _decision_layers(self, element):
        """Return base props and priority-ordered layer roots."""
        resolved = _style.resolve(self._layers(), element)
        feedback = self._feedback(element, resolved)
        return resolved, (*reversed(feedback), *reversed(self._named_layers()))

    def _layer_changed(self, previous, value):
        if previous is value:
            return
        self._bind_layers()
        layers = (previous, value)
        if any(not layer._is_empty() for layer in layers if layer is not None):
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
        if not self._presentations:
            return False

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
        return _style.resolve(self._layers(), element)

    def explain(self, element=None):
        """Trace applicable declarations, including cursor feedback."""
        from ._inspect import explain

        return explain(self, element)

    def _visible(self):
        """Resolve visibility before requesting triangles."""
        visible = {}
        layers = self._layers()
        snapshots = {}
        selected = self.selection()
        for element in self.source:
            props = _style.resolve(layers, element, snapshots=snapshots)
            if not _is_visible(props):
                continue
            for _, feedback in self._feedback(element, props, selected):
                props.update(
                    _style.resolve((feedback,), element, snapshots=snapshots)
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
        self._dependencies = _style.dependencies(self._layers())
        self._dependencies.styles.add(presets.selected)
        self._subscribe()

    def _subscribe(self):
        """Subscribe to direct inputs and the active cursor."""
        current = {
            *self._groups(),
            *self._dependencies.styles,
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
