"""Share CPU triangles across views of the same open IFC file."""

from weakref import WeakValueDictionary

from . import _ifc

_stores = WeakValueDictionary()


class GeometryStore:
    """Keep one file's requested shapes, including negative results."""

    def __init__(self):
        self.shapes = {}
        self.pool = {}

    def prepare(self, elements):
        missing = elements - self.shapes.keys()
        if missing:
            shapes = _ifc.triangulate(missing, pool=self.pool)
            self.shapes.update((e, shapes.get(e)) for e in missing)


def invalidate(models):
    """Clear selected stores or all live stores."""
    if models is None:
        models = tuple(_stores)
    for model in models:
        store = _stores.get(model)
        if store is not None:
            store.shapes.clear()
            store.pool.clear()


class GeometrySource:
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
                store = GeometryStore()
                _stores[model] = store
            self.files[model] = store, elements

    def only(self, models, exclude):
        """Check if the invalidation covers all included products."""
        return all(
            file in models or elements <= exclude
            for file, (_, elements) in self.files.items()
        )

    def shapes(self, exclude=frozenset()):
        """Request only missing elements in the current content."""
        result = {}
        for store, elements in self.files.values():
            included = elements - exclude
            store.prepare(included)
            result.update((e, store.shapes[e]) for e in included)
        return result
