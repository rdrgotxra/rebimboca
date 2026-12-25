"""Declare and resolve view-wide and per-element visual effects."""

from dataclasses import dataclass
from typing import NamedTuple

from . import _validate
from ._selection import _ElementSet


class _Dependencies(NamedTuple):
    """Live objects referenced by a composition, regardless of scope."""

    styles: set[Style]
    selections: set[_ElementSet]


_MISSING = object()
_FALLBACK_VISIBLE = True
_FALLBACK_SELECTABLE = True
_FALLBACK_BACKGROUND = "white"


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


class Style:
    """Compose one optional source, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting it. Use resolve() to include inherited values. A
    subclass may add domain settings with Setting descriptors and
    accept them as constructor keywords. Use ``|`` to compose styles
    in priority order.
    """

    __slots__ = (
        "__weakref__",
        "_description",
        "_element",
        "_name",
        "_sources",
        "_users",
        "_view",
    )

    visible = Setting(
        bool,
        "element",
        default=_FALLBACK_VISIBLE,
        doc="Whether the element is drawn.",
    )
    selectable = Setting(
        bool,
        "element",
        default=_FALLBACK_SELECTABLE,
        doc="Whether the pointer may select the element.",
    )
    opacity = Setting(
        _validate.opacity,
        "element",
        doc="Alpha multiplier for the element.",
    )
    color = Setting(
        _validate.color,
        "element",
        doc="Uniform color replacing the IFC appearance.",
    )
    background = Setting(
        _validate.color,
        "view",
        default=_FALLBACK_BACKGROUND,
        doc="Background color for the view.",
    )
    material = Setting(
        _validate.material,
        "element",
        doc="Mesh material or surface interpreter.",
        volatile=True,
    )

    def __init__(
        self,
        source=_MISSING,
        *,
        name=None,
        description=None,
        visible=None,
        selectable=None,
        opacity=None,
        color=None,
        background=None,
        material=None,
        **extra,
    ):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._sources = (
            () if source is _MISSING else (_validate.contribution(source),)
        )
        self._users = None
        self._element = {}
        self._view = {}
        # Skip unset options so a subclass may shadow a setting with a
        # read-only property.
        for key, value in (
            ("visible", visible),
            ("selectable", selectable),
            ("opacity", opacity),
            ("color", color),
            ("background", background),
            ("material", material),
        ):
            if value is not None:
                setattr(self, key, value)
        for key, value in extra.items():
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
        """A copy of the local declarations on this style."""
        return self._element | self._view

    @property
    def sources(self):
        """Live contributions in application order."""
        return self._sources

    def __matmul__(self, target) -> Restriction:
        """Bind this style to a selection without copying it."""
        return Restriction(self, _ElementSet._bind(target))

    def __or__(self, other):
        """Compose a new style with another contribution on top."""
        if not isinstance(other, Contribution):
            return NotImplemented
        return _compose(self, other)

    def __ror__(self, other):
        """Treat None as an empty base for augmented composition."""
        if other is None:
            return self
        return NotImplemented

    def _is_empty(self):
        return not self._sources and not self._element and not self._view

    def _notify(self, setting):
        if self._users:
            from ._runtime import refresh

            refresh(self._users, view_only=setting.scope == "view")

    def _declarations(self, element):
        """Local declarations at this resolution level."""
        return self._view if element is None else self._element

    def resolve(self, element=None):
        """Resolve view-wide declarations or those for one element."""
        return resolve((self,), element)


@dataclass(frozen=True, slots=True, eq=False)
class Restriction:
    """Bind a live style to a selection without owning declarations."""

    style: Style
    selection: _ElementSet

    def _is_empty(self):
        # A currently empty selection may gain members on update.
        return False

    def __matmul__(self, target) -> Restriction:
        """Narrow the selection while keeping the same style."""
        return Restriction(self.style, self.selection._intersect(target))

    def __or__(self, other):
        """Compose a new style with another contribution on top."""
        if not isinstance(other, Contribution):
            return NotImplemented
        return _compose(self, other)

    def __ror__(self, other):
        """Treat None as an empty base for augmented composition."""
        if other is None:
            return self
        return NotImplemented

    def resolve(self, element=None):
        """Contribute element properties only inside the selection."""
        return resolve((self,), element)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)


Contribution = Style | Restriction


def _compose(left, right):
    """Build an anonymous composition node from two contributions."""
    style = Style.__new__(Style)
    style._name = None
    style._description = None
    style._sources = (left, right)
    style._users = None
    style._element = {}
    style._view = {}
    return style


def contributions(sources):
    """Walk all bindings, expanding each shared style only once."""
    seen = set()
    pending = list(sources)
    while pending:
        style = pending.pop()
        if isinstance(style, Restriction):
            yield style
            style = style.style
        if style in seen:
            continue
        seen.add(style)
        yield style
        pending.extend(style._sources)


def dependencies(sources):
    """Collect each dependency once, including empty selections."""
    styles = set()
    selections = set()
    for item in contributions(sources):
        if isinstance(item, Restriction):
            selections.add(item.selection)
        else:
            styles.add(item)
    return _Dependencies(styles, selections)


def _applicable(sources, element=None, *, paths=False, snapshots=None):
    """Yield declared styles highest priority first.

    With ``paths=True``, yield ``(style, path)`` pairs for inspection.
    ``snapshots`` optionally caches selection snapshots for one batch.
    """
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
            if element is None:
                continue
            if snapshots is None:
                selected = item.selection()
            else:
                selected = snapshots.get(item.selection)
                if selected is None:
                    selected = snapshots[item.selection] = item.selection()
            if element not in selected:
                continue
            style = item.style
        else:
            style = item
        if style in visited:
            continue
        visited.add(style)
        if style._element or style._view:
            if paths:
                yield style, path
            else:
                yield style
        if paths:
            pending.extend((source, path) for source in style._sources)
        else:
            pending.extend(style._sources)


def resolve(sources, element=None, *, snapshots=None):
    """Resolve view-wide declarations or those for one element."""
    result = {}
    for style in _applicable(sources, element, snapshots=snapshots):
        for name, value in style._declarations(element).items():
            result.setdefault(name, value)
    return result
