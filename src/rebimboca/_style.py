"""Declare and resolve view-wide and per-element visual effects."""

from weakref import WeakSet

_MISSING = object()


class DirectEffect:
    """Store a validated local declaration on a Style."""

    def __init__(self, *types, validate=None, per_element=True):
        self.types = types
        self.per_element = per_element
        self.validate = validate

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return instance._declared.get(self.name)

    def __set__(self, instance, value):
        if not isinstance(value, self.types):
            expected = " or ".join(t.__name__ for t in self.types)
            raise TypeError(f"{self.name} expects {expected}")
        if self.validate is not None:
            self.validate(value)
        if not self.per_element and instance._scope is not None:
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


def _validate_background(value):
    from pygfx import Color

    if not isinstance(value, (str, tuple, Color)):
        raise TypeError("background expects a color string, tuple or Color")
    Color(value)


def _validate_opacity(value):
    if isinstance(value, bool):
        raise TypeError("opacity expects int or float, excluding bool")
    if not 0 <= value <= 1:
        raise ValueError("opacity must be between 0 and 1")


class Style:
    """Compose live visual definitions and restrict where they apply."""

    __slots__ = ("_declared", "_observers", "_scope", "_sources")

    visible = DirectEffect(bool)
    opacity = DirectEffect(int, float, validate=_validate_opacity)
    background = DirectEffect(
        object, validate=_validate_background, per_element=False
    )

    def __init__(
        self, *, visible=_MISSING, opacity=_MISSING, background=_MISSING
    ):
        self._declared = {}
        self._sources = ()
        self._scope = None
        self._observers = WeakSet()
        if visible is not _MISSING:
            self.visible = visible
        if opacity is not _MISSING:
            self.opacity = opacity
        if background is not _MISSING:
            self.background = background

    def __or__(self, other):
        """Overlay two live styles in a new, unrestricted style."""
        if not isinstance(other, Style):
            return NotImplemented
        combined = Style()
        combined._sources = (self, other)
        return combined

    def __call__(self, **settings):
        """Specialize this live style without widening its scope."""
        specialized = Style()
        specialized._sources = (self,)
        specialized._scope = self._scope
        for name, value in settings.items():
            if not isinstance(getattr(Style, name, None), DirectEffect):
                raise TypeError(f"Unknown setting: {name!r}")
            setattr(specialized, name, value)
        return specialized

    def __matmul__(self, selection):
        """Restrict this style to an element or a snapshot of elements.

        Strings and bytes are individual elements. Other iterables
        supply elements. Wrap an iterable key in a list to target it.
        """
        if isinstance(selection, (str, bytes)):
            elements = (selection,)
        else:
            try:
                elements = iter(selection)
            except TypeError:
                elements = (selection,)

        scope = frozenset(elements)
        if self._scope is not None:
            scope = self._scope & scope

        scoped = self()
        scoped._scope = scope
        return scoped

    def _nodes(self):
        """Find distinct dependencies, not ordered occurrences."""
        nodes = set()
        pending = [self]
        while pending:
            node = pending.pop()
            if node not in nodes:
                nodes.add(node)
                pending.extend(node._sources)
        return nodes

    def _subscribe(self, view):
        for node in self._nodes():
            node._observers.add(view)

    def _unsubscribe(self, view):
        for node in self._nodes():
            node._observers.discard(view)

    def _notify(self):
        errors = []
        for view in tuple(self._observers):
            try:
                view._refresh()
            except Exception as error:  # noqa: BLE001 - report after fan-out
                errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ExceptionGroup("View updates failed", errors)

    def resolve(self, element=_MISSING):
        """Resolve view-wide declarations, or those for one element."""
        per_element = element is not _MISSING
        result = {}

        def visit(node):
            if node._scope is not None and (
                not per_element or element not in node._scope
            ):
                return
            for source in node._sources:
                visit(source)
            result.update(node._declared)

        visit(self)
        return {
            name: value
            for name, value in result.items()
            if getattr(type(self), name).per_element == per_element
        }
