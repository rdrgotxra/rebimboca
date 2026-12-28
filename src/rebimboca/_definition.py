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
    """Describe one typed declaration for a view, element or surface.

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
        if scope not in ("element", "view", "surface"):
            raise ValueError(
                f"Expected 'element', 'view' or 'surface', got {scope!r}"
            )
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
        if name.startswith("_"):
            raise TypeError(f"Setting name cannot be private: {name!r}")
        if self.scope not in owner._domains:
            raise TypeError(
                f"{owner.__name__} cannot declare {self.scope} settings"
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


class Composition:
    """Declare the families accepted alongside the owning family."""

    def __init__(self, *additional, restrictions=False):
        self.families = additional
        self.restrictions = restrictions

    def __set_name__(self, owner, name):
        self.families = (owner, *self.families)

    def validate(self, items):
        for item in items:
            source = source_of(item) if self.restrictions else item
            if not isinstance(source, self.families):
                names = " or ".join(cls.__name__ for cls in self.families)
                if isinstance(item, Restriction) and not self.restrictions:
                    raise TypeError(
                        f"Expected unrestricted {names}. "
                        "Apply restrictions in Style or View.style."
                    )
                raise TypeError(f"Expected {names} in composition")
        return items

    def __get__(self, instance, owner=None):
        return self if instance is None else instance._composition

    def __set__(self, instance, value):
        raise AttributeError("composition is read-only")


class _Definition:
    """Compose sources in order, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting it. Use resolve() to include inherited values. A
    subclass may add domain settings with Setting descriptors and
    accept them as constructor keywords.
    """

    __slots__ = (
        "__weakref__",
        "_composition",
        "_description",
        "_name",
    )

    def __init__(self, sources, name, description, **settings):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._composition = type(self).composition.validate(sources)
        for domain in self._domains:
            setattr(self, f"_{domain}", {})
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
        values = {}
        for domain in self._domains:
            values.update(getattr(self, f"_{domain}"))
        return values

    def __matmul__(self, target) -> Restriction:
        """Bind a definition to a live set without copying it."""
        return Restriction(self, (bind(target),))

    def _is_empty(self):
        return not self._composition and not self.declared

    def explain(self, element=None, *, surface=None):
        """Trace the winning and shadowed declarations."""
        from ._inspect import explain_definition

        return explain_definition(self, element, surface)


@dataclass(frozen=True, slots=True, eq=False)
class Restriction:
    """Require each scope to match the current element or surface."""

    source: _Definition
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
        if "surface" in self.source._domains:
            # A window and its finish may satisfy separate scopes.
            return Restriction(self.source, (*self.selections, bound))
        return Restriction(self.source, (self.selection & bound,))

    def resolve(self, element=None, *, surface=None):
        if "surface" in self.source._domains:
            return resolve_surface((self,), element, surface)
        return resolve_style((self,), element).settings

    def explain(self, element=None, *, surface=None):
        from ._inspect import explain_definition

        return explain_definition(self, element, surface)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)


Contribution = _Definition | Restriction


def as_tuple(value):
    if value is None:
        return ()
    return value if isinstance(value, tuple) else (value,)


def source_of(item):
    return item.source if isinstance(item, Restriction) else item


def _walk(sources, domain, element, surface, snapshots, paths):
    """Visit applicable contributions in descending priority."""
    pending = [(s, i, ()) for i, s in enumerate(sources)]
    visited = set()
    targets = None
    while pending:
        item, index, parent = pending.pop()
        path = parent + (item,) if paths else ()
        node = source_of(item)
        if domain not in node._domains:
            # Let the caller defer contributions to their own domain.
            yield item, node, index, path
            continue
        if isinstance(item, Restriction):
            if domain == "view":
                continue
            if targets is None:
                targets = node._targets(element, surface)
            if not all(
                group._matches(targets, snapshots) for group in item.selections
            ):
                continue

        # Inspection visits every path, even after a shared definition
        # has contributed its values through a higher-priority path.
        if not paths and node in visited:
            continue
        visited.add(node)
        yield item, node, index, path
        pending.extend((s, index, path) for s in node._composition)


class _Resolved(NamedTuple):
    settings: dict
    materials: tuple


def resolve_style(
    sources, element=None, *, snapshots=None, view_only=False, trace=None
):
    """Keep pending finishes separate from resolved style settings."""
    domain = "view" if view_only else "element"
    result = {}
    finishes = {}
    contributions = _walk(
        sources, domain, element, None, snapshots, trace is not None
    )
    for item, node, index, path in contributions:
        if "surface" in node._domains:
            if view_only:
                continue
            finishes[item] = None
            if trace is not None:
                trace(index, path, node, None)
            continue
        values = node._view if view_only else node._element
        if element is None and not view_only:
            values = node.declared
        if trace is not None:
            trace(index, path, node, values)
        for name, value in values.items():
            result.setdefault(name, value)
    return _Resolved(result, tuple(reversed(finishes)))


def resolve_surface(
    sources, element=None, surface=None, *, snapshots=None, trace=None
):
    """Resolve finishes for one element and surface pair."""
    result = {}
    contributions = _walk(
        sources, "surface", element, surface, snapshots, trace is not None
    )
    for _, node, index, path in contributions:
        if trace is not None:
            trace(index, path, node, node._surface)
        for name, value in node._surface.items():
            result.setdefault(name, value)
    return result


class _Dependencies(NamedTuple):
    definitions: set[_Definition]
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
            if "element" in item.source._domains:
                style_scopes.update(item.selections)
            item = item.source
        if not isinstance(item, _Definition) or item in definitions:
            continue
        definitions.add(item)
        pending.extend(item._composition)
    return _Dependencies(definitions, scopes, style_scopes)
