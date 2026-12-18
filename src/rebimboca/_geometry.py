"""Share CPU triangles across views of the same open IFC file."""

from collections import ChainMap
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


class Geometry:
    """Retain file stores and index just the shapes in one source."""

    def __init__(self, source, registry=_stores):
        groups = {}
        for element in source:
            if _ifc.is_entity(element):
                groups.setdefault(element.file, set()).add(element)

        self.stores = {}
        self.shapes = {}
        for model, elements in groups.items():
            store = registry.get(model)
            if store is None:
                store = _Store()
                registry[model] = store
            store.prepare(elements)
            self.stores[model] = store
            # Preserve the original packing order for a full file.
            # Copy the index since another view may grow the store.
            if len(elements) == len(store.shapes):
                self.shapes.update(store.shapes)
            else:
                self.shapes.update((e, store.shapes[e]) for e in elements)


def rebuild(model, sources):
    """Tessellate the union once before replacing any view's index."""
    elements = {
        e
        for source in sources.values()
        for e in source
        if _ifc.is_entity(e) and e.file == model
    }
    store = _Store()
    store.prepare(elements)
    # Keep the old registry intact until every index is ready.
    staged = ChainMap({model: store}, _stores)
    result = {key: Geometry(source, staged) for key, source in sources.items()}
    _stores[model] = store
    return result
