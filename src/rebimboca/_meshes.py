"""Pack local occurrences relative to a shared viewport origin.

Repeated parts share local vertex and index buffers. A batch
may follow the assigned material or the original surface and effects.
"""

from bisect import bisect_right
from collections import Counter
from typing import NamedTuple

import numpy as np
import pygfx as gfx

from ._geometry import Triangulation


def bounds(parts):
    """Return the low and high corners of the visible bounds."""
    low = np.full(3, np.inf)
    high = -low
    local = {}
    for part in parts.values():
        item = part.occurrence
        if item.geometry not in local:
            points = item.geometry.positions
            a = points.min(axis=0).astype(float)
            b = points.max(axis=0).astype(float)
            local[item.geometry] = (a + b) / 2, (b - a) / 2
        # Transform the local box instead of expanding every instance.
        center, extent = local[item.geometry]
        linear = item.transform[:3, :3]
        middle = linear @ center + item.transform[:3, 3]
        radius = np.abs(linear) @ extent
        low = np.minimum(low, middle - radius)
        high = np.maximum(high, middle + radius)
    return low, high


def _center(parts):
    """Center the visible bounds without merging vertex arrays."""
    low, high = bounds(parts)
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


def _regions(parts, origin):
    """Keep far-apart placements out of the same float32 buffer."""
    if not parts:
        return {}
    centers = np.array([p.occurrence.transform[:3, 3] for p in parts.values()])
    cells = np.rint((centers - origin) / CELL_SIZE)
    if not cells.any():
        return {_HOME: list(parts)}
    regions = {}
    for part, cell in zip(parts, cells, strict=True):
        regions.setdefault(tuple(cell), []).append(part)
    return regions


def _instanced_geometries(parts, region):
    """Choose repeated geometries worth sharing as instances."""
    counts = Counter(parts[p].occurrence.geometry for p in region)
    instances = set()
    for data, count in counts.items():
        saved = (count - 1) * (data.positions.nbytes + data.indices.nbytes)
        # A homogeneous region needs no extra draws. For mixed regions
        # keep small runs together unless they save substantial storage.
        if count > 1 and (len(counts) == 1 or count >= 32 or saved >= 65536):
            instances.add(data)
    return instances


def _needs_depth_order(material):
    """Return whether a material writes picks without depth writes."""
    return bool(material.pick_write and not material.depth_write)


def _batches(parts, region, key):
    """Balance extra draw calls against repeated vertex storage."""
    instances = _instanced_geometries(parts, region)
    batches = {}
    for part in region:
        item = parts[part].occurrence
        material = parts[part].material
        if _needs_depth_order(material):
            # Separate each element so depth can order its picking draw.
            group = (key(part, material), part[0]), None
        else:
            repeated = item.geometry if item.geometry in instances else None
            group = key(part, material), repeated
        if group not in batches:
            batches[group] = _Group(material, {})
        batches[group].members[part] = item
    for (_, repeated), batch in batches.items():
        yield repeated, batch


class _Group(NamedTuple):
    material: gfx.MeshAbstractMaterial
    members: dict


class GroupKey(NamedTuple):
    """Stable identity across material changes and input reordering."""

    members: frozenset
    geometry: Triangulation | None
    cell: tuple


def plan(parts, origin, key):
    """Partition visible parts without allocating graphics resources."""
    groups = {}
    for cell, region in _regions(parts, origin).items():
        for geometry, batch in _batches(parts, region, key):
            groups[GroupKey(frozenset(batch.members), geometry, cell)] = batch
    return groups


class _Batch(NamedTuple):
    mesh: gfx.Mesh
    members: dict


class Layout:
    """Instance repeated shapes and batch unique parts by appearance."""

    def __init__(self, key):
        self.key = key
        self.origin = None
        self.group = gfx.Group()
        self._batches = {}
        self._ranges = {}
        self._shared = {}
        self._centers = {}

    def update(self, parts, *, reframe=False):
        """Reconcile the plan with the meshes already on screen."""
        moved = False
        if parts and (self.origin is None or reframe):
            origin = _center(parts)
            moved = not np.array_equal(origin, self.origin)
            self.origin = origin

        groups = plan(parts, self.origin, self.key)
        for key in self._batches.keys() - groups.keys():
            mesh = self._batches.pop(key).mesh
            self.group.remove(mesh)
            del self._ranges[mesh]
            self._centers.pop(mesh, None)

        for key, (material, members) in groups.items():
            batch = self._batches.get(key)
            mesh = batch.mesh if batch else None
            if batch and not moved and batch.members == members:
                if mesh.material is not material:
                    mesh.material = material
                self._sync_center(mesh, material)
                continue

            repeated = key.geometry
            offset = np.asarray(key.cell, dtype=float) * CELL_SIZE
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
            self._centers.pop(mesh, None)
            mesh.local.position = offset
            self._batches[key] = _Batch(mesh, members)
            if mesh.parent is None:
                self.group.add(mesh)
            self._ranges[mesh] = tuple(members), ends
            self._sync_center(mesh, material)
        used = {key.geometry for key in groups}
        for data in self._shared.keys() - used:
            del self._shared[data]

    def _sync_center(self, mesh, material):
        """Cache the mesh center when picking needs depth ordering."""
        if not _needs_depth_order(material):
            self._centers.pop(mesh, None)
            return
        points = mesh.geometry.positions.data
        if len(points):
            center = (points.min(axis=0) + points.max(axis=0)) / 2
            self._centers[mesh] = center + mesh.local.position
        else:
            self._centers.pop(mesh, None)

    def center(self, mesh):
        """Return the mesh center in layout coordinates, if tracked."""
        return self._centers.get(mesh)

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
        if mesh not in self._ranges or face_index is None:
            return None
        keys, ends = self._ranges[mesh]
        if ends is None:
            if not 0 <= face_index < mesh.geometry.indices.nitems:
                return None
            if instance_index is None and len(keys) == 1:
                instance_index = 0
            if instance_index is not None and 0 <= instance_index < len(keys):
                return keys[instance_index]
        elif 0 <= face_index < ends[-1]:
            return keys[bisect_right(ends, face_index)]
        return None

    def clear(self):
        """Detach meshes and release their resources and face ranges."""
        self.origin = None
        self.group.clear()
        self._batches.clear()
        self._ranges.clear()
        self._shared.clear()
        self._centers.clear()
