"""Share CPU triangles across views of the same open IFC file."""

from weakref import WeakValueDictionary

from . import _ifc

_stores = WeakValueDictionary()


class _Store:
    """Keep one file's requested shapes, including negative results."""

    def __init__(self):
        self.shapes = {}

    def prepare(self, elements):
        missing = elements - self.shapes.keys()
        if missing:
            shapes = _ifc.triangulate(missing)
            self.shapes.update((e, shapes.get(e)) for e in missing)


def invalidate(model):
    """Forget even negative results without forcing a presentation."""
    store = _stores.get(model)
    if store is not None:
        store.shapes.clear()


class Geometry:
    """Bind a source to shared stores without requesting triangles."""

    def __init__(self, source):
        groups = {}
        for element in source:
            if _ifc.is_entity(element):
                groups.setdefault(element.file, set()).add(element)

        self.files = {}
        for model, elements in groups.items():
            store = _stores.get(model)
            if store is None:
                store = _Store()
                _stores[model] = store
            self.files[model] = store, elements

    def shapes(self, exclude=frozenset()):
        """Request only missing elements in the current content."""
        result = {}
        for store, elements in self.files.values():
            included = elements - exclude
            store.prepare(included)
            result.update((e, store.shapes[e]) for e in included)
        return result
