"""Select IFC products and tessellate them in world coordinates."""

import sys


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
            meshes[selected[shape.id]] = (
                vertices.reshape(-1, 3).astype(np.float32),
                faces.reshape(-1, 3).astype(np.uint32),
            )
    return meshes
