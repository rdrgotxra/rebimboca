from collections.abc import Iterator, KeysView, Mapping, ValuesView

# Types that represent a selection of keys, not an individual key.
# The list is explicit on purpose: str is iterable and hashable but is a
# key; range is hashable too, but is not a collection of keys.
# ItemsView is absent: it yields tuples, and a tuple is already a group.
_GROUPS = (
    list,
    tuple,
    set,
    frozenset,
    Iterator,
    KeysView,
    ValuesView,
)


class DirectSpec:
    def __init__(self, default, validate=None):
        self.default = default
        self.validate = validate

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        for source in instance._sources():
            if self.name in source._declared:
                return source._declared[self.name]

        return self.default

    def __set__(self, instance, value):
        if self.validate is not None:
            self.validate(value)

        instance._declared[self.name] = value

    def __delete__(self, instance):
        instance._declared.pop(self.name, None)


class IndexedSpec:
    def __init__(self, default):
        self.default = default

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        return _BoundMap(instance, self)

    def __set__(self, instance, value):
        if not isinstance(value, Mapping):
            raise TypeError(f"{self.name} expects a mapping")

        declared = (
            value._resolved() if isinstance(value, _BoundMap) else dict(value)
        )

        if any(isinstance(key, _GROUPS) for key in declared):
            raise TypeError("Expected individual keys")

        instance._declared[self.name] = declared

    def __delete__(self, instance):
        instance._declared.pop(self.name, None)


class _BoundMap(Mapping):
    def __init__(self, instance, spec):
        self._instance = instance
        self._spec = spec

    def _keys(self, key):
        keys = tuple(key) if isinstance(key, _GROUPS) else (key,)

        if any(isinstance(item, _GROUPS) for item in keys):
            raise TypeError("Expected individual keys, not nested groups")

        for item in keys:
            try:
                hash(item)
            except TypeError:
                raise TypeError(
                    f"{type(item).__name__} is not a valid key: use a hashable "
                    "key or a group (list, tuple, set, frozenset, iterator, "
                    "dict.keys(), dict.values())"
                ) from None

        return keys

    def __getitem__(self, key):
        if isinstance(key, _GROUPS):
            keys = self._keys(key)
            resolved = self._resolved()
            return {item: resolved[item] for item in keys if item in resolved}

        name = self._spec.name

        for source in self._instance._sources():
            declared = source._declared.get(name, {})
            if key in declared:
                return declared[key]

        return self._spec.default[key]

    def __setitem__(self, key, value):
        declared = dict.fromkeys(self._keys(key), value)

        if declared:
            local = self._instance._declared.setdefault(self._spec.name, {})
            local.update(declared)

    def __delitem__(self, key):
        keys = dict.fromkeys(self._keys(key))
        local = self._instance._declared.get(self._spec.name, {})

        for item in keys:
            local.pop(item, None)

    def _resolved(self):
        result = dict(self._spec.default)
        name = self._spec.name

        for source in reversed(list(self._instance._sources())):
            result.update(source._declared.get(name, {}))

        return result

    def __contains__(self, key):
        # A group is a selection, not an individual mapping key.
        if isinstance(key, _GROUPS):
            return False

        return super().__contains__(key)

    def __iter__(self):
        return iter(self._resolved())

    def __len__(self):
        return len(self._resolved())

    def items(self):
        return self._resolved().items()

    def values(self):
        return self._resolved().values()

    def __repr__(self):
        return repr(self._resolved())
