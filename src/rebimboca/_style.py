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
        """Summarize the effective values and the element scope."""
        values = (
            [repr(source) for source in self._sources]
            if len(self._sources) > 1
            else []
        )
        for name in self._settings()[Setting]:
            value = getattr(self, name)
            if value is not None:
                values.append(f"{name}={value!r}")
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
    def source(self):
        """The sole source, or None for zero or multiple sources."""
        return self._sources[0] if len(self._sources) == 1 else None

    @property
    def sources(self):
        """Live contributions in application order."""
        return self._sources

    @property
    def scope(self):
        """The current frozen selection, or None when unrestricted."""
        return None if self._scope is None else self._scope.elements

    def __call__(self, **settings):
        """Specialize this live style without widening its scope."""
        # Preserve subclass state and scope without replaying defaults.
        specialized = copy(self)
        if specialized is self or type(specialized) is not type(self):
            raise TypeError("Expected a new instance of the same Style type")
        specialized._declared = {}
        specialized._observers = WeakSet()
        specialized._sources = (self,)
        for name, value in settings.items():
            if not isinstance(getattr(type(self), name, None), Setting):
                raise TypeError(f"Unknown setting: {name!r}")
            setattr(specialized, name, value)
        return specialized

    def __matmul__(self, selection):
        """Restrict this style to elements, files or a query."""
        scoped = self()
        scoped._scope = Selection(selection, self._scope)
        return scoped

    def _iter_sources(self):
        """Include empty and restricted dependencies."""
        yield self
        for source in self._sources:
            yield from source._iter_sources()

    def _owner(self, name):
        # A scalar read follows specialization, never picks a region.
        style = self
        while style is not None:
            if name in style._declared:
                return style
            if (
                style._scope is None
                and style.source is not None
                and style.source._scope is not None
            ):
                break
            style = style.source
        return None

    def _notify(self):
        refresh_views(self._observers)

    def _apply(self, element, result, origins=None, layer=None, index=None):
        """Apply sources in order, then overwrite only local keys."""
        if self._scope is not None and (
            element is _MISSING or element not in self._scope.elements
        ):
            return
        for i, source in enumerate(self._sources):
            source._apply(
                element, result, origins, layer, i if index is None else index
            )
        if not self._declared:
            return
        domain = ViewSetting if element is _MISSING else ElementSetting
        names = self._settings()[domain]
        for name, value in self._declared.items():
            if name in names:
                result[name] = value
                if origins is not None:
                    origins[name] = (layer, index or 0, self)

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
