"""Register geometry models shared by every View."""

from weakref import WeakSet

import numpy as np

from ._style import _notify_observers


def _vertices(array, label):
    array = np.ascontiguousarray(array, dtype=np.float32)
    if array.ndim != 2 or array.shape[1] != 3:
        raise ValueError(f"{label} expects shape (N, 3)")
    return array


class Model:
    """Source-agnostic triangle mesh with one element per triangle.

    A converter (IFC, point cloud, drawing, ...) produces this object
    and the graphics layer consumes it. It carries geometry plus the
    mapping from each triangle to its element: the contract that lets
    a Style select geometry by element.
    """

    __slots__ = ("element_ids", "indices", "normals", "positions")

    def __init__(self, positions, indices, element_ids, normals=None):
        self.positions = _vertices(positions, "positions")
        self.indices = np.ascontiguousarray(indices, dtype=np.uint32)
        if self.indices.ndim != 2 or self.indices.shape[1] != 3:
            raise ValueError("indices expects shape (T, 3)")
        self.element_ids = np.ascontiguousarray(element_ids, dtype=np.int32)
        if self.element_ids.shape != (len(self.indices),):
            raise ValueError("element_ids expects shape (T,)")
        if len(self.indices) and self.indices.max() >= len(self.positions):
            raise ValueError("triangle indices are out of bounds")
        if normals is not None:
            normals = _vertices(normals, "normals")
            if len(normals) != len(self.positions):
                raise ValueError("normals expects one per position")
        self.normals = normals

    def __repr__(self):
        elements = len(np.unique(self.element_ids))
        return (
            f"Model({len(self.indices)} triangles, "
            f"{len(self.positions)} vertices, {elements} elements)"
        )


class Models:
    """Strong registry of geometry models shared by every View."""

    def __init__(self):
        self._items = {}
        self._observers = WeakSet()

    def add(self, *models):
        """Register models by identity."""
        for model in models:
            if not isinstance(model, Model):
                raise TypeError(
                    f"models expects Model, got {type(model).__name__}"
                )
            self._items[id(model)] = model
        if models:
            self._notify()

    def remove(self, *models):
        """Unregister models by identity."""
        for model in models:
            if self._items.get(id(model)) is not model:
                raise KeyError("model is not registered")
            del self._items[id(model)]
        if models:
            self._notify()

    def clear(self):
        """Unregister every model."""
        if self._items:
            self._items.clear()
            self._notify()

    def __iter__(self):
        return iter(tuple(self._items.values()))

    def __len__(self):
        return len(self._items)

    def __contains__(self, model):
        return self._items.get(id(model)) is model

    def __repr__(self):
        count = len(self._items)
        noun = "model" if count == 1 else "models"
        return f"Models({count} {noun})"

    def _notify(self):
        _notify_observers(self._observers)


models = Models()
