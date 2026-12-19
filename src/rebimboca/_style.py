"""Declare and resolve view-wide and per-element visual effects."""

from collections.abc import Mapping
from copy import copy
from types import MappingProxyType
from weakref import WeakSet

from ._ifc import is_entity, is_model, products

_MISSING = object()


def _elements(selection, active):
    """Yield individual elements from nested selections."""
    if selection is None:
        return
    if isinstance(selection, Style):
        raise TypeError("selection expects elements, not Styles")
    if (
        is_model(selection)
        or is_entity(selection)
        or isinstance(selection, (str, bytes))
    ):
        yield selection
        return
    try:
        items = iter(selection)
    except TypeError:
        yield selection
        return

    # Only ancestors form cycles. Siblings may reuse a collection.
    key = id(selection)
    if key in active:
        raise ValueError("cyclic selection")
    active.add(key)
    for item in items:
        yield from _elements(item, active)
    active.remove(key)


def element_set(selection):
    """Freeze the union of elements and nested selections."""
    return frozenset(
        item
        for element in _elements(selection, set())
        for item in (products(element) if is_model(element) else (element,))
    )


class Setting:
    """Read effective values and manage local declarations."""

    def __init__(self, *types, validate=None, per_element=True):
        self.types = types
        self.per_element = per_element
        self.validate = validate

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        # Specializations never widen their source's scope.
        if not self.per_element and instance.scope is not None:
            return None
        for style in instance._lineage():
            if self.name in style._declared:
                return style._declared[self.name]
        return None

    def __set__(self, instance, value):
        if not isinstance(value, self.types):
            expected = " or ".join(t.__name__ for t in self.types)
            raise TypeError(f"{self.name} expects {expected}")
        if self.validate is not None:
            self.validate(value)
        if not self.per_element and instance.scope is not None:
            raise ValueError(
                f"{self.name} cannot be declared on a restricted Style"
            )
        previous = instance._declared.get(self.name, _MISSING)
        instance._declared[self.name] = value
        if previous is _MISSING or previous != value:
            instance._notify()

    def __delete__(self, instance):
        if self.name in instance._declared:
            del instance._declared[self.name]
            instance._notify()


def _validate_color(value):
    from pygfx import Color

    if not isinstance(value, (str, tuple, Color)):
        raise TypeError("Expected a color string, tuple or Color")
    Color(value)


def _validate_opacity(value):
    if isinstance(value, bool):
        raise TypeError("opacity expects int or float, excluding bool")
    if not 0 <= value <= 1:
        raise ValueError("opacity must be between 0 and 1")


class _Materials(Setting):
    """Capture a single mesh material or a shallow surface palette."""

    def __set__(self, instance, value):
        from pygfx import MeshAbstractMaterial

        if isinstance(value, Mapping):
            palette = dict(value)
            for surface, material in palette.items():
                if not (
                    is_entity(surface) and surface.is_a("IfcSurfaceStyle")
                ):
                    raise TypeError("Expected IfcSurfaceStyle keys")
                if not isinstance(material, MeshAbstractMaterial):
                    raise TypeError("Expected pygfx mesh materials")
            value = MappingProxyType(palette)
        elif not isinstance(value, MeshAbstractMaterial):
            raise TypeError("Expected a mesh material or surface mapping")
        super().__set__(instance, value)


class Style:
    """Declare visual settings or specialize one live style."""

    __slots__ = ("_declared", "_observers", "_scope", "_source")

    visible = Setting(bool)
    opacity = Setting(int, float, validate=_validate_opacity)
    color = Setting(object, validate=_validate_color)
    background = Setting(object, validate=_validate_color, per_element=False)
    materials = _Materials(object, per_element=False)

    def __init__(
        self,
        *,
        visible=_MISSING,
        opacity=_MISSING,
        color=_MISSING,
        background=_MISSING,
        materials=_MISSING,
    ):
        self._declared = {}
        self._source = None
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
        if materials is not _MISSING:
            self.materials = materials

    @classmethod
    def _settings(cls):
        """Yield local and inherited settings, respecting overrides."""
        for base in cls.__mro__:
            if base is object:
                break
            for name, value in vars(base).items():
                if isinstance(value, Setting) and getattr(cls, name) is value:
                    yield name, value

    def __repr__(self):
        """Summarize the effective values and the element scope."""
        values = []
        for name, _ in self._settings():
            value = getattr(self, name)
            if value is not None:
                values.append(f"{name}={value!r}")
        text = f"{type(self).__name__}({', '.join(values)})"
        if self._scope is not None:
            count = len(self._scope)
            noun = "element" if count == 1 else "elements"
            text += f" @ {count} {noun}"
        return text

    @property
    def declared(self):
        """A copy of the local declarations on this style."""
        return dict(self._declared)

    @property
    def source(self):
        """The live style this one specializes, or None."""
        return self._source

    @property
    def scope(self):
        """The frozen element selection, or None."""
        return self._scope

    def __call__(self, **settings):
        """Specialize this live style without widening its scope."""
        # Preserve subclass state and scope without replaying defaults.
        specialized = copy(self)
        if specialized is self or type(specialized) is not type(self):
            raise TypeError("Expected a new instance of the same Style type")
        specialized._declared = {}
        specialized._observers = WeakSet()
        specialized._source = self
        for name, value in settings.items():
            if not isinstance(getattr(type(self), name, None), Setting):
                raise TypeError(f"Unknown setting: {name!r}")
            setattr(specialized, name, value)
        return specialized

    def __matmul__(self, selection):
        """Restrict this style to a frozen selection of elements."""
        scope = element_set(selection)
        if self._scope is not None:
            scope = self._scope & scope
        scoped = self()
        scoped._scope = scope
        return scoped

    def _lineage(self):
        """Yield this style followed by its successive sources."""
        node = self
        while node is not None:
            yield node
            node = node._source

    def _notify(self):
        # Refresh every observer, but report failures only after the
        # fan-out so one broken View does not skip the others.
        errors = []
        for view in tuple(self._observers):
            try:
                view._refresh()
            except Exception as error:  # noqa: BLE001
                errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ExceptionGroup("View updates failed", errors)

    def resolve(self, element=_MISSING):
        """Resolve view-wide declarations, or those for one element."""
        per_element = element is not _MISSING
        if (
            per_element
            and self._scope is not None
            and element not in self._scope
        ):
            return {}
        result = {}
        for name, setting in self._settings():
            if setting.per_element != per_element:
                continue
            value = getattr(self, name)
            if value is not None:
                result[name] = value
        return result


def resolve_sequence(styles, element=_MISSING):
    """Fold an ordered sequence of styles into one resolved mapping."""
    result = {}
    for style in styles:
        result.update(style.resolve(element))
    return result
