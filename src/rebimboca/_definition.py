"""Compose live declarations and test their applicability."""

from dataclasses import dataclass
from typing import NamedTuple

from . import _validate
from ._selection import _Expression, bind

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
    filled with ``default`` by resolve().
    """

    def __init__(
        self,
        rule,
        scope,
        *,
        default=_MISSING,
        doc=None,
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
        if not issubclass(owner, _Definition):
            raise TypeError("Only specialized definitions accept settings")
        if name.startswith("_"):
            raise TypeError(f"Setting name cannot be private: {name!r}")
        if name == "material" and not owner._surface_scope:
            raise TypeError(
                "Style resolution reserves 'material' for finishes"
            )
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

    def _validate(self, value):
        if not isinstance(self.rule, type):
            return self.rule(value)
        if not isinstance(value, self.rule):
            raise TypeError(f"{self.name} expects {self.rule.__name__}")
        return value

    def _store(self, instance, value):
        """Store a valid declaration and report changes."""
        values = getattr(instance, self.storage)
        if value is None:
            return values.pop(self.name, _MISSING) is not _MISSING
        value = self._validate(value)
        previous = values.get(self.name, _MISSING)
        values[self.name] = value
        return previous is _MISSING or not _same_value(previous, value)

    def __set__(self, instance, value):
        if self._store(instance, value):
            from ._runtime import notify

            notify(instance, self)

    def __delete__(self, instance):
        self.__set__(instance, None)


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


class _Contribution:
    """Keep an ordered graph of shared layers and their metadata."""

    _surface_scope = False

    def _targets(self, element, surface):
        return (element,)

    __slots__ = (
        "__weakref__",
        "_description",
        "_name",
        "_sources",
    )

    def __init__(self, sources, name, description):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._sources = sources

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

    def __matmul__(self, target) -> Restriction:
        """Bind a definition to a live set without copying it."""
        return Restriction(self, (bind(target),))

    def _is_empty(self):
        return not self._sources

    def resolve(self, element=None):
        """Return applicable declarations without graphical defaults."""
        return resolve((self,), element)

    def explain(self, element=None, *, surface=None):
        """Trace the winning and shadowed declarations."""
        from ._inspect import explain_definition

        return explain_definition(self, element, surface)


class _Definition(_Contribution):
    """Apply local settings over bases of the same family."""

    __slots__ = ("_element", "_view")

    def __init__(self, bases, name, description, **settings):
        super().__init__(bases, name, description)
        self._element = {}
        self._view = {}
        for key, value in settings.items():
            setting = _class_setting(type(self), key)
            if setting is None:
                if value is None and _declares_setting(type(self), key):
                    continue
                raise TypeError(
                    f"{type(self).__name__}() got an unexpected keyword "
                    f"argument {key!r}"
                )
            if value is not None:
                # A new definition cannot have consumers yet.
                setting._store(self, value)

    @property
    def bases(self):
        """Definitions and restrictions in application order."""
        return self._sources

    @property
    def declared(self):
        """A copy of the local declarations on this definition."""
        return self._element | self._view

    def _is_empty(self):
        return not self._sources and not self._element and not self._view


@dataclass(frozen=True, slots=True, eq=False)
class Restriction:
    """Require each scope to match the current element or surface."""

    source: _Contribution
    selections: tuple[_Expression, ...]

    @property
    def selection(self):
        """The live set when the restriction has a single scope."""
        if len(self.selections) != 1:
            raise AttributeError("Multiple scopes: use .selections")
        return self.selections[0]

    @property
    def style(self):
        """The original definition, retained for style callers."""
        return self.source

    def _is_empty(self):
        return False

    def __matmul__(self, target):
        bound = bind(target)
        if self.source._surface_scope:
            # A window and its finish may satisfy separate scopes.
            return Restriction(self.source, (*self.selections, bound))
        return Restriction(self.source, (self.selection & bound,))

    def resolve(self, element=None, *, surface=None):
        return resolve(
            (self,),
            element,
            surface=surface,
            material_scope=self.source._surface_scope,
        )

    def explain(self, element=None, *, surface=None):
        from ._inspect import explain_definition

        return explain_definition(self, element, surface)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)


Contribution = _Contribution | Restriction


def as_tuple(value):
    if value is None:
        return ()
    return value if isinstance(value, tuple) else (value,)


def source_of(item):
    return item.source if isinstance(item, Restriction) else item


def validate_sources(value, *families):
    """Check flat contributions without replacing the caller's tuple."""
    for item in as_tuple(value):
        if not isinstance(source_of(item), families):
            names = ", ".join(cls.__name__ for cls in families)
            raise TypeError(f"Invalid contribution. Expected: {names}")
    return value


def resolve(
    sources,
    element=None,
    *,
    surface=None,
    material_scope=False,
    snapshots=None,
    view_only=False,
    trace=None,
):
    """Resolve style layers or evaluate finishes for a known surface."""
    result = {}
    paths = trace is not None
    pending = (
        [(s, i, ()) for i, s in enumerate(sources)] if paths else list(sources)
    )
    visited = set()
    targets = None
    finishes = []
    while pending:
        if paths:
            item, index, parent = pending.pop()
            path = parent + (item,)
        else:
            item = pending.pop()
        node = source_of(item)
        if not material_scope and node._surface_scope:
            # A restriction may match only the surface or its IFC name.
            # Keep the whole rule until the palette knows that surface.
            if not view_only:
                if paths:
                    trace(index, path, node, {"material": item})
                if item not in visited:
                    finishes.append(item)
                    visited.add(item)
            continue
        if isinstance(item, Restriction):
            if view_only:
                continue
            if targets is None:
                targets = item.source._targets(element, surface)
            if not all(
                group._matches(targets, snapshots) for group in item.selections
            ):
                continue

        # Inspection visits every path, even after a shared definition
        # has contributed its values through a higher-priority path.
        if paths:
            pending.extend((s, index, path) for s in node._sources)
        elif node in visited:
            continue
        else:
            pending.extend(node._sources)

        if not isinstance(node, _Definition):
            visited.add(node)
            continue

        if view_only:
            values = node._view
        elif element is None and surface is None:
            values = node.declared
        else:
            values = node._element
        if paths:
            trace(index, path, node, values)
            if node in visited:
                continue
        visited.add(node)
        for name, value in values.items():
            result.setdefault(name, value)
    if finishes:
        result["material"] = (
            finishes[0] if len(finishes) == 1 else tuple(reversed(finishes))
        )
    return result


class _Dependencies(NamedTuple):
    definitions: set[_Contribution]
    scopes: set[_Expression]
    style_scopes: set[_Expression]


def dependencies(sources):
    """Collect bindings once, even for currently empty scopes."""
    definitions = set()
    scopes = set()
    style_scopes = set()
    pending = list(sources)
    while pending:
        item = pending.pop()
        if isinstance(item, Restriction):
            scopes.update(item.selections)
            if not item.source._surface_scope:
                style_scopes.update(item.selections)
            item = item.source
        if not isinstance(item, _Contribution) or item in definitions:
            continue
        definitions.add(item)
        pending.extend(item._sources)
    return _Dependencies(definitions, scopes, style_scopes)
