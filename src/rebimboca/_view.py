"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet, ref

from . import _ifc, _runtime, _validate, presets
from ._behavior import Behavior
from ._camera import Camera
from ._definition import (
    Composition,
    _values,
    _walk,
    channels,
    dependencies,
    resolve,
)
from ._environment import Environment
from ._ifc import GeometrySource
from ._material import Material
from ._query import Evaluation, _Query
from ._selection import (
    Selection,
    _Expression,
    _Source,
    evaluating_queries,
    inputs,
)
from ._selection import selection as default_selection
from ._style import Style


def _is_visible(props):
    return (
        props.get("visible", Behavior.visible.default)
        and props.get("opacity") != 0
    )


def _highlightable(props):
    return props.get("highlightable", Behavior.highlightable.default)


def _surface_scopes(scopes):
    """Exclude conditions that can only match IFC products."""
    return {
        scope
        for scope, targets in scopes.items()
        if any(
            not _ifc.is_entity(t) or t.is_a("IfcSurfaceStyle") for t in targets
        )
    }


def _can_reveal(layers, matched, possible, evaluation, by_surface):
    """Keep hidden elements if a surface could still reveal them."""
    if not possible and not by_surface:
        return False
    if evaluation is not None:
        evaluation = Evaluation(
            evaluation.element, None, evaluation.cache, inspect=True
        )
    decided = set()
    candidates = _walk(
        layers, matched.__contains__, possible=possible, evaluation=evaluation
    )
    for node, _, _, conditional in candidates:
        for key in ("visible", "opacity"):
            if key in decided or key not in node._declared:
                continue
            # A possible positive value can beat an earlier veto.
            # Only a definite veto rules out every surface.
            if isinstance(node._declared[key], _Query) or node._declared[key]:
                decided.add(key)
            elif not conditional:
                return False
    return True


def _surface_matches(scopes):
    """Share surface matches across all element groups in a frame."""
    cache = {}

    def lookup(surface):
        if surface not in cache:
            name = _ifc.surface_name(surface)
            cache[surface] = frozenset(
                scope
                for scope, targets in scopes.items()
                if surface in targets or (name is not None and name in targets)
            )
        return cache[surface]

    return lookup


class _Group:
    """Share decisions for elements matching the same scopes."""

    def __init__(
        self,
        layers,
        matched,
        surfaces,
        selected,
        rule,
        evaluation=None,
        by_surface=False,
    ):
        self.layers = layers
        self.matched = matched
        self.surfaces = surfaces
        self.selected = selected
        self.rule = rule
        self.evaluation = evaluation
        self.by_surface = by_surface
        self.base = self._present(matched)
        self.cache = {}

    def _present(self, matched, surface=None):
        evaluation = self.evaluation
        if surface is not None and evaluation is not None:
            evaluation = Evaluation(
                evaluation.element, surface, evaluation.cache
            )
        protected = set()
        props = _values(
            self.layers,
            matched.__contains__,
            evaluation=evaluation,
            feedback=(self.rule.selection, protected)
            if self.selected
            else None,
        )
        if not _is_visible(props):
            return props, None
        if not self.selected or not _highlightable(props):
            return props, props
        overlay = _values(
            (self.rule,),
            (matched | {self.rule.selection}).__contains__,
            evaluation=evaluation,
        )
        presented = props | {
            k: v for k, v in overlay.items() if k not in protected
        }
        return props, presented if _is_visible(presented) else None

    def for_surface(self, surface=None):
        """Keep selection feedback separate from the shadow caster."""
        if surface is None:
            return self.base
        scopes = self.surfaces(surface) if self.surfaces else frozenset()
        if not scopes and not self.by_surface:
            return self.base
        key = surface if self.by_surface else scopes
        if key not in self.cache:
            self.cache[key] = self._present(self.matched | scopes, surface)
        return self.cache[key]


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
        rule = presets.default.composition[-1]
        self._selection_rule = (
            rule if selection is default_selection else rule.source @ selection
        )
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
        _runtime._update(self)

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
        return self.style + self.material + self.behavior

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
        if scope_changed is None and self._dependencies.domains():
            return True
        if not models.isdisjoint(self._geometry.files):
            if self._geometry.all_included_in(models):
                self._reset_framing()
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
            shapes = self._geometry.shapes(visible.keys())
            self._frame = visible, shapes
        return self._frame

    def _visible(self):
        """Discard only elements known to be hidden before meshing."""
        visible = {}
        layers = self._layers()
        snapshots = {}
        selected = self.selection()
        scopes = {}
        strings = set()
        members = []
        for scope in self._dependencies.scopes:
            targets = scope._snapshot(snapshots)
            if targets:
                scopes[scope] = targets
                names = targets._strings()
                strings.update(names)
                if names or not self._content.isdisjoint(targets):
                    members.append((scope, targets))
        surfaces = _surface_matches(scopes) if scopes else None
        domains = self._dependencies.domains()
        by_surface = "surface" in domains
        cache = {}
        groups = {}
        possible = None
        matched = ()
        for element in self._content:
            if members:
                aliases = _ifc.aliases(element, strings)
                matched = tuple(
                    s
                    for s, targets in members
                    if element in targets
                    or (aliases and not targets.isdisjoint(aliases))
                )
            target = element if "element" in domains else None
            key = matched, element in selected, target
            if key not in groups:
                group = _Group(
                    layers,
                    frozenset(matched),
                    surfaces,
                    key[1],
                    self._selection_rule,
                    Evaluation(target, None, cache) if domains else None,
                    by_surface,
                )
                if group.base[1] is None:
                    if possible is None:
                        possible = _surface_scopes(scopes)
                    if not _can_reveal(
                        layers,
                        group.matched,
                        possible,
                        group.evaluation,
                        by_surface,
                    ):
                        group = None
                groups[key] = group
            if groups[key] is not None:
                visible[element] = groups[key]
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
