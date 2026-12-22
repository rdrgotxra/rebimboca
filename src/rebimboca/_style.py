"""Declare and resolve view-wide and per-element visual effects."""

from typing import NamedTuple

from . import _validate
from ._inventory import styles
from ._selection import _ElementSet


class _Dependencies(NamedTuple):
    """Live objects referenced by a composition, regardless of scope."""

    styles: set[Style]
    selections: set[_ElementSet]


def _require_unscoped(instance):
    if instance._selection is not None:
        raise AttributeError("Scoped styles are read-only")


class Setting:
    """Read effective values and manage local declarations."""

    def __init__(self, rule, storage):
        self.rule = rule
        self.storage = storage

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        for style, _ in _applicable((instance,)):
            if self.name in style._element:
                return style._element[self.name]
            if self.name in style._view:
                return style._view[self.name]
        return None

    def __set__(self, instance, value):
        _require_unscoped(instance)
        if value is None:
            self.__delete__(instance)
            return
        if isinstance(self.rule, type):
            if not isinstance(value, self.rule):
                raise TypeError(f"{self.name} expects {self.rule.__name__}")
        else:
            value = self.rule(value)
        values = getattr(instance, self.storage)
        previous = values.get(self.name)
        values[self.name] = value
        # A reassigned interpreter may read an edited external palette.
        if callable(value) or previous is None or previous != value:
            instance._notify(self)

    def __delete__(self, instance):
        _require_unscoped(instance)
        values = getattr(instance, self.storage)
        if self.name in values:
            del values[self.name]
            instance._notify(self)


class Style:
    """Compose live styles in order, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting the local declaration and restores inheritance.
    Binding with @ returns a read-only scoped Style.
    """

    __slots__ = (
        "__weakref__",
        "_element",
        "_name",
        "_selection",
        "_sources",
        "_users",
        "_view",
    )

    visible = Setting(bool, "_element")
    opacity = Setting(_validate.opacity, "_element")
    color = Setting(_validate.color, "_element")
    background = Setting(_validate.color, "_view")
    material = Setting(_validate.material, "_element")

    def __init__(
        self,
        *sources,
        name=None,
        visible=None,
        opacity=None,
        color=None,
        background=None,
        material=None,
    ):
        self._name = _validate.name(name)
        self._selection = None
        self._sources = tuple(
            _validate.contribution(source) for source in sources
        )
        self._users = None
        self._element = {}
        self._view = {}
        # A subclass may replace a setting with a read-only property.
        for key, value in (
            ("visible", visible),
            ("opacity", opacity),
            ("color", color),
            ("background", background),
            ("material", material),
        ):
            if value is not None:
                setattr(self, key, value)
        styles._add(self)

    @property
    def name(self):
        """The optional description of this definition alone."""
        return self._name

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

    @property
    def style(self):
        """The underlying style when scoped, or this style itself."""
        return self._sources[0] if self._selection is not None else self

    @property
    def selection(self):
        """The live selection bound to this style, or None."""
        return self._selection

    def __matmul__(self, target):
        """Bind this style to a selection, returning another Style."""
        if self._selection is not None:
            return Style._scoped(
                self.style, self._selection._intersect(target)
            )
        return Style._scoped(self, _ElementSet._bind(target))

    @classmethod
    def _scoped(cls, style, selection):
        scoped = object.__new__(cls)
        scoped._name = None
        scoped._selection = selection
        scoped._sources = (style,)
        scoped._users = None
        scoped._element = {}
        scoped._view = {}
        styles._add(scoped)
        return scoped

    def _is_empty(self):
        return (
            self._selection is None
            and not self._sources
            and not self._element
            and not self._view
        )

    def _notify(self, setting):
        if self._users:
            from ._runtime import refresh

            refresh(self._users, view_only=setting.storage == "_view")

    def resolve(self, element=None):
        """Resolve view-wide declarations or those for one element."""
        return resolve((self,), element)


def contributions(sources):
    """Walk all bindings, expanding each shared style only once."""
    seen = set()
    pending = list(sources)
    while pending:
        style = pending.pop()
        if style in seen:
            continue
        seen.add(style)
        yield style
        pending.extend(style._sources)


def dependencies(sources):
    """Collect each dependency once, including empty selections."""
    styles = set()
    selections = set()
    for style in contributions(sources):
        styles.add(style)
        if style._selection is not None:
            selections.add(style._selection)
    return _Dependencies(styles, selections)


def _applicable(sources, element=None):
    """Yield declared styles and paths, highest priority first."""
    pending = [(source, ()) for source in sources]
    visited = set()
    while pending:
        style, parent = pending.pop()
        path = parent + (style,)
        if style._selection is not None and (
            element is None or element not in style._selection()
        ):
            continue
        if style in visited:
            continue
        visited.add(style)
        if style._element or style._view:
            yield style, path
        pending.extend((source, path) for source in style._sources)


def resolve(sources, element=None):
    """Resolve view-wide declarations or those for one element."""
    result = {}
    for style, _ in _applicable(sources, element):
        values = style._view if element is None else style._element
        for name, value in values.items():
            result.setdefault(name, value)
    return result
