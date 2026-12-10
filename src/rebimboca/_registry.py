"""Provide read-only views of independent object registries."""

from collections.abc import Collection


class RegistryView(Collection):
    """Expose a read-only view without copying the collection.

    Membership uses identity, not equality. Iteration and order are
    determined by the underlying collection.
    """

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
