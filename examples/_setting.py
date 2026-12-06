from collections.abc import Mapping
from types import MappingProxyType


class Setting:
    def __init__(self, default):
        self.default = default

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self

        return self._resolve(instance)

    def __set__(self, instance, value):
        instance._set(self.name, value)

    def __delete__(self, instance):
        instance._delete(self.name)

    def _resolve(self, instance):
        raise NotImplementedError


class ReplaceSetting(Setting):
    def _resolve(self, instance):
        for layer in instance._layers():
            if self.name in layer:
                return layer[self.name]

        return self.default


class MergeSetting(Setting):
    def __set__(self, instance, value):
        if not isinstance(value, Mapping):
            raise TypeError(f"Expected a mapping for {self.name!r}.")

        super().__set__(instance, dict(value))

    def _resolve(self, instance):
        result = dict(self.default)

        for layer in reversed(list(instance._layers())):
            if self.name in layer:
                result.update(layer[self.name])

        return MappingProxyType(result)
