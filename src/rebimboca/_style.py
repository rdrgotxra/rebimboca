"""Declare and resolve view-wide and per-element visual effects."""

from weakref import WeakSet

_MISSING = object()


def _is_single_element(value):
    """Return True when value denotes one element, not a collection.

    Strings and bytes are single elements (not sequences of chars).
    IFC entities are iterable over their attributes, so they must be
    detected as single elements; ifcopenshell is imported lazily so
    the library works without IFC installed.
    """
    if isinstance(value, (str, bytes)):
        return True
    try:
        from ifcopenshell import entity_instance
    except ImportError:
        return False
    return isinstance(value, entity_instance)


def selection_set(selection):
    """Normalize a selection into a frozen set of elements.

    Shared by `Style @ selection` and `View.source`/`exclude`: both
    accept None (nothing), a single element (str/bytes, IFC entity or
    any non-iterable), or an iterable of elements. The result is a
    snapshot: mutating the input later does not change the selection.
    """
    if selection is None:
        elements = ()
    elif isinstance(selection, Style):
        raise TypeError("selection expects elements, not Styles")
    elif _is_single_element(selection):
        elements = (selection,)
    else:
        try:
            elements = iter(selection)
        except TypeError:
            elements = (selection,)
    return frozenset(elements)


class Setting:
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
        # Reads return the effective value (walking the lineage is the
        # Style's responsibility, not the descriptor's).
        return instance._effective_setting(self.name)

    def __set__(self, instance, value):
        # Validate before storing so a failure leaves the previous
        # declaration untouched.
        if not isinstance(value, self.types):
            expected = " or ".join(t.__name__ for t in self.types)
            raise TypeError(f"{self.name} expects {expected}")
        if self.validate is not None:
            self.validate(value)
        # View-wide settings carry a global context, so they cannot be
        # restricted to a subset of elements.
        if not self.per_element and instance._scope is not None:
            raise ValueError(
                f"{self.name} cannot be declared on a restricted Style"
            )
        previous = instance._declared.get(self.name, _MISSING)
        instance._declared[self.name] = value
        # Notify only when the stored value actually changes.
        if previous is _MISSING or previous != value:
            instance._notify()

    def __delete__(self, instance):
        # Deletion removes only the local declaration, revealing the
        # source's contribution again (if any).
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
    """Declare visual settings or specialize one live style."""

    __slots__ = ("_declared", "_observers", "_scope", "_source")

    visible = Setting(bool)
    opacity = Setting(int, float, validate=_validate_opacity)
    background = Setting(
        object, validate=_validate_background, per_element=False
    )

    def __init__(
        self, *, visible=_MISSING, opacity=_MISSING, background=_MISSING
    ):
        self._declared = {}
        self._source = None
        self._scope = None
        self._observers = WeakSet()
        if visible is not _MISSING:
            self.visible = visible
        if opacity is not _MISSING:
            self.opacity = opacity
        if background is not _MISSING:
            self.background = background

    @classmethod
    def _settings(cls):
        """Yield each (name, setting) declared on this style class."""
        for name, value in vars(cls).items():
            if isinstance(value, Setting):
                yield name, value

    def _lineage_for_setting(self, name):
        """Yield the lineage nodes that can declare `name`.

        Per-element settings flow through the whole chain. View-wide
        settings stop at the first restricted node, which drops the
        global context of its source.
        """
        setting = getattr(type(self), name)
        for node in self._lineage():
            if not setting.per_element and node._scope is not None:
                return
            yield node

    def _effective_setting(self, name):
        """Return the first declared value for `name` in the lineage."""
        for node in self._lineage_for_setting(name):
            if name in node._declared:
                return node._declared[name]
        return None

    def __repr__(self):
        """Summarize the effective values and the element scope."""
        values = []
        for name, _ in self._settings():
            value = self._effective_setting(name)
            if value is not None:
                values.append(f"{name}={value!r}")
        text = f"Style({', '.join(values)})"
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
        specialized = Style()
        specialized._source = self
        specialized._scope = self._scope
        for name, value in settings.items():
            if not isinstance(getattr(Style, name, None), Setting):
                raise TypeError(f"Unknown setting: {name!r}")
            setattr(specialized, name, value)
        return specialized

    def __matmul__(self, selection):
        """Restrict this style to a frozen selection of elements."""
        scope = selection_set(selection)
        # Successive restrictions narrow the scope by intersection.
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
        # A restricted style only contributes for elements in scope.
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
            value = self._effective_setting(name)
            if value is not None:
                result[name] = value
        return result


def resolve_sequence(styles, element=_MISSING):
    """Fold an ordered sequence of styles into one resolved mapping."""
    result = {}
    for style in styles:
        result.update(style.resolve(element))
    return result
