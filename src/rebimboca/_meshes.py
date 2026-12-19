"""Reconcile visible world-space triangles with native pygfx meshes.

Each part owns a stable pair of position and triangle arrays. A batch
may follow the assigned material or the original surface and effects.
"""

from bisect import bisect_right
from typing import NamedTuple

import numpy as np
import pygfx as gfx


class Finish(NamedTuple):
    """Separate a stable surface group from its current material."""

    group: tuple
    material: gfx.MeshAbstractMaterial


def _material(appearance):
    if isinstance(appearance, Finish):
        return appearance.material
    color, opacity = appearance
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        flat_shading=True,
        side="both",
        pick_write=True,
    )


class Individual:
    """Keep one mesh per visible element and share equal materials."""

    def __init__(self):
        self.group = gfx.Group()
        self._meshes = {}
        self._elements = {}
        self._shapes = {}
        self._materials = {}

    def update(self, shapes, appearances):
        """Reuse each mesh while its element remains visible."""
        for element in self._meshes.keys() - appearances.keys():
            mesh = self._meshes.pop(element)
            self.group.remove(mesh)
            del self._elements[mesh]
            del self._shapes[element]

        self._materials = {
            key: self._materials.get(key) or _material(key)
            for key in set(appearances.values())
        }
        for element, appearance in appearances.items():
            shape = shapes[element]
            material = self._materials[appearance]
            mesh = self._meshes.get(element)
            if mesh is None:
                mesh = gfx.Mesh()
                self._meshes[element] = mesh
                self._elements[mesh] = element
                self.group.add(mesh)
            if self._shapes.get(element) is not shape:
                positions, indices = shape
                mesh.geometry = gfx.Geometry(
                    positions=positions, indices=indices
                )
                self._shapes[element] = shape
            if mesh.material is not material:
                mesh.material = material

    def pick(self, mesh, face_index):
        """Identify an element from a current mesh and triangle."""
        if (
            mesh in self._elements
            and 0 <= face_index < mesh.geometry.indices.nitems
        ):
            return self._elements[mesh]
        return None

    def clear(self):
        """Detach meshes and release references to their resources."""
        self.group.clear()
        self._meshes.clear()
        self._elements.clear()
        self._shapes.clear()
        self._materials.clear()


def _combine(members):
    """Pack triangles and record the exclusive face end per element."""
    positions = np.concatenate([points for points, _ in members.values()])
    count = sum(len(faces) for _, faces in members.values())
    indices = np.empty((count, 3), dtype=np.uint32)
    ends = []
    vertex = face = 0
    for points, faces in members.values():
        end = face + len(faces)
        np.add(faces, vertex, out=indices[face:end])
        ends.append(end)
        vertex += len(points)
        face = end
    return gfx.Geometry(positions=positions, indices=indices), ends


class Batched:
    """Pack elements of each visible appearance into one mesh."""

    def __init__(self):
        self.group = gfx.Group()
        self._meshes = {}
        self._members = {}
        self._ranges = {}

    def _key(self, appearance):
        if isinstance(appearance, Finish):
            return appearance.material
        return appearance

    def update(self, shapes, appearances):
        """Rebuild only batches with changed membership or shapes."""
        batches = {}
        finishes = {}
        for element, appearance in appearances.items():
            key = self._key(appearance)
            batches.setdefault(key, {})[element] = shapes[element]
            finishes[key] = appearance

        for appearance in self._meshes.keys() - batches.keys():
            mesh = self._meshes.pop(appearance)
            self.group.remove(mesh)
            del self._ranges[mesh]

        for appearance, members in batches.items():
            mesh = self._meshes.get(appearance)
            finish = finishes[appearance]
            if (
                mesh is not None
                and isinstance(finish, Finish)
                and mesh.material is not finish.material
            ):
                mesh.material = finish.material
            previous = self._members.get(appearance, {})
            # Shape identity avoids comparing the arrays themselves.
            if len(previous) == len(members) and all(
                previous.get(key) is shape for key, shape in members.items()
            ):
                continue
            geometry, ends = _combine(members)
            if mesh is None:
                mesh = gfx.Mesh(geometry, _material(finish))
                self._meshes[appearance] = mesh
                self.group.add(mesh)
            else:
                mesh.geometry = geometry
            self._ranges[mesh] = tuple(members), ends
        self._members = batches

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
        self.group.clear()
        self._meshes.clear()
        self._members.clear()
        self._ranges.clear()


class BySurface(Batched):
    """Keep triangles packed by source surface and local overrides."""

    def _key(self, appearance):
        return appearance.group
