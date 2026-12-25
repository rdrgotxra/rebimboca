"""Store local triangle buffers and their world placements."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True, eq=False)
class Triangulation:
    """Local triangles independent of placement and material."""

    positions: np.ndarray
    indices: np.ndarray
    normals: np.ndarray | None = None


@dataclass(frozen=True, slots=True, eq=False)
class Occurrence:
    """Place a local surface using a double-precision affine matrix."""

    geometry: Triangulation
    transform: np.ndarray

    def positions(self, origin=0):
        """Transform in double precision relative to a common origin."""
        rotation = self.transform[:3, :3]
        translation = self.transform[:3, 3] - origin
        return self.geometry.positions @ rotation.T + translation

    def normals(self):
        """Transform and normalize vertex normals into world space."""
        normals = self.geometry.normals
        if normals is None:
            return None
        linear = self.transform[:3, :3]
        transformed = normals @ np.linalg.inv(linear)
        lengths = np.linalg.norm(transformed, axis=1, keepdims=True)
        return transformed / np.where(lengths, lengths, 1.0)


def share(pool, positions, indices, normals=None):
    """Compare buffers within a hash bucket to rule out collisions."""
    key = (
        hash(positions.tobytes()),
        hash(indices.tobytes()),
        None if normals is None else hash(normals.tobytes()),
    )
    candidates = pool.setdefault(key, [])
    for geometry in candidates:
        if (
            np.array_equal(positions, geometry.positions)
            and np.array_equal(indices, geometry.indices)
            and (
                (normals is None and geometry.normals is None)
                or (
                    normals is not None
                    and geometry.normals is not None
                    and np.array_equal(normals, geometry.normals)
                )
            )
        ):
            return geometry
    geometry = Triangulation(positions, indices, normals)
    candidates.append(geometry)
    return geometry
