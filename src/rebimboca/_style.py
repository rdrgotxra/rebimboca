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
    """Read and edit one local declaration.

    ``scope`` selects where the declaration applies: ``"element"`` for
    per-element settings or ``"view"`` for view-wide ones.
    """

    def __init__(self, rule, scope):
        if scope not in ("element", "view"):
            raise ValueError(f"Expected 'element' or 'view', got {scope!r}")
        self.rule = rule
        self.scope = scope
        self.storage = f"_{scope}"

    def __set_name__(self, owner, name):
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


class Style:
    """Compose live styles in order, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting it. Use resolve() to include inherited values.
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

    visible = Setting(bool, "element")
    selectable = Setting(bool, "element")
    opacity = Setting(_validate.opacity, "element")
    color = Setting(_validate.color, "element")
    background = Setting(_validate.color, "view")
    material = Setting(_validate.material, "element")

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        visible=None,
        selectable=None,
        opacity=None,
        color=None,
        background=None,
        material=None,
    ):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._sources = tuple(
            _validate.contribution(source) for source in sources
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
        styles._add(self)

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

    def resolve(self, element=None):
        """Contribute element properties only inside the selection."""
        return resolve((self,), element)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)


Contribution = Style | Restriction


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


def _applicable(sources, element=None):
    """Yield declared styles and paths, highest priority first."""
    pending = [(source, ()) for source in sources]
    visited = set()
    while pending:
        item, parent = pending.pop()
        path = parent + (item,)
        if isinstance(item, Restriction):
            if element is None or element not in item.selection():
                continue
            style = item.style
        else:
            style = item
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
        for name, value in style._declarations(element).items():
            result.setdefault(name, value)
    return result
