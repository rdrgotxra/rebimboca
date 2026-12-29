"""Compose live declarations and test their applicability."""

from dataclasses import dataclass
from typing import NamedTuple

from . import _ifc, _validate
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
    """Describe one typed declaration for a view or its content.

    ``rule`` is a type checked with isinstance, or a validator returning
    the accepted value. Stored callables are data: resolution returns
    them without invoking them. ``default`` and ``doc`` are optional
    read-only metadata for consumers; an absent declaration is never
    filled with ``default`` by resolve().
    """

    def __init__(
        self,
        rule,
        *,
        default=_MISSING,
        doc=None,
    ):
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
        self._default = default
        self._doc = doc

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
        return instance._declared.get(self.name)

    def _validate(self, value):
        if not isinstance(self.rule, type):
            return self.rule(value)
        if not isinstance(value, self.rule):
            raise TypeError(f"{self.name} expects {self.rule.__name__}")
        return value

    def _store(self, instance, value):
        """Store a valid declaration and report changes."""
        values = instance._declared
        if value is None:
            return values.pop(self.name, _MISSING) is not _MISSING
        value = self._validate(value)
        previous = values.get(self.name, _MISSING)
        values[self.name] = value
        return previous is _MISSING or not _same_value(previous, value)

    def __set__(self, instance, value):
        if self._store(instance, value):
            from ._runtime import notify

            notify(instance)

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


def _setting_hint(cls, name):
    """Suggest the owner of a misplaced built-in setting."""
    from ._material import Material
    from ._style import Style

    for family in (Material, Style):
        if not issubclass(cls, family) and _class_setting(family, name):
            return (
                f"{name!r} belongs to {family.__name__}. "
                f"Use bim.{family.__name__}({name}=...) in the composition."
            )
    return None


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
                if isinstance(item, tuple):
                    owner = self.families[0].__name__
                    raise TypeError(
                        f"Expected individual {names} sources. "
                        f"Use {owner}(*sources) to unpack a tuple."
                    )
                if isinstance(item, Restriction) and not self.restrictions:
                    raise TypeError(
                        f"Expected unrestricted {names} sources. "
                        "Use Style(material @ targets) to distribute them."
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
        "_declared",
        "_description",
        "_name",
    )

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        for base in cls.__bases__:
            if hasattr(base, "_domain") and cls._domain != base._domain:
                raise TypeError("A subclass cannot change its family domain")

    def __init__(self, sources, name, description, **settings):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._composition = type(self).composition.validate(sources)
        self._declared = {}
        for key, value in settings.items():
            setting = _class_setting(type(self), key)
            if setting is None:
                if value is None and _declares_setting(type(self), key):
                    continue
                if hint := _setting_hint(type(self), key):
                    raise TypeError(hint)
                raise TypeError(
                    f"{type(self).__name__}() got an unexpected keyword "
                    f"argument {key!r}"
                )
            if value is not None:
                # A new definition cannot have consumers yet.
                setting._store(self, value)

    def __setattr__(self, name, value):
        try:
            super().__setattr__(name, value)
        except AttributeError:
            if any(name in vars(base) for base in type(self).__mro__):
                raise
            if hint := _setting_hint(type(self), name):
                raise AttributeError(hint) from None
            raise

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
        return self._declared.copy()

    def __matmul__(self, target) -> Restriction:
        """Bind a definition to a live set without copying it."""
        return Restriction(self, (bind(target),))

    def _is_empty(self):
        return not self._composition and not self._declared

    def resolve(self, element=None, *, surface=None):
        """Resolve the definition's own domain or a target's content."""
        return resolve((self,), element, surface, domain=self._domain)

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

    def _is_empty(self):
        return False

    def __matmul__(self, target):
        # A window and its finish may satisfy separate conditions.
        return Restriction(self.source, (*self.selections, bind(target)))

    def resolve(self, element=None, *, surface=None):
        return resolve((self,), element, surface)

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


def _walk(sources, matches, *, paths=False, possible=None):
    """Visit local declarations before their sources, last layer first.

    Without a target, skip entire restricted subtrees. Inspection
    preserves each path through a shared definition. Before tessellation
    a surface may still satisfy a condition that the element missed.
    """
    pending = [(s, i, (), False) for i, s in enumerate(sources)]
    visited = set()
    while pending:
        item, index, parent, conditional = pending.pop()
        path = parent + (item,) if paths else ()
        if isinstance(item, Restriction) and (
            matches is None or not all(map(matches, item.selections))
        ):
            if possible is None or not possible.issuperset(item.selections):
                continue
            conditional = True
        node = source_of(item)
        if not paths:
            key = node, conditional
            if key in visited:
                continue
            visited.add(key)
        yield node, index, path, conditional
        pending.extend(
            (s, index, path, conditional) for s in node._composition
        )


def resolve(sources, element=None, surface=None, *, domain="view", trace=None):
    """Resolve one point without expanding live selections."""
    if element is None and surface is None:
        return _values(sources, None, domain=domain, trace=trace)
    name = _ifc.surface_name(element if surface is None else surface)
    targets = tuple(x for x in (element, surface, name) if x is not None)
    return _values(sources, lambda scope: scope._matches(targets), trace=trace)


def _values(sources, matches, *, domain="content", trace=None):
    """Keep the first applicable value per property across families."""
    result = {}
    for node, index, path, _ in _walk(
        sources, matches, paths=trace is not None
    ):
        if node._domain != domain:
            continue
        values = node._declared
        if trace is not None:
            trace(index, path, node, values)
        for name, value in values.items():
            result.setdefault(name, value)
    return result


class _Dependencies(NamedTuple):
    definitions: set[_Definition]
    scopes: set[_Expression]


def dependencies(sources):
    """Collect bindings once, even for currently empty scopes."""
    definitions = set()
    scopes = set()
    pending = list(sources)
    while pending:
        item = pending.pop()
        if isinstance(item, Restriction):
            scopes.update(item.selections)
            item = item.source
        if not isinstance(item, _Definition) or item in definitions:
            continue
        definitions.add(item)
        pending.extend(item._composition)
    return _Dependencies(definitions, scopes)
