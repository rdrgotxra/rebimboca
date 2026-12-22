"""Discover live definitions without owning them."""

from weakref import WeakValueDictionary


class _Inventory:
    """Iterate in creation order. Only unique names can be looked up."""

    def __init__(self, *, items=None, namespace=None):
        self._items = WeakValueDictionary() if items is None else items
        self._namespace = namespace

    def _in_console(self, namespace):
        return _Inventory(items=self._items, namespace=namespace)

    def _add(self, item):
        self._items[id(item)] = item

    def __iter__(self):
        return self._items.values()

    def __len__(self):
        return len(self._items)

    def __getitem__(self, name):
        if not isinstance(name, str):
            raise TypeError("Expected a name")
        matches = [item for item in self if item.name == name]
        if not matches:
            raise KeyError(name)
        if len(matches) > 1:
            raise ValueError(
                f"Ambiguous name {name!r}: {len(matches)} matches"
            )
        return matches[0]

    def __repr__(self):
        from ._inspect import listing

        return listing(self, self._namespace)


styles = _Inventory()
views = _Inventory()


def users(obj):
    """Find views using an input without running queries."""
    from ._ifc import is_model
    from ._selection import _ElementSet, inputs, query_groups
    from ._style import Restriction, Style, contributions

    if isinstance(obj, Restriction):
        return {v for v in views if obj in contributions(v._layers())}
    if isinstance(obj, Style):
        return {v for v in views if obj in v._dependencies.styles}
    if isinstance(obj, _ElementSet) or callable(obj):
        groups = {obj} if isinstance(obj, _ElementSet) else query_groups(obj)
        return {
            v
            for v in views
            if obj is v.selection
            or not groups.isdisjoint(
                inputs(v._source, v._exclude, *v._dependencies.selections)
            )
        }
    if is_model(obj):
        return {
            v
            for v in views
            if obj in v._geometry.files
            or any(obj in group._files for group in inputs(v._source))
        }
    raise TypeError(
        "Expected a Style, restriction, Selection, query or IFC file"
    )
