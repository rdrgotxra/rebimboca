"""Compare two mesh layouts that share the same vertex buffers.

In `poetry run rebimboca`:
    >>> from examples.aggregate_geometry import make_scenes
    >>> uniform, split = make_scenes()
    >>> uniform.show()
    >>> split.show()
"""

import numpy as np
import pygfx as gfx

import rebimboca as bim


def aggregate():
    """Return an aggregate and two face subsets with shared vertices."""
    cylinder = gfx.cylinder_geometry()
    box = gfx.box_geometry()
    positions = np.concatenate(
        (cylinder.positions.data - (0, 1, 0), box.positions.data + (0, 1, 0)),
        dtype=np.float32,
    )
    normals = np.concatenate((cylinder.normals.data, box.normals.data))
    left = cylinder.indices.data
    right = box.indices.data + len(cylinder.positions.data)
    face_source = np.repeat(
        np.arange(2, dtype=np.uint32), [len(left), len(right)]
    )
    base = gfx.Geometry(
        positions=positions,
        normals=normals,
        indices=np.concatenate((left, right)),
        face_source=face_source,
    )
    parts = tuple(
        gfx.Geometry(
            positions=base.positions,
            normals=base.normals,
            indices=base.indices.data[face_source == source],
        )
        for source in range(2)
    )
    return base, parts


def make_scenes():
    """Build one uniform scene and one scene with two materials."""
    base, parts = aggregate()
    uniform = bim.Scene(base, title="Aggregate")
    split = bim.Scene(*parts, title="Two materials")
    split.material[parts[0]] = gfx.MeshPhongMaterial(color="#708ba0")
    split.material[parts[1]] = gfx.MeshPhongMaterial(color="#d97757")
    return uniform, split
