"""Select IFC products and share local triangulations per open file."""

import os
import sys
from hashlib import sha256
from weakref import WeakValueDictionary


def selector_value(target, path, cache):
    """Parse each path once per frame using IfcOpenShell's grammar."""
    from ifcopenshell.util import selector

    # The split parser and evaluator are internal to IfcOpenShell 0.9.
    key = selector, path
    if key not in cache:
        try:
            grammar = selector.get_element_grammar
            transform = selector.GetElementTransformer
            evaluate = selector._get_element_value
        except AttributeError:
            return selector.get_element_value(target, path)
        cache[key] = evaluate, transform().transform(grammar.parse(path))
    evaluate, keys = cache[key]
    return evaluate(target, keys)


def _surface_parts(model, geometry, positions, indices, normals):
    """Split one triangulation by IFC surface style."""
    import numpy as np

    # Material indices are local to this triangulation.
    surfaces = []
    for style in geometry.materials:
        key = style.instance_id()
        surface = model.by_id(key) if key > 0 else None
        if surface is not None and not surface.is_a("IfcSurfaceStyle"):
            surface = None
        surfaces.append(surface)
    ids = np.asarray(geometry.material_ids)
    if not ids.size:
        return {None: (positions, indices, normals)}
    groups = {}
    for i in np.unique(ids):
        surface = surfaces[i] if 0 <= i < len(surfaces) else None
        groups.setdefault(surface, []).append(i)
    if len(groups) == 1:
        parts = {next(iter(groups)): (positions, indices, normals)}
    else:
        parts = {}
        for surface, slots in groups.items():
            faces = indices[np.isin(ids, slots)]
            used, local = np.unique(faces.ravel(), return_inverse=True)
            parts[surface] = (
                positions[used],
                local.reshape(-1, 3).astype(np.uint32),
                None if normals is None else normals[used],
            )
    return parts


def surface_appearance(surface):
    """Read IFC shading color and convert transparency to opacity."""
    if surface is not None:
        for style in surface.Styles or ():
            if style.is_a("IfcSurfaceStyleShading"):
                c = style.SurfaceColour
                if c is None:
                    continue
                transparency = getattr(style, "Transparency", None) or 0
                alpha = max(0.0, min(1.0, 1 - transparency))
                return (c.Red, c.Green, c.Blue), alpha
    return "#c1c9d2", 1.0


def is_model(value):
    """Recognize an open file without importing IfcOpenShell."""
    ifc = sys.modules.get("ifcopenshell")
    return isinstance(value, getattr(ifc, "file", ()))


def is_entity(value):
    """Recognize an IFC entity without iterating over its attributes."""
    ifc = sys.modules.get("ifcopenshell")
    return isinstance(value, getattr(ifc, "entity_instance", ()))


def surface_name(value):
    """Read the name of a visual surface style only."""
    if is_entity(value) and value.is_a("IfcSurfaceStyle"):
        return value.Name
    return None


def aliases(element, strings):
    """Match IFC identifiers, classes, types and materials."""
    if not strings or not is_entity(element) or not element.is_a("IfcProduct"):
        return ()
    from ifcopenshell.util.element import get_materials, get_type

    found = {
        key
        for key in strings
        if key.lower().startswith("ifc") and element.is_a(key)
    }
    if found == strings:
        return found
    for item in (element, get_type(element), *get_materials(element)):
        if item is not None:
            found.update(
                (
                    f"#{item.id()}",
                    str(item.id()),
                    getattr(item, "GlobalId", None),
                    getattr(item, "Name", None)
                    if item is not element
                    else None,
                    getattr(item, "Tag", None),
                )
            )
    return found & strings


def products(model):
    """Yield surface candidates except spaces and opening volumes."""
    for product in model.by_type("IfcProduct"):
        if product.is_a("IfcSpace") or product.is_a("IfcOpeningElement"):
            continue
        representation = product.Representation
        if representation is None:
            continue
        # Grids and annotations may also carry a three-dimensional body.
        if any(
            rep.RepresentationType not in ("GeometricCurveSet", "Annotation2D")
            for rep in representation.Representations or ()
        ):
            yield product


def triangulate(model, elements, *, pool=None, progress=None):
    """Map products of one model to surface parts in metres."""
    # STEP identifiers are unique only within their own file.
    selected = {}
    for element in elements:
        if not is_entity(element) or not element.is_a("IfcProduct"):
            continue
        if element.file != model:
            raise ValueError("Expected products from one IFC model")
        # IfcOpenShell 0.9 workers may stall reading a null GlobalId.
        representation = element.Representation
        if (
            element.GlobalId
            and representation is not None
            and representation.Representations
        ):
            selected[element.id()] = element
    if not selected:
        return {}

    import numpy as np
    from ifcopenshell import geom
    from ifcopenshell.util.shape import get_shape_matrix

    from ._geometry import Occurrence, share

    if pool is None:
        pool = {}
    settings = geom.settings()
    settings.set("use-world-coords", False)
    # Keep sharp edges when the renderer derives normals from vertices.
    settings.set("weld-vertices", False)
    shapes = {}
    workers = min(len(selected), 6, os.process_cpu_count() or 2)
    items = geom.iterator(
        settings, model, num_threads=workers, include=list(selected.values())
    )
    for index, item in enumerate(items, 1):
        if progress is not None:
            progress(index, len(selected))
        geometry = item.geometry
        faces = np.frombuffer(geometry.faces_buffer, np.int32)
        if not faces.size:
            continue
        vertices = np.frombuffer(geometry.verts_buffer, np.float64)
        points = vertices.reshape(-1, 3)
        buffer = getattr(geometry, "normals_buffer", b"") or b""
        normal_values = np.frombuffer(buffer, np.float64)
        normals = None
        if len(normal_values) == len(vertices):
            normals = normal_values.reshape(-1, 3).astype(np.float32)
        matrix = get_shape_matrix(item).copy()
        # Some exporters bake large offsets into local vertices.
        # Recenter so float32 coordinates stay precise.
        center = (points.min(axis=0) + points.max(axis=0)) / 2
        matrix[:3, 3] += matrix[:3, :3] @ center
        parts = _surface_parts(
            model,
            geometry,
            (points - center).astype(np.float32),
            faces.reshape(-1, 3).astype(np.uint32),
            normals,
        )
        shapes[selected[item.id]] = {
            surface: Occurrence(share(pool, *buffers), matrix)
            for surface, buffers in parts.items()
        }
    return shapes


_stores = WeakValueDictionary()


def _revision(model):
    """Include direct edits outside IfcOpenShell transactions."""
    try:
        return sha256(model.to_string().encode()).digest()
    except RuntimeError, ValueError, TypeError, AttributeError:
        # A file without a reliable snapshot must always rebuild.
        return None


class GeometryStore:
    """Keep one file's requested shapes, including negative results."""

    def __init__(self):
        self.shapes = {}
        self.pool = {}
        self._revision = None

    def prepare(self, model, elements, progress=None):
        missing = elements - self.shapes.keys()
        if missing:
            revision = _revision(model)
            shapes = triangulate(
                model, missing, pool=self.pool, progress=progress
            )
            # A second view may request new parts after an unannounced
            # edit. Never certify old and new shapes as one revision.
            if not self.shapes:
                self._revision = revision
            elif revision != self._revision:
                self._revision = None
            self.shapes.update((e, shapes.get(e)) for e in missing)

    def invalidate(self, model):
        """Reuse triangles only when the full in-memory IFC matches."""
        if self._revision is not None and _revision(model) == self._revision:
            return
        self._revision = None
        self.shapes.clear()
        self.pool.clear()


def invalidate(models):
    """Check the stores of the specified open files."""
    for model in models:
        store = _stores.get(model)
        if store is not None:
            store.invalidate(model)


class GeometrySource:
    """Bind a source to shared stores without requesting triangles."""

    def __init__(self, source):
        groups = {}
        for element in source:
            if is_entity(element):
                groups.setdefault(element.file, set()).add(element)

        self.files = {}
        for model, elements in groups.items():
            store = _stores.get(model)
            if store is None:
                store = GeometryStore()
                _stores[model] = store
            self.files[model] = store, elements

    def all_included_in(self, models):
        """Return whether every source element is from models."""
        return all(file in models for file in self.files)

    def shapes(self, requested=None, *, progress=None):
        """Return requested shapes, preparing only missing elements."""
        result = {}
        for model, (store, elements) in self.files.items():
            included = elements if requested is None else elements & requested
            store.prepare(model, included, progress)
            result.update((e, store.shapes[e]) for e in included)
        return result
