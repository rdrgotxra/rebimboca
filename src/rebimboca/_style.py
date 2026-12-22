"""Declare and resolve view-wide and per-element visual effects."""

from dataclasses import dataclass
from typing import NamedTuple

from . import _validate
from ._inventory import styles
from ._selection import _ElementSet


class _Dependencies(NamedTuple):
    """Live objects referenced by a composition, regardless of scope."""

    styles: set[Style]
    selections: set[_ElementSet]


class Setting:
    """Read effective values and manage local declarations."""

    storage = "_element"

    def __init__(self, rule):
        self.rule = rule

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        for style in _applicable((instance,)):
            if self.name in style._element:
                return style._element[self.name]
            if self.name in style._view:
                return style._view[self.name]
        return None

    def __set__(self, instance, value):
        if value is None:
            self.__delete__(instance)
            return
        if isinstance(self.rule, type):
            if not isinstance(value, self.rule):
                raise TypeError(f"{self.name} expects {self.rule.__name__}")
        else:
            self.rule(value)
        values = getattr(instance, self.storage)
        previous = values.get(self.name)
        values[self.name] = value
        # A reassigned interpreter may read an edited external palette.
        if callable(value) or previous is None or previous != value:
            instance._notify(self)

    def __delete__(self, instance):
        values = getattr(instance, self.storage)
        if self.name in values:
            del values[self.name]
            instance._notify(self)


class ElementSetting(Setting):
    """Contribute to individual elements."""


class ViewSetting(Setting):
    """Contribute to the whole view from unrestricted styles only."""

    storage = "_view"


class Style:
    """Compose live styles in order, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting the local declaration and restores inheritance.
    """

    __slots__ = (
        "__weakref__",
        "_element",
        "_name",
        "_sources",
        "_users",
        "_view",
    )

    visible = ElementSetting(bool)
    opacity = ElementSetting(_validate.opacity)
    color = ElementSetting(_validate.color)
    background = ViewSetting(_validate.color)
    material = ElementSetting(_validate.material)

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
        self._users = None
        self._element = {}
        self._view = {}
        for source in sources:
            check_source(source)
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
        self._sources = sources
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

    def __matmul__(self, target) -> Restriction:
        """Bind this style to a selection without copying it."""
        return Restriction(self, _ElementSet._bind(target))

    @property
    def empty(self):
        """Whether the style has no sources or local declarations."""
        return not self._sources and not self._element and not self._view

    def _is_empty(self):
        return self.empty

    def _notify(self, setting):
        if self._users:
            from ._runtime import refresh

            refresh(self._users, view_only=isinstance(setting, ViewSetting))

    def resolve(self, element=None):
        """Resolve view-wide declarations or those for one element."""
        return resolve((self,), element)


@dataclass(frozen=True, slots=True, eq=False)
class Restriction:
    """Bind a live style to a selection without owning declarations."""

    style: Style
    selection: _ElementSet

    def _is_empty(self):
        # A currently empty selection can gain members on update.
        return False

    def __matmul__(self, target) -> Restriction:
        """Narrow the selection while keeping the same style."""
        return Restriction(self.style, self.selection._intersect(target))

    def resolve(self, element=None):
        """Contribute element properties only inside the selection."""
        return resolve((self,), element)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)


Contribution = Style | Restriction


def check_source(source):
    if not isinstance(source, Contribution):
        raise TypeError(
            "Expected a Style or restriction. Compose with Style(a, b)."
        )
    return source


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


def _applicable(sources, element=None, *, trace=None):
    """Yield styles with declarations, highest priority first."""
    pending = list(sources)
    if trace is not None:
        paths = [()] * len(pending)
    visited = set()
    while pending:
        style = pending.pop()
        if trace is not None:
            path = paths.pop() + (style,)
        if isinstance(style, Restriction):
            if element is None or element not in style.selection():
                continue
            style = style.style
        if style in visited:
            continue
        visited.add(style)
        if style._element or style._view:
            if trace is not None:
                trace["path"] = path
            yield style
        pending.extend(style._sources)
        if trace is not None:
            paths.extend([path] * len(style._sources))


def resolve(sources, element=None):
    """Resolve view-wide declarations or those for one element."""
    result = {}
    for style in _applicable(sources, element):
        values = style._view if element is None else style._element
        for name, value in values.items():
            result.setdefault(name, value)
    return result
