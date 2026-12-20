"""Declare and resolve view-wide and per-element visual effects."""

from copy import copy
from functools import cache
from weakref import WeakSet

from . import _validate
from ._selection import Selection

_MISSING = object()


class Setting:
    """Read effective values and manage local declarations."""

    def __init__(self, rule):
        self.rule = rule

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        owner = instance._owner(self.name)
        if owner is not None:
            return owner._declared[self.name]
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
        if instance is not None and instance.scope is not None:
            return None
        return super().__get__(instance, owner)

    def __set__(self, instance, value):
        if instance.scope is not None:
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
            raise TypeError("Expected Style instances")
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
        return None if self._scope is None else self._scope.elements

    def __matmul__(self, selection):
        """Restrict the whole composition, retaining subclass state."""
        scoped = copy(self)
        if scoped is self or type(scoped) is not type(self):
            raise TypeError("Expected a new instance of the same Style type")
        scoped._declared = {}
        scoped._observers = WeakSet()
        scoped._sources = (self,)
        scoped._scope = Selection(selection, self._scope)
        return scoped

    def _owner(self, name):
        for style, _ in self._walk():
            if name in style._declared:
                return style
        return None

    def _notify(self):
        refresh_views(self._observers)

    def _walk(self, element=_MISSING, *, dependencies=False):
        """Visit sources by priority, keeping their top-level index."""
        pending = [(self, None)]
        visited = set()
        while pending:
            style, index = pending.pop()
            if style in visited:
                continue
            visited.add(style)
            if not dependencies and style._scope is not None:
                if element is _MISSING and style is not self:
                    continue
                if element is not _MISSING and element not in style.scope:
                    continue
            yield style, index
            # The last source is popped first, after local declarations.
            for i, source in enumerate(style._sources):
                pending.append((source, i if index is None else index))

    def _iter_sources(self):
        """Include restricted sources even when their scope is empty."""
        for style, _ in self._walk(dependencies=True):
            yield style

    def _apply(self, element, result, origins=None, layer=None):
        """Keep the first value encountered for each property."""
        if element is _MISSING and self._scope is not None:
            return
        domain = ViewSetting if element is _MISSING else ElementSetting
        seen = set()
        for style, index in self._walk(element):
            if not style._declared:
                continue
            names = style._settings()[domain]
            for name, value in style._declared.items():
                if name in names and name not in seen:
                    seen.add(name)
                    result[name] = value
                    if origins is not None:
                        origins[name] = (layer, index or 0, style)

    def resolve(self, element=_MISSING):
        """Resolve view-wide declarations, or those for one element."""
        result = {}
        self._apply(element, result)
        return result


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
