from collections.abc import Collection


class RegistryView(Collection):
    """A read-only view of a live collection."""

    def __init__(self, registry, *, name):
        self._registry = registry
        self._name = name

    def __contains__(self, item):
        return any(candidate is item for candidate in self)

    def __iter__(self):
        return iter(self._registry)

    def __len__(self):
        return len(self._registry)

    def __repr__(self):
        return f"<{self._name} {list(self)!r}>"
