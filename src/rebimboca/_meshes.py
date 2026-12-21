"""Pack world-space triangles relative to a shared viewport origin.

Each part owns a stable pair of position and triangle arrays. A batch
may follow the assigned material or the original surface and effects.
"""

from bisect import bisect_right

import numpy as np
import pygfx as gfx


def _center(shapes, materials):
    """Center the visible bounds without merging vertex arrays."""
    low = np.full(3, np.inf)
    high = -low
    for part in materials:
        points, _ = shapes[part]
        low = np.minimum(low, points.min(axis=0))
        high = np.maximum(high, points.max(axis=0))
    return (low + high) / 2


def _combine(members, origin):
    """Pack triangles and record the exclusive face end per element."""
    size = sum(len(points) for points, _ in members.values())
    positions = np.empty((size, 3), dtype=np.float32)
    count = sum(len(faces) for _, faces in members.values())
    indices = np.empty((count, 3), dtype=np.uint32)
    ends = []
    vertex = face = 0
    for points, faces in members.values():
        # Subtract in float64 before rounding to the GPU buffer format.
        local = positions[vertex : vertex + len(points)]
        np.subtract(points, origin, out=local, dtype=np.float64)
        end = face + len(faces)
        np.add(faces, vertex, out=indices[face:end])
        ends.append(end)
        vertex += len(points)
        face = end
    return gfx.Geometry(positions=positions, indices=indices), ends


def by_material(part, material):
    """Combine all parts using the same graphical material."""
    return material


def by_surface(part, material):
    """Keep source surfaces separate even under a uniform material."""
    return part[1], material


class Layout:
    """Pack elements of each visible appearance into one mesh."""

    def __init__(self, key):
        self.key = key
        self.origin = None
        self.group = gfx.Group()
        self._meshes = {}
        self._members = {}
        self._ranges = {}

    def update(self, shapes, materials, *, reframe=False):
        """Repack only when the parts or their triangles change."""
        # Keep the frame stable across selection and appearance changes.
        if materials and (self.origin is None or reframe):
            origin = _center(shapes, materials)
            if not np.array_equal(origin, self.origin):
                self.origin = origin
                self._members.clear()

        batches = {}
        for part, material in materials.items():
            key = self.key(part, material)
            batches.setdefault(key, {})[part] = shapes[part]

        # The material determines which parts belong together. The
        # parts alone identify a batch across changes of material.
        groups = {frozenset(parts): parts for parts in batches.values()}
        for key in self._meshes.keys() - groups.keys():
            mesh = self._meshes.pop(key)
            self.group.remove(mesh)
            del self._ranges[mesh]

        for key, members in groups.items():
            material = materials[next(iter(members))]
            mesh = self._meshes.get(key)
            if mesh is None:
                geometry, ends = _combine(members, self.origin)
                mesh = gfx.Mesh(geometry, material)
                self._meshes[key] = mesh
                self.group.add(mesh)
            else:
                if mesh.material is not material:
                    mesh.material = material
                previous = self._members.get(key)
                if previous and all(
                    previous[p] is shape for p, shape in members.items()
                ):
                    continue
                mesh.geometry, ends = _combine(members, self.origin)
            self._ranges[mesh] = tuple(members), ends
        self._members = groups

    def pick(self, mesh, face_index):
        """Locate a triangle in its element's contiguous face range."""
        if mesh not in self._ranges:
            return None
        elements, ends = self._ranges[mesh]
        if 0 <= face_index < ends[-1]:
            return elements[bisect_right(ends, face_index)]
        return None

    def clear(self):
        """Detach meshes and release their resources and face ranges."""
        self.origin = None
        self.group.clear()
        self._meshes.clear()
        self._members.clear()
        self._ranges.clear()
