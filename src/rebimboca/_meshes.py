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
    has_normals = all(
        item.geometry.normals is not None for item in members.values()
    )
    normals = np.empty((size, 3), dtype=np.float32) if has_normals else None
    count = sum(len(o.geometry.indices) for o in members.values())
    indices = np.empty((count, 3), dtype=np.uint32)
    ends = []
    vertex = face = 0
    for occurrence in members.values():
        points = occurrence.geometry.positions
        faces = occurrence.geometry.indices
        positions[vertex : vertex + len(points)] = occurrence.positions(origin)
        if normals is not None:
            normals[vertex : vertex + len(points)] = occurrence.normals()
        end = face + len(faces)
        np.add(faces, vertex, out=indices[face:end])
        ends.append(end)
        vertex += len(points)
        face = end
    buffers = {"positions": positions, "indices": indices}
    if normals is not None:
        buffers["normals"] = normals
    return gfx.Geometry(**buffers), ends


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
        size = data.positions.nbytes + data.indices.nbytes
        if data.normals is not None:
            size += data.normals.nbytes
        # A homogeneous region needs no extra draws. For mixed regions
        # keep small runs together unless they save substantial storage.
        saved = (count - 1) * size
        if count > 1 and (len(counts) == 1 or count >= 32 or saved >= 65536):
            instances.add(data)
    return instances


def _batches(parts, region, key):
    """Balance extra draw calls against repeated vertex storage."""
    instances = _instanced_geometries(parts, region)
    batches = {}
    for part in region:
        entry = parts[part]
        item = entry.occurrence
        repeated = item.geometry if item.geometry in instances else None
        group = (
            key(part, entry.material),
            repeated,
            entry.cast_shadow,
            entry.receive_shadow,
        )
        if group not in batches:
            batches[group] = _Group(
                entry.material, {}, entry.cast_shadow, entry.receive_shadow
            )
        batches[group].members[part] = item
    for (_, repeated, _, _), batch in batches.items():
        yield repeated, batch


class _Group(NamedTuple):
    material: gfx.MeshAbstractMaterial
    members: dict
    cast_shadow: bool
    receive_shadow: bool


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
        self.pick_group = gfx.Group()
        self._batches = {}
        self._ranges = {}
        self._shared = {}
        self._proxies = {}
        self._pick_materials = {}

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
            self._drop_proxy(mesh)
            self.group.remove(mesh)
            del self._ranges[mesh]

        for key, (material, members, cast, receive) in groups.items():
            batch = self._batches.get(key)
            mesh = batch.mesh if batch else None
            if batch and not moved and batch.members == members:
                if mesh.material is not material:
                    mesh.material = material
                mesh.cast_shadow = cast
                mesh.receive_shadow = receive
                self._sync_proxy(mesh, material)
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
            mesh.local.position = offset
            mesh.cast_shadow = cast
            mesh.receive_shadow = receive
            self._batches[key] = _Batch(mesh, members)
            if mesh.parent is None:
                self.group.add(mesh)
            self._ranges[mesh] = tuple(members), ends
            self._sync_proxy(mesh, material)
        used = {key.geometry for key in groups}
        for data in self._shared.keys() - used:
            del self._shared[data]

    def _instances(self, data, material, members, mesh, anchor):
        """Reuse one GPU geometry even across different finishes."""
        if data not in self._shared:
            buffers = {
                "positions": data.positions,
                "indices": data.indices,
            }
            if data.normals is not None:
                buffers["normals"] = data.normals
            self._shared[data] = gfx.Geometry(**buffers)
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

    def _proxy_material(self, material):
        """Return an invisible depth-writing material for picking."""
        side = getattr(material, "side", "both")
        planes = tuple(getattr(material, "clipping_planes", ()))
        mode = getattr(material, "clipping_mode", "ANY")
        wire = material.wireframe
        width = material.wireframe_thickness if wire else 1
        key = (side, planes, mode, wire, width)
        proxy = self._pick_materials.get(key)
        if proxy is None:
            # Zero-opacity blending leaves color unchanged while depth
            # and pick buffers resolve the nearest selectable surface.
            proxy = gfx.MeshBasicMaterial(
                color="black",
                opacity=0,
                alpha_mode="blend",
                depth_write=True,
                pick_write=True,
                side=side,
                wireframe=wire,
                wireframe_thickness=width,
                clipping_planes=planes,
                clipping_mode=mode,
            )
            self._pick_materials[key] = proxy
        return proxy

    def _drop_proxy(self, mesh):
        proxy = self._proxies.pop(mesh, None)
        if proxy is not None:
            self.pick_group.remove(proxy)
            self._ranges.pop(proxy, None)

    def _sync_proxy(self, mesh, material):
        """Mirror selectable geometry that lacks depth writes."""
        if not (material.pick_write and not material.depth_write):
            self._drop_proxy(mesh)
            return
        proxy_material = self._proxy_material(material)
        ranges = self._ranges[mesh]
        proxy = self._proxies.get(mesh)
        if isinstance(mesh, gfx.InstancedMesh):
            count = len(mesh.instance_buffer.data)
            if (
                proxy is None
                or not isinstance(proxy, gfx.InstancedMesh)
                or proxy.geometry is not mesh.geometry
                or len(proxy.instance_buffer.data) != count
            ):
                self._drop_proxy(mesh)
                proxy = gfx.InstancedMesh(mesh.geometry, proxy_material, count)
                self._proxies[mesh] = proxy
                self.pick_group.add(proxy)
            elif proxy.material is not proxy_material:
                proxy.material = proxy_material
            proxy.local.position = mesh.local.position
            source = mesh.instance_buffer.data["matrix"]
            target = proxy.instance_buffer.data["matrix"]
            if not np.array_equal(target, source):
                target[:] = source
                proxy.instance_buffer.update_full()
        else:
            if (
                proxy is None
                or isinstance(proxy, gfx.InstancedMesh)
                or proxy.geometry is not mesh.geometry
            ):
                self._drop_proxy(mesh)
                proxy = gfx.Mesh(mesh.geometry, proxy_material)
                self._proxies[mesh] = proxy
                self.pick_group.add(proxy)
            elif proxy.material is not proxy_material:
                proxy.material = proxy_material
            proxy.local.position = mesh.local.position
        self._ranges[proxy] = ranges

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
        self.pick_group.clear()
        self._batches.clear()
        self._ranges.clear()
        self._shared.clear()
        self._proxies.clear()
        self._pick_materials.clear()
