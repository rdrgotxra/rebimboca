"""Compose live declarations and test their applicability."""

from dataclasses import dataclass
from typing import NamedTuple

from . import _validate
from ._selection import _ElementSet


class _Dependencies(NamedTuple):
    """Live objects referenced by a composition, regardless of scope."""

    styles: set
    selections: set[_ElementSet]

    @property
    def definitions(self):
        """The same definitions under a domain-neutral name."""
        return self.styles


_MISSING = object()


def _same_value(left, right):
    """Compare safely, treating ambiguous equality as different."""
    if left is right:
        return True
    try:
        result = left == right
        if result is NotImplemented:
            return False
        return bool(result)
    except Exception:  # noqa: BLE001
        # Equality may be undefined or ambiguous for array-like values.
        return False


class Setting:
    """Describe one typed declaration with an element or view scope.

    ``rule`` is a type checked with isinstance, or a validator returning
    the accepted value. Stored callables are data: resolution returns
    them without invoking them. ``default`` and ``doc`` are optional
    read-only metadata for consumers; an absent declaration is never
    filled with ``default`` by resolve(). Set ``volatile`` when
    reassigning the same value must invalidate external readers.
    """

    def __init__(
        self,
        rule,
        scope,
        *,
        default=_MISSING,
        doc=None,
        volatile=False,
    ):
        if scope not in ("element", "view"):
            raise ValueError(f"Expected 'element' or 'view', got {scope!r}")
        if not isinstance(rule, type) and not callable(rule):
            raise TypeError("Setting rule must be a type or callable")
        if rule is callable:
            raise TypeError(
                "Use collections.abc.Callable or object to store callable data"
            )
        if isinstance(rule, type):
            try:
                isinstance(None, rule)
            except TypeError as error:
                raise TypeError(
                    "Setting type rule must support isinstance"
                ) from error
        if doc is not None and not isinstance(doc, str):
            raise TypeError("Expected a string doc")
        if (
            default is not _MISSING
            and default is not None
            and isinstance(rule, type)
            and not isinstance(default, rule)
        ):
            raise TypeError(
                f"default expects {rule.__name__} for this Setting"
            )
        self.rule = rule
        self.scope = scope
        self._default = default
        self._doc = doc
        self.volatile = bool(volatile)
        self.storage = f"_{scope}"

    @property
    def default(self):
        """The optional read-only default metadata, or None."""
        return None if self._default is _MISSING else self._default

    @property
    def has_default(self):
        """Whether a default was supplied, including explicit None."""
        return self._default is not _MISSING

    @property
    def doc(self):
        """The optional read-only documentation string."""
        return self._doc

    def __set_name__(self, owner, name):
        if name.startswith("_"):
            raise TypeError(f"Setting name cannot be private: {name!r}")
        for base in owner.__mro__:
            if name not in vars(base):
                continue
            existing = vars(base)[name]
            if existing is self or isinstance(existing, Setting):
                continue
            raise TypeError(
                f"Setting {name!r} conflicts with {base.__name__}.{name}"
            )
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return getattr(instance, self.storage).get(self.name)

    def __set__(self, instance, value):
        if value is None:
            self.__delete__(instance)
            return
        if isinstance(self.rule, type):
            if not isinstance(value, self.rule):
                raise TypeError(f"{self.name} expects {self.rule.__name__}")
        else:
            value = self.rule(value)
        values = getattr(instance, self.storage)
        had_value = self.name in values
        previous = values.get(self.name)
        values[self.name] = value
        # A volatile interpreter may read edited external state.
        changed = not had_value or not _same_value(previous, value)
        if changed or self.volatile:
            instance._notify(self)

    def __delete__(self, instance):
        values = getattr(instance, self.storage)
        if self.name in values:
            del values[self.name]
            instance._notify(self)


def _class_setting(cls, name):
    """Return the Setting visible on cls, honoring shadowing."""
    for base in cls.__mro__:
        if name in vars(base):
            value = vars(base)[name]
            return value if isinstance(value, Setting) else None
    return None


def _declares_setting(cls, name):
    """Return whether any base declares name as a Setting."""
    return any(
        isinstance(vars(base).get(name), Setting) for base in cls.__mro__
    )


@dataclass(frozen=True, slots=True)
class _Context:
    """The element and surface a declaration is being resolved for."""

    element: object = None
    surface: object = None


class _Definition:
    """Compose ordered declaration sources and keep them reactive."""

    __slots__ = (
        "__weakref__",
        "_description",
        "_element",
        "_name",
        "_sources",
        "_users",
        "_view",
    )

    _source_type = None
    _layer_name = "definition"

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        **settings,
    ):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._sources = tuple(
            self._validate_source(source) for source in sources
        )
        self._users = None
        self._element = {}
        self._view = {}
        for key, value in settings.items():
            if _class_setting(type(self), key) is None:
                if value is None and _declares_setting(type(self), key):
                    continue
                raise TypeError(
                    f"{type(self).__name__}() got an unexpected keyword "
                    f"argument {key!r}"
                )
            if value is not None:
                setattr(self, key, value)

    @classmethod
    def _validate_source(cls, source):
        domain = cls._source_type
        if isinstance(source, domain):
            return source
        if isinstance(source, Restriction) and isinstance(
            source.source, domain
        ):
            return source
        raise TypeError(f"Expected a {domain.__name__} or restriction")

    @property
    def name(self):
        """The optional label of this definition."""
        return self._name

    @property
    def description(self):
        """The optional free-form description of this definition."""
        return self._description

    @description.setter
    def description(self, value):
        self._description = _validate.description(value)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)

    @property
    def declared(self):
        """A copy of the local declarations on this definition."""
        return self._element | self._view

    @property
    def sources(self):
        """Live contributions in application order."""
        return self._sources

    def __matmul__(self, target):
        """Bind this definition to a selection without copying it."""
        return Restriction(self, _ElementSet._bind(target))

    def _is_empty(self):
        return not self._sources and not self._element and not self._view

    def _notify(self, setting):
        if self._users:
            from ._runtime import refresh

            refresh(self._users, view_only=setting.scope == "view")

    def _declarations(self, context):
        """Local declarations at this resolution level."""
        if context is None:
            return self._view
        return self._element

    def _matches_constraint(self, selection, element, surface):
        """Check whether a restriction scope matches this domain."""
        return element is not None and element in selection

    def _context_for(self, element=None, surface=None):
        return (
            None
            if element is None and surface is None
            else _Context(element, surface)
        )

    def _resolve_from(self, sources, context, *, snapshots=None):
        result = {}
        for definition, _ in _applicable(
            sources, context, snapshots=snapshots
        ):
            for name, value in definition._declarations(context).items():
                result.setdefault(name, value)
        return result

    def resolve(self, element=None, *, surface=None):
        """Resolve effective declarations for an element or surface."""
        return self._resolve_from((self,), self._context_for(element, surface))

    def _explain_from(self, sources, context):
        resolved = self._resolve_from(sources, context)
        decisions = {}
        for definition, path in _applicable(sources, context, paths=True):
            for name, value in definition._declarations(context).items():
                decisions.setdefault(name, []).append(
                    {
                        "layer": definition._layer_name,
                        "style": definition,
                        "definition": definition,
                        "path": path,
                        "value": value,
                    }
                )
        return {
            "resolved": resolved,
            "presented": resolved,
            "decisions": decisions,
        }

    def explain(self, element=None, *, surface=None):
        """Trace declarations without interpreting them."""
        return self._explain_from((self,), self._context_for(element, surface))


@dataclass(frozen=True, slots=True, eq=False)
class Restriction:
    """Bind a live definition to selection constraints."""

    source: _Definition
    selection: _ElementSet
    _constraints: tuple[_ElementSet, ...] = ()

    def _constraints_all(self):
        return self._constraints or (self.selection,)

    @property
    def style(self):
        """Compatibility alias for the restricted definition."""
        return self.source

    def _is_empty(self):
        # A currently empty selection may gain members on update.
        return False

    def __matmul__(self, target):
        """Narrow applicability while keeping all constraints live."""
        bound = _ElementSet._bind(target)
        return Restriction(
            self.source,
            self.selection._intersect(bound),
            (*self._constraints_all(), bound),
        )

    def _matches(self, context, snapshots):
        if context is None:
            return False
        element = getattr(context, "element", None)
        surface = getattr(context, "surface", None)
        if element is None and surface is None:
            return False
        for selection in self._constraints_all():
            snapshot = _selection_snapshot(selection, snapshots)
            if self.source._matches_constraint(snapshot, element, surface):
                continue
            return False
        return True

    def resolve(self, element=None, *, surface=None):
        """Resolve the restricted definition for a target."""
        context = self.source._context_for(element, surface)
        return self.source._resolve_from((self,), context)

    def explain(self, element=None, *, surface=None):
        """Trace declarations of the restricted definition."""
        context = self.source._context_for(element, surface)
        return self.source._explain_from((self,), context)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)


def _selection_snapshot(selection, snapshots):
    if snapshots is None:
        return selection()
    try:
        return snapshots[selection]
    except KeyError:
        selected = snapshots[selection] = selection()
        return selected


def _values(value):
    """Yield definitions and restrictions inside a setting value."""
    if isinstance(value, (Restriction, _Definition)):
        yield value
    elif isinstance(value, tuple):
        for item in value:
            yield from _values(item)


def contributions(sources):
    """Walk all bindings, expanding each shared definition once."""
    seen = set()
    pending = list(sources)
    while pending:
        item = pending.pop()
        if isinstance(item, Restriction):
            yield item
            item = item.source
        if item in seen:
            continue
        seen.add(item)
        yield item
        pending.extend(item._sources)


def dependencies(sources):
    """Collect every live definition and selection once."""
    definitions = set()
    selections = set()
    pending = list(sources)
    seen = set()
    while pending:
        item = pending.pop()
        if isinstance(item, Restriction):
            for selection in item._constraints_all():
                selections.add(selection)
            selections.add(item.selection)
            pending.append(item.source)
        elif isinstance(item, _Definition):
            if item in seen:
                continue
            seen.add(item)
            definitions.add(item)
            pending.extend(item._sources)
            for value in item.declared.values():
                pending.extend(_values(value))
        elif isinstance(item, tuple):
            pending.extend(item)
    return _Dependencies(definitions, selections)


def _applicable(sources, context=None, *, paths=False, snapshots=None):
    """Yield declared definitions highest priority first."""
    if paths:
        pending = [(source, ()) for source in sources]
    else:
        pending = list(sources)
    visited = set()
    while pending:
        if paths:
            item, parent = pending.pop()
            path = parent + (item,)
        else:
            item = pending.pop()
            path = None
        if isinstance(item, Restriction):
            if not item._matches(context, snapshots):
                continue
            definition = item.source
        else:
            definition = item
        if paths:
            if any(
                ancestor is definition
                for ancestor in path[:-1]
                if isinstance(ancestor, _Definition)
            ):
                continue
        else:
            if definition in visited:
                continue
            visited.add(definition)
        if definition._declarations(context):
            if paths:
                yield definition, path
            else:
                yield definition, None
        if paths:
            pending.extend((source, path) for source in definition._sources)
        else:
            pending.extend(definition._sources)


def resolve(sources, context=None, *, snapshots=None):
    """Resolve effective declarations for a context."""
    result = {}
    for definition, _ in _applicable(sources, context, snapshots=snapshots):
        for name, value in definition._declarations(context).items():
            result.setdefault(name, value)
    return result
