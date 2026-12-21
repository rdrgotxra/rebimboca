"""Declare and resolve view-wide and per-element visual effects."""

from dataclasses import dataclass
from functools import cache
from typing import NamedTuple
from weakref import WeakSet

from . import _validate
from ._selection import Selection

_MISSING = object()


class _Dependencies(NamedTuple):
    """Live objects referenced by a composition, regardless of scope."""

    styles: set[Style]
    selections: set[Selection]


class Setting:
    """Read effective values and manage local declarations."""

    def __init__(self, rule):
        self.rule = rule

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        for style in instance._iter_applicable_styles():
            if self.name in style._declared:
                return style._declared[self.name]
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
        previous = instance._declared.get(self.name, _MISSING)
        instance._declared[self.name] = value
        # A reassigned interpreter may read an edited external palette.
        if callable(value) or previous is _MISSING or previous != value:
            instance._notify()

    def __delete__(self, instance):
        if self.name in instance._declared:
            del instance._declared[self.name]
            instance._notify()


class ElementSetting(Setting):
    """Contribute to individual elements."""


class ViewSetting(Setting):
    """Contribute to the whole view from unrestricted styles only."""


class Style:
    """Compose live styles in order, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting the local declaration and restores inheritance.
    """

    __slots__ = ("_declared", "_observers", "_sources")

    visible = ElementSetting(bool)
    opacity = ElementSetting(_validate.opacity)
    color = ElementSetting(_validate.color)
    background = ViewSetting(_validate.color)
    material = ElementSetting(_validate.material)

    def __init__(
        self,
        *sources,
        visible=None,
        opacity=None,
        color=None,
        background=None,
        material=None,
    ):
        self._declared = {}
        if not all(isinstance(source, Contribution) for source in sources):
            raise TypeError(
                "Expected a Style or restriction. Compose with Style(a, b)."
            )
        self._sources = sources
        self._observers = WeakSet()
        if visible is not None:
            self.visible = visible
        if opacity is not None:
            self.opacity = opacity
        if color is not None:
            self.color = color
        if background is not None:
            self.background = background
        if material is not None:
            self.material = material

    @classmethod
    @cache
    def _settings(cls):
        """Group setting names by domain in declaration order."""
        groups = {Setting: [], ElementSetting: [], ViewSetting: []}
        for base in cls.__mro__:
            if base is object:
                break
            for name, value in vars(base).items():
                if isinstance(value, Setting) and getattr(cls, name) is value:
                    groups[Setting].append(name)
                    if isinstance(value, ViewSetting):
                        groups[ViewSetting].append(name)
                    else:
                        groups[ElementSetting].append(name)
        return {domain: tuple(names) for domain, names in groups.items()}

    def __repr__(self):
        """Display sources and local declarations."""
        return self._describe(4)

    def _describe(self, depth):
        if not depth:
            return "..."
        values = [source._describe(depth - 1) for source in self._sources]
        values.extend(f"{k}={v!r}" for k, v in self._declared.items())
        return f"{type(self).__name__}({', '.join(values)})"

    @property
    def declared(self):
        """A copy of the local declarations on this style."""
        return dict(self._declared)

    @property
    def sources(self):
        """Live contributions in application order."""
        return self._sources

    def __matmul__(self, target) -> Restriction:
        """Bind this style to a selection without copying it."""
        return Restriction(self, Selection._bind(target))

    def _notify(self):
        refresh_views(self._observers)

    def _collect_dependencies(self):
        """Collect each dependency once, including empty selections."""
        styles = set()
        selections = set()
        pending = [self]
        while pending:
            style = pending.pop()
            if isinstance(style, Restriction):
                selections.add(style.selection)
                style = style.style
            if style in styles:
                continue
            styles.add(style)
            pending.extend(style._sources)
        return _Dependencies(styles, selections)

    def _iter_applicable_styles(self, element=_MISSING):
        """Yield styles with declarations, highest priority first."""
        pending = [self]
        visited = set()
        while pending:
            style = pending.pop()
            if isinstance(style, Restriction):
                if element is _MISSING or element not in style.selection():
                    continue
                style = style.style
            if style in visited:
                continue
            visited.add(style)
            if style._declared:
                yield style
            pending.extend(style._sources)

    def resolve(self, element=_MISSING):
        """Resolve view-wide declarations or those for one element."""
        if not self._sources and not self._declared:
            return {}
        domain = ViewSetting if element is _MISSING else ElementSetting
        result = {}
        for style in self._iter_applicable_styles(element):
            names = style._settings()[domain]
            for name, value in style._declared.items():
                if name in names:
                    result.setdefault(name, value)
        return result


@dataclass(frozen=True, slots=True, eq=False)
class Restriction:
    """Bind a live style to a selection without owning declarations."""

    style: Style
    selection: Selection

    def __matmul__(self, target) -> Restriction:
        """Narrow the selection while keeping the same style."""
        return Restriction(self.style, self.selection._intersect(target))

    def resolve(self, element=_MISSING):
        """Contribute element properties only inside the selection."""
        if element is _MISSING or element not in self.selection:
            return {}
        return self.style.resolve(element)

    def __repr__(self):
        return self._describe(4)

    def _describe(self, depth):
        count = len(self.selection())
        noun = "element" if count == 1 else "elements"
        return f"{self.style._describe(depth)} @ {count} {noun}"


Contribution = Style | Restriction


def refresh_views(views):
    """Try every view before reporting presentation errors."""
    errors = []
    for view in tuple(views):
        try:
            view._refresh()
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise ExceptionGroup("View updates failed", errors)
