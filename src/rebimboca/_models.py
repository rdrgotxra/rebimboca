from collections.abc import ValuesView
from weakref import WeakValueDictionary

from ._registry import RegistryView


class _ModelValues(ValuesView):
    def __iter__(self):
        # A weak value may disappear between key iteration and lookup.
        return self._mapping.values()


# Equal IFC proxies can have independent lifetimes.
_models = WeakValueDictionary()
models = RegistryView(_ModelValues(_models), name="models")


def _register_model(model):
    _models[id(model)] = model
