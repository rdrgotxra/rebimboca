"""Register model sources and resolve geometry for rendering."""

from collections.abc import ValuesView
from itertools import count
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
_converters = {}
_converted = {}


def _register_model(model):
    _models[id(model)] = model


def _validate_models(models):
    for model in models:
        if _converter(model) is None:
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


def _converter(model):
    for source_type in type(model).__mro__:
        if source_type in _converters:
            return _converters[source_type]
    ifc = modules.get("ifcopenshell")
    if ifc is not None and isinstance(model, ifc.file):
        return _convert_ifc
    return None


def _convert_ifc(model):
    from ._ifc_importer import convert

    return convert(model)


def get_geometries(model):
    """Resolve ordered reusable geometry for one source."""
    from pygfx import Geometry

    if isinstance(model, Geometry):
        return (model,)

    convert = _converter(model)
    if convert is None:
        raise TypeError(f"No converter for {type(model).__name__}")

    key = id(model)
    cached = _converted.get(key)
    if cached and cached[0]() is model and cached[1] is convert:
        return cached[2]

    geometries = tuple(convert(model))
    for geometry in geometries:
        if not isinstance(geometry, Geometry):
            raise TypeError("A converter must return pygfx Geometry objects")
        _validate_triangles(geometry)

    def discard(reference):
        entry = _converted.get(key)
        if entry and entry[0] is reference:
            del _converted[key]

    _converted[key] = ref(model, discard), convert, geometries
    return geometries


def material_rules(source, layers):
    """Translate declarations to keys usable by graphics."""
    ifc = modules.get("ifcopenshell")
    is_ifc = ifc is not None and isinstance(source, ifc.file)
    rules = {}
    elements = {}
    styles = {}
    order = count()
    for layer in layers:
        for key, material in layer.items():
            candidate = (next(order), material)
            if key is source or (
                is_ifc and isinstance(key, ifc.file) and key == source
            ):
                rules[None] = candidate
            elif is_ifc and isinstance(key, ifc.entity_instance):
                if key.file == source:
                    target = (
                        styles if key.is_a("IfcSurfaceStyle") else elements
                    )
                    target[key.id()] = candidate
            else:
                rules[id(key)] = candidate
    return rules, elements, styles
