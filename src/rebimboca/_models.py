"""Register model sources and resolve geometry for rendering."""

from collections.abc import ValuesView
from sys import modules
from weakref import WeakValueDictionary, ref

from ._registry import RegistryView


class _ModelValues(ValuesView):
    def __iter__(self):
        # A weak value may disappear between key iteration and lookup.
        return self._mapping.values()


# Key by identity: equal IFC proxies can have independent lifetimes.
_models = WeakValueDictionary()
models = RegistryView(_ModelValues(_models), name="models")


def _register_model(model):
    _models[id(model)] = model


def _validate_models(models):
    # An IFC file already implies that its package was imported.
    ifc = modules.get("ifcopenshell")
    for model in models:
        if ifc is None or not isinstance(model, ifc.file):
            import pygfx as gfx

            if not isinstance(model, gfx.Geometry):
                raise TypeError(
                    "models expects ifcopenshell.file or pygfx.Geometry, "
                    f"got {type(model).__name__}"
                )
            _validate_triangles(model)
        ref(model)


def _validate_triangles(geometry):
    from pygfx import Buffer

    for name, formats in (
        ("positions", {"3xf4"}),
        ("indices", {"3xi4", "3xu4"}),
    ):
        buffer = getattr(geometry, name, None)
        if (
            not isinstance(buffer, Buffer)
            or buffer.view is None
            or not buffer.nitems
            or buffer.format not in formats
            or buffer.view.shape != (buffer.nitems, 3)
        ):
            raise ValueError(f"Expected nonempty Nx3 triangle {name}")

    indices = geometry.indices.view
    if indices.min() < 0 or indices.max() >= geometry.positions.nitems:
        raise ValueError("Triangle indices are out of bounds")

    normals = getattr(geometry, "normals", None)
    if normals is not None and (
        not isinstance(normals, Buffer)
        or normals.view is None
        or normals.format != "3xf4"
        or normals.view.shape != geometry.positions.view.shape
    ):
        raise ValueError("Expected one float32 normal per position")


def get_geometry(model):
    """Return native geometry without copying its buffers."""
    from pygfx import Geometry

    if isinstance(model, Geometry):
        return model
    raise NotImplementedError("IFC geometry is not supported yet")
