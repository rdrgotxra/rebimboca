"""Resolve declarative settings and maintain dependency links."""

from collections.abc import Iterator, KeysView, Mapping, ValuesView

# Use explicit group types so iterable IFC files can be individual keys.
_KEY_GROUP_TYPES = (
    list,
    tuple,
    set,
    frozenset,
    Iterator,
    KeysView,
    ValuesView,
)


def _validate_type(value, *types, name):
    if not isinstance(value, types):
        expected = " or ".join(t.__name__ for t in types)
        raise TypeError(
            f"{name} expects {expected}, got {type(value).__name__}"
        )


class Setting:
    """Validate declarations and notify the owner after each change.

    Owners store local values; reads consult the configured sources.
    Deletion removes the local override rather than changing a source.
    """

    def __init__(
        self, value_type, *, default, validate=None, inherit=True, apply=None
    ):
        self.value_type = (
            value_type if isinstance(value_type, tuple) else (value_type,)
        )
        self.default = default
        self.validate = validate
        self.inherit = inherit
        if apply is not None and not callable(apply):
            raise TypeError("apply must be callable")
        self.apply = apply

        if not self.value_type or not all(
            isinstance(t, type) for t in self.value_type
        ):
            raise TypeError("Expected a type or a non-empty tuple of types")

    def __set_name__(self, owner, name):
        self.name = name
        self.default = self._prepare(self.default)

    def _validate(self, value):
        _validate_type(value, *self.value_type, name=self.name)

        if self.validate is not None:
            self.validate(value)

    def _prepare(self, value):
        """Validate and normalize a value before storing it."""
        self._validate(value)
        return value

    def _sources(self, instance):
        if self.inherit:
            return instance._sources()
        return (instance,)

    def _declare(self, instance, value):
        instance._declared[self.name] = value
        instance._on_change(self.name)

    def __set__(self, instance, value):
        self._declare(instance, self._prepare(value))

    def __delete__(self, instance):
        if self.name in instance._declared:
            del instance._declared[self.name]
            instance._on_change(self.name)


_MISSING = object()


class DirectSetting(Setting):
    """Resolve one value from the first source that declares it.

    Supply a static default or a factory that receives the instance.
    The factory runs only when no declaration applies.
    """

    def __init__(
        self,
        value_type,
        *,
        default=_MISSING,
        default_factory=None,
        validate=None,
        inherit=True,
        apply=None,
    ):
        if (default is _MISSING) == (default_factory is None):
            raise TypeError("Expected either default or default_factory")
        if default_factory is not None and not callable(default_factory):
            raise TypeError("default_factory must be callable")
        super().__init__(
            value_type,
            default=default,
            validate=validate,
            inherit=inherit,
            apply=apply,
        )
        self.default_factory = default_factory

    def __set_name__(self, owner, name):
        if self.default_factory is None:
            super().__set_name__(owner, name)
        else:
            self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        for source in self._sources(instance):
            if self.name in source._declared:
                return source._declared[self.name]

        if self.default_factory is not None:
            return self._prepare(self.default_factory(instance))
        return self.default


class IndexedSetting(Setting):
    """Resolve a mapping independently for each key.

    Whole-map assignment shallow-copies and replaces local declarations;
    keys missing locally remain eligible for inheritance.
    """

    def __init__(
        self,
        value_type,
        *,
        default=None,
        validate=None,
        inherit=True,
        apply=None,
    ):
        super().__init__(
            value_type,
            default={} if default is None else default,
            validate=validate,
            inherit=inherit,
            apply=apply,
        )

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        return _BoundMapping(instance, self)

    def _prepare(self, value):
        _validate_type(value, Mapping, name=self.name)

        if isinstance(value, _BoundMapping):
            declared = value._resolve()
        else:
            declared = dict(value)

        if any(isinstance(key, _KEY_GROUP_TYPES) for key in declared):
            raise TypeError("Expected individual keys")

        for item in declared.values():
            self._validate(item)

        return declared


class DependencyLink:
    """Maintain a strong link and a weak reverse dependency.

    Reject cycles across all link names before changing either side.
    """

    def __init__(self, value_type=None):
        self.value_type = value_type

    def __set_name__(self, owner, name):
        self.name = name
        if self.value_type is None:
            self.value_type = owner

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        return instance._dependencies.get(self.name)

    def __set__(self, instance, value):
        _validate_type(value, self.value_type, type(None), name=self.name)

        dependencies = instance._dependencies
        previous = dependencies.get(self.name)

        if previous is value:
            return

        if value is not None:
            self._check_cycle(instance, value)
            dependencies[self.name] = value
            value._dependents.add(instance)
        else:
            dependencies.pop(self.name, None)

        # Another named link can still point to the same source.
        if previous is not None and not any(
            v is previous for v in dependencies.values()
        ):
            previous._dependents.discard(instance)

        instance._on_change(self.name)

    def __delete__(self, instance):
        self.__set__(instance, None)

    def _check_cycle(self, instance, value):
        pending = [value]
        visited = set()

        while pending:
            source = pending.pop()

            if source is instance:
                raise ValueError(f"{self.name} would create a cycle")

            if id(source) in visited:
                continue

            visited.add(id(source))
            pending.extend(source._dependencies.values())


class _BoundMapping(Mapping):
    """Bind resolved reads and local writes to one instance.

    Group reads omit missing keys. Group edits notify at most once.
    """

    def __init__(self, instance, setting):
        self._instance = instance
        self._setting = setting

    def _keys(self, key):
        keys = tuple(key) if isinstance(key, _KEY_GROUP_TYPES) else (key,)

        if any(isinstance(item, _KEY_GROUP_TYPES) for item in keys):
            raise TypeError("Expected individual keys, not nested groups")

        for item in keys:
            try:
                hash(item)
            except TypeError:
                raise TypeError(
                    f"{type(item).__name__} is not a valid key: "
                    "use a hashable key or a group (list, tuple, set, "
                    "frozenset, iterator, dict.keys(), dict.values())"
                ) from None

        return keys

    def __getitem__(self, key):
        if isinstance(key, _KEY_GROUP_TYPES):
            keys = self._keys(key)
            resolved = self._resolve()
            return {item: resolved[item] for item in keys if item in resolved}

        name = self._setting.name

        for source in self._setting._sources(self._instance):
            declared = source._declared.get(name, {})
            if key in declared:
                return declared[key]

        return self._setting.default[key]

    def __setitem__(self, key, value):
        keys = self._keys(key)

        if not keys:
            return

        self._setting._validate(value)

        name = self._setting.name
        local = self._instance._declared.setdefault(name, {})
        for item in keys:
            local.pop(item, None)
            local[item] = value
        self._instance._on_change(name, keys)

    def __delitem__(self, key):
        keys = self._keys(key)
        name = self._setting.name
        local = self._instance._declared.get(name, {})
        missing = object()
        removed = tuple(
            item for item in keys if local.pop(item, missing) is not missing
        )
        if removed:
            self._instance._on_change(name, removed)

    def _layers(self):
        """Yield layers in ascending priority, each in write order."""
        setting = self._setting
        yield setting.default
        for source in reversed(list(setting._sources(self._instance))):
            yield source._declared.get(setting.name, {})

    def _resolve(self):
        result = {}
        for layer in self._layers():
            for key, value in layer.items():
                result.pop(key, None)
                result[key] = value
        return result

    def __contains__(self, key):
        if isinstance(key, _KEY_GROUP_TYPES):
            return False

        return super().__contains__(key)

    def __iter__(self):
        return iter(self._resolve())

    def __len__(self):
        return len(self._resolve())

    def items(self):
        return self._resolve().items()

    def values(self):
        return self._resolve().values()

    def __repr__(self):
        return repr(self._resolve())
