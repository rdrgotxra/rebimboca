"""Select IFC products and tessellate them in world coordinates."""

import sys
from typing import NamedTuple


class Shape(NamedTuple):
    """Whole product and stable triangle subsets by source surface."""

    positions: object
    indices: object
    parts: dict


def _shape(model, geometry, positions, indices):
    import numpy as np

    # Indices into materials are local to this triangulation.
    surfaces = []
    for style in geometry.materials:
        key = style.instance_id()
        surface = model.by_id(key) if key > 0 else None
        if surface is not None and not surface.is_a("IfcSurfaceStyle"):
            surface = None
        surfaces.append(surface)
    ids = np.asarray(geometry.material_ids)
    if not ids.size:
        return Shape(positions, indices, {None: (positions, indices)})
    groups = {}
    for i in np.unique(ids):
        surface = surfaces[i] if 0 <= i < len(surfaces) else None
        groups.setdefault(surface, []).append(i)
    if len(groups) == 1:
        parts = {next(iter(groups)): (positions, indices)}
    else:
        parts = {}
        for surface, slots in groups.items():
            faces = indices[np.isin(ids, slots)]
            used, local = np.unique(faces.ravel(), return_inverse=True)
            parts[surface] = (
                positions[used],
                local.reshape(-1, 3).astype(np.uint32),
            )
    return Shape(positions, indices, parts)


def appearance(surface):
    """Read IFC shading color and convert transparency to opacity."""
    if surface is not None:
        for style in surface.Styles:
            if style.is_a("IfcSurfaceStyleShading"):
                c = style.SurfaceColour
                alpha = 1 - (getattr(style, "Transparency", None) or 0)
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


def products(model):
    """Yield surface candidates except spaces and opening volumes."""
    for product in model.by_type("IfcProduct"):
        if product.is_a("IfcSpace") or product.is_a("IfcOpeningElement"):
            continue
        shape = product.Representation
        if shape is None:
            continue
        # Grids and annotations may also carry a three-dimensional body.
        if any(
            rep.RepresentationType not in ("GeometricCurveSet", "Annotation2D")
            for rep in shape.Representations or ()
        ):
            yield product


def triangulate(elements):
    """Map selected IFC products to vertices in metres and triangles."""
    # STEP identifiers are unique only within their own file.
    groups = {}
    for element in elements:
        if not is_entity(element) or not element.is_a("IfcProduct"):
            continue
        # IfcOpenShell 0.9 workers may stall reading a null GlobalId.
        shape = element.Representation
        if element.GlobalId and shape is not None and shape.Representations:
            groups.setdefault(element.file, {})[element.id()] = element
    if not groups:
        return {}

    import numpy as np
    from ifcopenshell import geom

    settings = geom.settings()
    settings.set("use-world-coords", True)
    # Keep sharp edges when the renderer derives normals from vertices.
    settings.set("weld-vertices", False)
    meshes = {}
    for model, selected in groups.items():
        shapes = geom.iterator(
            settings, model, num_threads=2, include=list(selected.values())
        )
        for shape in shapes:
            geometry = shape.geometry
            faces = np.frombuffer(geometry.faces_buffer, np.int32)
            if not faces.size:
                continue
            vertices = np.frombuffer(geometry.verts_buffer, np.float64)
            meshes[selected[shape.id]] = _shape(
                model,
                geometry,
                vertices.reshape(-1, 3).astype(np.float32),
                faces.reshape(-1, 3).astype(np.uint32),
            )
    return meshes
