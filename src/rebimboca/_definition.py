"""Compose live declarations and test their applicability."""

from dataclasses import dataclass

from . import _validate
from ._selection import _ElementSet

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


class _Definition:
    """Compose sources in order, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting it. Use resolve() to include inherited values. A
    subclass may add domain settings with Setting descriptors and
    accept them as constructor keywords.
    """

    _surface_scope = False

    def _targets(self, element, surface):
        return (element,)

    __slots__ = (
        "__weakref__",
        "_description",
        "_element",
        "_name",
        "_sources",
        "_users",
        "_view",
    )

    def __init__(self, sources, name, description, **settings):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._sources = sources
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

    def __matmul__(self, target) -> Restriction:
        """Bind a definition to a live set without copying it."""
        return Restriction(self, (_ElementSet._bind(target),))

    def _is_empty(self):
        return not self._sources and not self._element and not self._view

    def _collect(self, result):
        for name, value in self._element.items():
            result.setdefault(name, value)

    def _notify(self, setting):
        if self._users:
            from ._runtime import refresh

            refresh(self._users, view_only=setting.scope == "view")

    def resolve(self, element=None):
        """Return applicable declarations without graphical defaults."""
        return resolve((self,), element)

    def explain(self, element=None, *, surface=None):
        """Trace the winning and shadowed declarations."""
        from ._inspect import explain_definition

        return explain_definition(self, element, surface)


@dataclass(frozen=True, slots=True, eq=False)
class Restriction:
    """Require each scope to match the current element or surface."""

    source: _Definition
    selections: tuple[_ElementSet, ...]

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
        bound = _ElementSet._bind(target)
        if self.source._surface_scope:
            # A window and its finish may satisfy separate scopes.
            return Restriction(self.source, (*self.selections, bound))
        return Restriction(self.source, (self.selection & bound,))

    def resolve(self, element=None, *, surface=None):
        return resolve((self,), element, surface=surface)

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


def _matches(group, targets, snapshots):
    selected = None if snapshots is None else snapshots.get(group)
    if selected is None:
        selected = group()
        if snapshots is not None:
            snapshots[group] = selected
    return not selected.isdisjoint(targets)


def applicable(
    sources, element=None, surface=None, *, paths=False, snapshots=None
):
    """Walk highest priority first, retaining paths for inspection."""
    pending = [(s, ()) for s in sources] if paths else list(sources)
    visited = set()
    targets = None
    while pending:
        if paths:
            item, parent = pending.pop()
            path = parent + (item,)
        else:
            item = pending.pop()
        if isinstance(item, Restriction):
            if targets is None:
                targets = item.source._targets(element, surface)
            if not all(
                _matches(group, targets, snapshots)
                for group in item.selections
            ):
                continue
            node = item.source
        else:
            node = item
        # The highest applicable occurrence already settled every
        # property of this node. Inspection keeps the losing paths.
        if not paths:
            if node in visited:
                continue
            visited.add(node)
        if node._element or node._view:
            yield (node, path) if paths else node
        if paths:
            pending.extend((s, path) for s in node._sources)
        else:
            pending.extend(node._sources)


def resolve(
    sources, element=None, *, surface=None, snapshots=None, view_only=False
):
    """Keep the first value seen for each property in priority order."""
    result = {}
    for node in applicable(sources, element, surface, snapshots=snapshots):
        if element is None and surface is None:
            for name, value in node._view.items():
                result.setdefault(name, value)
        if not view_only:
            node._collect(result)
    return result
