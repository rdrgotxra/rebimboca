"""Local triangle buffers and their placements in world metres."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True, eq=False)
class Triangulation:
    """Local triangles independent of placement and material."""

    positions: np.ndarray
    indices: np.ndarray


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


def share(pool, positions, indices):
    """Compare buffers within a hash bucket to rule out collisions."""
    key = hash(positions.tobytes()), hash(indices.tobytes())
    candidates = pool.setdefault(key, [])
    for geometry in candidates:
        if np.array_equal(positions, geometry.positions) and np.array_equal(
            indices, geometry.indices
        ):
            return geometry
    geometry = Triangulation(positions, indices)
    candidates.append(geometry)
    return geometry
