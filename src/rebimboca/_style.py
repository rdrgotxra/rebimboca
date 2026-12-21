"""Declare and resolve view-wide and per-element visual effects."""

from copy import copy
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
    """Contribute to each element within the style's scope."""


class ViewSetting(Setting):
    """Contribute to the whole view from unrestricted styles only."""

    def __get__(self, instance, owner=None):
        if instance is not None and instance._scope is not None:
            return None
        return super().__get__(instance, owner)

    def __set__(self, instance, value):
        if instance._scope is not None:
            raise ValueError(
                f"{self.name} cannot be declared on a restricted Style"
            )
        super().__set__(instance, value)


class Style:
    """Compose live styles in order, then apply local declarations."""

    __slots__ = ("_declared", "_observers", "_scope", "_sources")

    visible = ElementSetting(bool)
    opacity = ElementSetting(_validate.opacity)
    color = ElementSetting(_validate.color)
    background = ViewSetting(_validate.color)
    material = ElementSetting(_validate.material)

    def __init__(
        self,
        *sources,
        visible=_MISSING,
        opacity=_MISSING,
        color=_MISSING,
        background=_MISSING,
        material=_MISSING,
    ):
        self._declared = {}
        if not all(isinstance(source, Style) for source in sources):
            raise TypeError("Expected a Style. Compose with Style(a, b).")
        self._sources = sources
        self._scope = None
        self._observers = WeakSet()
        if visible is not _MISSING:
            self.visible = visible
        if opacity is not _MISSING:
            self.opacity = opacity
        if color is not _MISSING:
            self.color = color
        if background is not _MISSING:
            self.background = background
        if material is not _MISSING:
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
        """Display sources, local declarations and scope."""
        return self._describe(4)

    def _describe(self, depth):
        if not depth:
            return "..."
        values = [source._describe(depth - 1) for source in self._sources]
        values.extend(f"{k}={v!r}" for k, v in self._declared.items())
        text = f"{type(self).__name__}({', '.join(values)})"
        if self._scope is not None:
            count = len(self.scope)
            noun = "element" if count == 1 else "elements"
            text += f" @ {count} {noun}"
        return text

    @property
    def declared(self):
        """A copy of the local declarations on this style."""
        return dict(self._declared)

    @property
    def sources(self):
        """Live contributions in application order."""
        return self._sources

    @property
    def scope(self):
        """The current frozen selection, or None when unrestricted."""
        return None if self._scope is None else self._scope()

    @property
    def selection(self) -> Selection | None:
        """Return the live selection, or None for a general style."""
        return self._scope

    def __matmul__(self, selection) -> Style:
        """Restrict the whole composition, retaining subclass state."""
        scoped = copy(self)
        if scoped is self or type(scoped) is not type(self):
            raise TypeError("Expected a new instance of the same Style type")
        scoped._declared = {}
        scoped._observers = WeakSet()
        scoped._sources = (self,)
        scoped._scope = (
            Selection._bind(selection)
            if self._scope is None
            else self._scope._intersect(selection)
        )
        return scoped

    def _notify(self):
        refresh_views(self._observers)

    def _collect_dependencies(self):
        """Collect each dependency once, including empty selections."""
        styles = set()
        selections = set()
        pending = [self]
        while pending:
            style = pending.pop()
            if style in styles:
                continue
            if style._scope is not None:
                selections.add(style._scope)
            styles.add(style)
            pending.extend(style._sources)
        return _Dependencies(styles, selections)

    def _iter_applicable_styles(self, element=_MISSING):
        """Yield styles with declarations, highest priority first."""
        pending = [self]
        visited = set()
        while pending:
            style = pending.pop()
            if (
                style._scope is not None
                and element is not _MISSING
                and element not in style._scope()
            ):
                continue
            if style in visited:
                continue
            visited.add(style)
            if style._declared:
                yield style
            # Scalar reads follow a restriction chain, but a composition
            # has no general value for its restricted sources.
            if element is _MISSING and style._scope is None:
                pending.extend(s for s in style._sources if s._scope is None)
            else:
                pending.extend(style._sources)

    def resolve(self, element=_MISSING):
        """Resolve view-wide declarations or those for one element."""
        if not self._sources and not self._declared:
            return {}
        if element is _MISSING and self._scope is not None:
            return {}
        domain = ViewSetting if element is _MISSING else ElementSetting
        result = {}
        for style in self._iter_applicable_styles(element):
            names = style._settings()[domain]
            for name, value in style._declared.items():
                if name in names:
                    result.setdefault(name, value)
        return result


Contribution = Style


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
