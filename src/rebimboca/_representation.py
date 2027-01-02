"""Group visible elements and resolve their surface appearances."""

from functools import cached_property

from . import _ifc, style
from ._definition import _Restriction, _values
from ._query import Evaluation
from ._style import Style


def _group_predicate(layers, predicates, values):
    """Group by a single condition guaranteed to run for every item."""
    if values or len(predicates) != 1:
        return None
    predicate = predicates[0]
    if predicate.domain != "element":
        return None
    pending = list(layers)
    seen = set()
    while pending:
        layer = pending.pop()
        if isinstance(layer, _Restriction):
            if layer.selections[0] is predicate and layer.source._has_content:
                return predicate
        elif layer not in seen:
            seen.add(layer)
            pending.extend(layer.composition)
    return None


def _is_visible(props):
    return (
        props.get("visible", Style.visible.default)
        and props.get("opacity") != 0
    )


def selection_feedback(props, protected):
    """Keep explicit cursor declarations ahead of automatic feedback."""
    if not _is_visible(props) or not props.get(
        "highlightable", Style.highlightable.default
    ):
        return {}
    return {
        k: v for k, v in style.selected._declared.items() if k not in protected
    }


class _Scopes:
    """Share selection snapshots and surface matches within a frame."""

    def __init__(self, scopes, content):
        snapshots = {}
        self.scopes = {}
        self.strings = set()
        self.members = []
        self.cache = {}
        for scope in scopes:
            targets = scope._snapshot(snapshots)
            if targets:
                self.scopes[scope] = targets
                names = targets._strings()
                self.strings.update(names)
                if names or not content.isdisjoint(targets):
                    self.members.append((scope, targets))

    def for_element(self, element):
        if not self.members:
            return ()
        aliases = _ifc.aliases(element, self.strings) if self.strings else ()
        return tuple(
            scope
            for scope, targets in self.members
            if element in targets
            or (aliases and not targets.isdisjoint(aliases))
        )

    @cached_property
    def possible(self):
        """Conditions that a surface could satisfy before meshing."""
        return {
            scope
            for scope, targets in self.scopes.items()
            if any(
                not _ifc.is_entity(t) or t.is_a("IfcSurfaceStyle")
                for t in targets
            )
        }

    def for_surface(self, surface):
        if surface not in self.cache:
            name = _ifc.surface_name(surface)
            self.cache[surface] = frozenset(
                scope
                for scope, targets in self.scopes.items()
                if surface in targets or (name is not None and name in targets)
            )
        return self.cache[surface]


class _ResolutionGroup:
    """Share decisions for elements matching the same scopes."""

    def __init__(
        self,
        layers,
        matched,
        scopes,
        cursor,
        evaluation=None,
        by_surface=False,
    ):
        self.layers = layers
        self.matched = matched
        self.scopes = scopes
        self.cursor = cursor
        self.unselected = None
        self.evaluation = evaluation
        self.by_surface = by_surface
        self.cache = {}

    @cached_property
    def base(self):
        """The appearance of parts without surface overrides."""
        return self._present(self.matched)

    def may_be_visible(self):
        """Defer fallbacks until the actual surface is known."""
        if self.evaluation is None and self.base[1] is not None:
            return True
        possible = self.scopes.possible if self.scopes else ()
        if not possible and not self.by_surface:
            return self.base[1] is not None
        evaluation = self.evaluation
        if evaluation is not None:
            evaluation = Evaluation(
                evaluation.element, None, evaluation.cache, inspect=True
            )
        return _is_visible(
            _values(
                self.layers,
                self.matched.__contains__,
                evaluation=evaluation,
                possible=possible,
            )
        )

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
            feedback=(self.cursor, protected)
            if self.cursor is not None
            else None,
        )
        if not _is_visible(props):
            return props, None
        if self.cursor is None:
            return props, props
        return props, props | selection_feedback(props, protected)

    def for_surface(self, surface=None):
        """Keep selection feedback separate from the shadow caster."""
        if surface is None:
            return self.base
        scopes = (
            self.scopes.for_surface(surface) if self.scopes else frozenset()
        )
        if not scopes and not self.by_surface:
            return self.base
        key = surface if self.by_surface else scopes
        if key not in self.cache:
            self.cache[key] = self._present(self.matched | scopes, surface)
        return self.cache[key]


def reselect(visible, cursor, delta):
    """Replace only groups whose automatic feedback changed."""
    selected = cursor()
    groups = {}
    result = visible.copy()
    for element in delta:
        group = visible.get(element)
        if group is None:
            continue
        if group.unselected is not None:
            result[element] = group.unselected
            continue
        active = cursor if element in selected else None
        key = group.matched, active
        if key not in groups:
            groups[key] = _ResolutionGroup(
                group.layers, group.matched, group.scopes, active
            )
            if active is not None:
                groups[key].unselected = group
        result[element] = groups[key]
    return result


def visible_groups(view):
    """Discard only elements known to be hidden before meshing."""
    visible = {}
    layers = view.style
    selected = view.selection()
    dependencies = view._dependencies
    scopes = (
        _Scopes(dependencies.scopes, view._content)
        if dependencies.scopes
        else None
    )
    predicates = dependencies.predicates
    values = dependencies.value_domains()
    domains = values | {p.domain for p in predicates}
    predicate = _group_predicate(layers, predicates, values)
    by_surface = "surface" in domains
    cache = {}
    groups = {}
    for element in view._content:
        matched = scopes.for_element(element) if scopes else ()
        is_selected = element in selected
        outcome = None
        evaluation = None
        if "element" in domains:
            evaluation = Evaluation(element, None, cache)
            outcome = (
                element if predicate is None else evaluation.read(predicate)
            )
        key = matched, is_selected, outcome
        if key not in groups:
            if by_surface and evaluation is None:
                evaluation = Evaluation(None, None, cache)
            group = _ResolutionGroup(
                layers,
                frozenset(matched),
                scopes,
                view.selection if is_selected else None,
                evaluation,
                by_surface,
            )
            groups[key] = group if group.may_be_visible() else None
        if groups[key] is not None:
            visible[element] = groups[key]
    return visible
