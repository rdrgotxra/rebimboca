"""Tessellate IFC and compare three organizations of its triangles."""

from math import isfinite

import ifcopenshell.geom
import numpy as np
import pygfx as gfx
from pygfx.utils import normals_from_vertices


def _appearance(style, source, surface_ids):
    step_id = style.instance_id()
    if step_id > 0 and step_id not in surface_ids:
        surface_ids[step_id] = source.by_id(step_id).is_a("IfcSurfaceStyle")

    color = style.get_color()
    channels = (color.r(), color.g(), color.b())
    if not all(isfinite(value) for value in channels):
        channels = (0.8, 0.8, 0.8)
    alpha = 1 - style.transparency if style.has_transparency() else 1.0
    alpha = alpha if isfinite(alpha) else 1.0
    rgba = tuple(min(1.0, max(0.0, value)) for value in (*channels, alpha))
    return step_id if surface_ids.get(step_id) else None, rgba


def _triangles(shape, source, styles, surface_ids):
    geometry = shape.geometry
    indices = np.frombuffer(geometry.faces_buffer, np.int32).reshape(-1, 3)
    if not len(indices):
        return None
    positions = np.frombuffer(geometry.verts_buffer, np.float64).reshape(-1, 3)
    positions = positions.astype(np.float32)
    normals = np.frombuffer(geometry.normals_buffer, np.float64)
    normals = normals.reshape(-1, 3).astype(np.float32)
    if len(normals) != len(positions):
        normals = normals_from_vertices(positions, indices)

    item_ids = np.frombuffer(geometry.item_ids_buffer, np.int32)
    if not len(item_ids):
        item_ids = np.zeros(len(indices), np.int32)
    material_ids = np.frombuffer(geometry.material_ids_buffer, np.int32)
    if not len(material_ids):
        material_ids = np.full(len(indices), -1, np.int32)
    if len(material_ids) != len(indices) or len(item_ids) != len(indices):
        raise ValueError(
            f"Incomplete face metadata for IFC element {shape.id}"
        )

    # Material indices are local to the current shape's table.
    keys = (
        _appearance(style, source, surface_ids) for style in geometry.materials
    )
    lookup = np.array(
        [*(styles.setdefault(key, len(styles)) for key in keys), -1],
        dtype=np.int32,
    )
    return positions, normals, indices, item_ids, lookup[material_ids]


def extract(source, *, threads=1):
    """Extract triangles and source-local face metadata."""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    # Keep tessellated normals and the discontinuities at sharp edges.
    settings.set("weld-vertices", False)
    # Let the view supply its own material for faces without IFC styles.
    settings.set("apply-default-materials", False)
    # Opening shapes are cuts already applied to the host geometry.
    iterator = ifcopenshell.geom.iterate(
        settings, source, threads, exclude=["IfcOpeningElement"]
    )
    styles = {}
    surface_ids = {}
    parts = []
    for shape in iterator:
        part = _triangles(shape, source, styles, surface_ids)
        if part is not None:
            parts.append((shape.id, part))

    parts.sort(key=lambda item: item[0])
    fields = {
        "positions": [],
        "normals": [],
        "indices": [],
        "element_ids": [],
        "item_ids": [],
        "style_ids": [],
    }
    vertex_offset = 0
    for element_id, (positions, normals, indices, items, materials) in parts:
        fields["positions"].append(positions)
        fields["normals"].append(normals)
        fields["indices"].append(indices.astype(np.uint32) + vertex_offset)
        fields["element_ids"].append(
            np.full(len(indices), element_id, dtype=np.int32)
        )
        fields["item_ids"].append(items)
        fields["style_ids"].append(materials)
        vertex_offset += len(positions)
        if vertex_offset > 2**32:
            raise OverflowError("IFC geometry exceeds 32-bit vertex indices")

    # Iterator order can differ when using multiple threads.
    order = sorted(styles, key=lambda key: (key[0] or 0, key[1]))
    if not parts:
        return {
            "positions": np.empty((0, 3), np.float32),
            "normals": np.empty((0, 3), np.float32),
            "indices": np.empty((0, 3), np.uint32),
            "element_ids": np.empty(0, np.int32),
            "item_ids": np.empty(0, np.int32),
            "style_ids": np.empty(0, np.int32),
            "styles": (),
        }
    data = {name: np.concatenate(values) for name, values in fields.items()}
    remap = np.empty(len(styles) + 1, np.int32)
    remap[-1] = -1
    for style_id, key in enumerate(order):
        remap[styles[key]] = style_id
    data["style_ids"] = remap[data["style_ids"]]
    data["styles"] = tuple(order)
    return data


def _make_geometry(data, faces):
    indices = data["indices"][faces]
    positions = data["positions"]
    normals = data["normals"]
    if isinstance(faces, slice):
        positions = positions.copy()
        normals = normals.copy()
        indices = indices.copy()
    else:
        # Compact each partition to the vertices it actually references.
        vertices, indices = np.unique(indices, return_inverse=True)
        positions = positions[vertices]
        normals = normals[vertices]
        indices = indices.astype(np.uint32).reshape(-1, 3)
    geometry = gfx.Geometry(
        positions=positions,
        normals=normals,
        indices=indices,
    )
    elements = data["element_ids"][faces]
    starts = np.r_[0, np.flatnonzero(elements[1:] != elements[:-1]) + 1]
    metadata = {
        "element_ids": elements[starts],
        "face_offsets": np.r_[starts, len(indices)],
        "styles": data["styles"],
    }
    for name in ("item_ids", "style_ids"):
        metadata[name] = data[name][faces]
        if isinstance(faces, slice):
            metadata[name] = metadata[name].copy()
    if not isinstance(faces, slice):
        metadata["face_ids"] = faces.astype(np.uint32)
    geometry._rebimboca = metadata
    return geometry


def organize(data, layout):
    """Build native geometries from one set of triangles."""
    if layout not in ("aggregate", "style", "element"):
        raise ValueError(f"Unknown IFC geometry layout: {layout!r}")
    if not len(data["indices"]):
        return ()
    if layout == "aggregate":
        return (_make_geometry(data, slice(None)),)

    keys = data[f"{layout}_ids"]
    faces = np.argsort(keys, kind="stable")
    sorted_keys = keys[faces]
    boundaries = np.flatnonzero(sorted_keys[1:] != sorted_keys[:-1]) + 1
    return tuple(
        _make_geometry(data, group) for group in np.split(faces, boundaries)
    )


def convert(source, layout="aggregate"):
    """Extract a source and organize it into reusable geometries."""
    return organize(extract(source), layout)
