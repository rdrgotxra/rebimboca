"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet, ref

from . import _runtime, _validate, presets
from ._behavior import Behavior
from ._camera import Camera
from ._definition import Composition, channels, dependencies, resolve
from ._environment import Environment
from ._ifc import GeometrySource
from ._material import Material
from ._representation import visible_groups
from ._selection import (
    Selection,
    _Expression,
    _Source,
    evaluating_queries,
    inputs,
)
from ._selection import selection as default_selection
from ._style import Style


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
    """Link content to a style, environment, camera and cursor."""

    _content_channels = ("style", "material", "behavior")

    __slots__ = (
        "__weakref__",
        "_camera_inputs",
        "_channels",
        "_content",
        "_dependencies",
        "_description",
        "_frame",
        "_geometry",
        "_name",
        "_presentations",
        "_selection",
        "_selection_rule",
        "_source",
        "_source_inputs",
        "_style_inputs",
    )

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        selection=None,
        source=None,
        style=None,
        material=None,
        behavior=None,
        environment=None,
        camera=None,
    ):
        if sources:
            if source is not None:
                raise TypeError("Pass positional sources or source=, not both")
            source = sources
        self._frame = None
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._channels = channels(
            type(self),
            style=style,
            material=material,
            behavior=behavior,
            environment=environment,
            camera=camera,
        )
        if selection is None:
            selection = default_selection
        if not isinstance(selection, Selection):
            raise TypeError("Expected a Selection")
        self._selection = selection
        self._selection_rule = presets._selection_rule(selection)
        self._presentations = WeakSet()
        self._source = _ViewSource(self, source)
        self._source_inputs = inputs((self._source,))
        self._content = self._source._snapshot()
        self._geometry = GeometrySource(self._content)
        self._bind_layers()
        _runtime._live_views.add(self)

    style = Composition(Style, restrictions=True, replaceable=True)
    material = Composition(Material, restrictions=True, replaceable=True)
    behavior = Composition(Behavior, restrictions=True, replaceable=True)
    environment = Composition(Environment, replaceable=True)
    camera = Composition(Camera, replaceable=True)

    def _composition_changed(self, channel, previous, items):
        self._bind_layers()
        if channel.family in (Environment, Camera):
            _runtime.refresh((self,), view_only=True)
        elif any(not item._is_empty() for item in previous + items):
            _runtime.refresh((self,))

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

    @name.setter
    def name(self, value):
        self._name = _validate.name(value)
        for port in tuple(self._presentations):
            if hasattr(port, "_rename"):
                port._rename(value)

    def update(self):
        """Refresh this view and consumers of its shared inputs."""
        _runtime.update_view(self)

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
        return tuple(
            item
            for key in self._content_channels
            for item in getattr(self, key)
        )

    def _environments(self):
        return (presets.default, *self.style, *self.environment)

    def _camera_settings(self):
        return resolve(self.style + self.camera, domain="camera")

    def _bind_target(self):
        target = self._camera_settings().get("target")
        self._camera_inputs = (
            inputs((target,)) if isinstance(target, _Expression) else set()
        )

    def _groups(self):
        """Return the element groups this view observes."""
        return (
            *self._source_inputs,
            self.selection,
            *self._style_inputs,
            *self._camera_inputs,
        )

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
        if scope_changed is None and (
            self._dependencies.predicates or self._dependencies.value_domains()
        ):
            return True

        # Appearance and incremental changes preserve the camera.
        if self.selection in changed and not delta.isdisjoint(self._content):
            return True
        if not changed.isdisjoint(self._camera_inputs):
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

    def resolve(self, element=None, *, surface=None):
        """Resolve view or content settings without cursor feedback."""
        if element is None and surface is None:
            return resolve(self._environments(), domain="scene")
        if element is not None and element not in self:
            return {"visible": False}
        return resolve(self._layers(), element, surface)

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
            shapes = self._geometry.shapes(
                visible.keys(), progress=_runtime.progress_callback()
            )
            self._frame = visible, shapes
        return self._frame

    def _visible(self):
        return visible_groups(self)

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
        roots = [
            *self._layers(),
            self._selection_rule.source,
            *presets.default.environment,
            *self.environment,
            *self.camera,
        ]
        self._dependencies = dependencies(roots)
        self._bind_target()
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
