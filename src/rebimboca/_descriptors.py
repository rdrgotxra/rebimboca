from collections.abc import Iterator, KeysView, Mapping, ValuesView

# Types that represent a selection of keys, not an individual key.
# The list is explicit on purpose: str is iterable and hashable but is a
# key; range is hashable too, but is not a collection of keys.
# ItemsView is absent: it yields tuples, and a tuple is already a group.
_KEY_GROUP_TYPES = (
    list,
    tuple,
    set,
    frozenset,
    Iterator,
    KeysView,
    ValuesView,
)


class DirectSetting:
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


class IndexedSetting:
    def __init__(self, default):
        self.default = default

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        return _BoundMapping(instance, self)

    def __set__(self, instance, value):
        if not isinstance(value, Mapping):
            raise TypeError(f"{self.name} expects a mapping")

        if isinstance(value, _BoundMapping):
            declared = value._resolve()
        else:
            declared = dict(value)
        if any(isinstance(key, _KEY_GROUP_TYPES) for key in declared):
            raise TypeError("Expected individual keys")

        instance._declared[self.name] = declared

    def __delete__(self, instance):
        instance._declared.pop(self.name, None)


class DependencyLink:
    """A reference to another object that also registers the dependent.

    `scene.style = style` stores the style and adds the scene to
    `style._dependents`; replacing or clearing the reference removes it.
    """

    def __init__(self, target_type=None):
        self.target_type = target_type

    def __set_name__(self, owner, name):
        self.name = name
        if self.target_type is None:
            self.target_type = owner

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        return instance.__dict__.get(self.name)

    def __set__(self, instance, value):
        if value is not None and not isinstance(value, self.target_type):
            raise TypeError(
                f"{self.name} expects {self.target_type.__name__} or None"
            )

        previous = instance.__dict__.get(self.name)
        if previous is value:
            return

        # Walk the chain from the new value: reaching instance means a cycle.
        link = value
        while link is not None:
            if link is instance:
                raise ValueError(f"{self.name} would create a cycle")
            link = link.__dict__.get(self.name)

        if previous is not None:
            previous._dependents.discard(instance)

        instance.__dict__[self.name] = value
        if value is not None:
            value._dependents.add(instance)

    def __delete__(self, instance):
        self.__set__(instance, None)


class _BoundMapping(Mapping):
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

        for source in self._instance._sources():
            declared = source._declared.get(name, {})
            if key in declared:
                return declared[key]

        return self._setting.default[key]

    def __setitem__(self, key, value):
        declared = dict.fromkeys(self._keys(key), value)
        if declared:
            local = self._instance._declared.setdefault(self._setting.name, {})
            local.update(declared)

    def __delitem__(self, key):
        keys = dict.fromkeys(self._keys(key))
        local = self._instance._declared.get(self._setting.name, {})

        for item in keys:
            local.pop(item, None)

    def _resolve(self):
        result = dict(self._setting.default)
        name = self._setting.name

        for source in reversed(list(self._instance._sources())):
            result.update(source._declared.get(name, {}))

        return result

    def __contains__(self, key):
        # A group is a selection, not an individual mapping key.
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
