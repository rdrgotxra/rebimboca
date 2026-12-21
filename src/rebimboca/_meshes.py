"""Pack local occurrences relative to a shared viewport origin.

Repeated parts share local vertex and index buffers. A batch
may follow the assigned material or the original surface and effects.
"""

from bisect import bisect_right
from collections import Counter

import numpy as np
import pygfx as gfx


def _center(shapes, materials):
    """Center the visible bounds without merging vertex arrays."""
    low = np.full(3, np.inf)
    high = -low
    bounds = {}
    for part in materials:
        item = shapes[part]
        if item.geometry not in bounds:
            points = item.geometry.positions
            a = points.min(axis=0).astype(float)
            b = points.max(axis=0).astype(float)
            bounds[item.geometry] = (a + b) / 2, (b - a) / 2
        # Transform the local box instead of expanding every instance.
        center, extent = bounds[item.geometry]
        linear = item.transform[:3, :3]
        middle = linear @ center + item.transform[:3, 3]
        radius = np.abs(linear) @ extent
        low = np.minimum(low, middle - radius)
        high = np.maximum(high, middle + radius)
    return (low + high) / 2


def _combine(members, origin):
    """Pack triangles and record the exclusive face end per element."""
    size = sum(len(o.geometry.positions) for o in members.values())
    positions = np.empty((size, 3), dtype=np.float32)
    count = sum(len(o.geometry.indices) for o in members.values())
    indices = np.empty((count, 3), dtype=np.uint32)
    ends = []
    vertex = face = 0
    for occurrence in members.values():
        points = occurrence.geometry.positions
        faces = occurrence.geometry.indices
        positions[vertex : vertex + len(points)] = occurrence.positions(origin)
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


# A 1024 m cell keeps translation rounding below 0.1 mm in float32.
CELL_SIZE = 1024
_HOME = (0, 0, 0)


def _regions(shapes, materials, origin):
    """Keep far-apart placements out of the same float32 buffer."""
    if not materials:
        return {}
    centers = np.array([shapes[p].transform[:3, 3] for p in materials])
    cells = np.rint((centers - origin) / CELL_SIZE)
    if not cells.any():
        return {_HOME: materials}
    regions = {}
    for part, cell in zip(materials, cells, strict=True):
        regions.setdefault(tuple(cell), []).append(part)
    return regions


def _batches(shapes, materials, parts, key):
    """Balance extra draw calls against repeated vertex storage."""
    counts = Counter(shapes[p].geometry for p in parts)
    instances = set()
    for data, count in counts.items():
        saved = (count - 1) * (data.positions.nbytes + data.indices.nbytes)
        # A homogeneous region needs no extra draws. For mixed regions
        # keep small runs together unless they save substantial storage.
        if count > 1 and (len(counts) == 1 or count >= 32 or saved >= 65536):
            instances.add(data)
    batches = {}
    for part in parts:
        item = shapes[part]
        repeated = item.geometry if item.geometry in instances else None
        group = key(part, materials[part]), repeated
        batches.setdefault(group, {})[part] = item
    for (_, repeated), members in batches.items():
        yield repeated, members


class Layout:
    """Instance repeated shapes and batch unique parts by appearance."""

    def __init__(self, key):
        self.key = key
        self.origin = None
        self.group = gfx.Group()
        self._meshes = {}
        self._members = {}
        self._ranges = {}
        self._shared = {}

    def update(self, shapes, materials, *, reframe=False):
        """Repack only when the parts or their triangles change."""
        # Keep the frame stable across selection and appearance changes.
        if materials and (self.origin is None or reframe):
            origin = _center(shapes, materials)
            if not np.array_equal(origin, self.origin):
                self.origin = origin
                self._members.clear()

        regions = _regions(shapes, materials, self.origin)
        # When isolating a remote site, move the presentation back near
        # zero as well. Ordinary style edits keep the existing frame.
        if len(regions) == 1 and _HOME not in regions:
            self.origin = _center(shapes, materials)
            self._members.clear()
            regions = _regions(shapes, materials, self.origin)
            reframe = True

        groups = {}
        for cell, parts in regions.items():
            for repeated, members in _batches(
                shapes, materials, parts, self.key
            ):
                groups[frozenset(members), repeated, cell] = members
        for key in self._meshes.keys() - groups.keys():
            mesh = self._meshes.pop(key)
            self.group.remove(mesh)
            del self._ranges[mesh]

        for key, members in groups.items():
            material = materials[next(iter(members))]
            mesh = self._meshes.get(key)
            previous = self._members.get(key)
            if (
                mesh is not None
                and previous
                and all(previous[p] is item for p, item in members.items())
            ):
                if mesh.material is not material:
                    mesh.material = material
                continue

            _, repeated, cell = key
            offset = np.asarray(cell, dtype=float) * CELL_SIZE
            anchor = self.origin + offset
            if repeated is None:
                geometry, ends = _combine(members, anchor)
                if mesh is None:
                    mesh = gfx.Mesh(geometry, material)
                else:
                    mesh.geometry = geometry
                    mesh.material = material
            else:
                mesh = self._instances(
                    repeated, material, members, mesh, anchor
                )
                ends = None
            mesh.local.position = offset
            self._meshes[key] = mesh
            if mesh.parent is None:
                self.group.add(mesh)
            self._ranges[mesh] = tuple(members), ends
        self._members = groups
        used = {data for _, data, _ in groups}
        for data in self._shared.keys() - used:
            del self._shared[data]
        return reframe

    def _instances(self, data, material, members, mesh, anchor):
        """Reuse one GPU geometry even across different finishes."""
        if data not in self._shared:
            self._shared[data] = gfx.Geometry(
                positions=data.positions, indices=data.indices
            )
        if mesh is None:
            mesh = gfx.InstancedMesh(
                self._shared[data], material, len(members)
            )
        else:
            mesh.material = material
        for index, item in enumerate(members.values()):
            matrix = item.transform.copy()
            matrix[:3, 3] -= anchor
            mesh.set_matrix_at(index, matrix)
        return mesh

    def pick(self, mesh, face_index, instance_index=None):
        """Resolve an instance or a contiguous batch of faces."""
        if mesh not in self._ranges:
            return None
        elements, ends = self._ranges[mesh]
        if ends is None:
            if not 0 <= face_index < mesh.geometry.indices.nitems:
                return None
            if instance_index is None and len(elements) == 1:
                instance_index = 0
            if instance_index is not None and 0 <= instance_index < len(
                elements
            ):
                return elements[instance_index]
        elif 0 <= face_index < ends[-1]:
            return elements[bisect_right(ends, face_index)]
        return None

    def clear(self):
        """Detach meshes and release their resources and face ranges."""
        self.origin = None
        self.group.clear()
        self._meshes.clear()
        self._members.clear()
        self._ranges.clear()
        self._shared.clear()
