"""Exercise real pygfx meshes and face ownership without a renderer."""

import numpy as np
import pygfx as gfx
import pytest

from rebimboca._meshes import Batched, Individual

WHITE = (1.0, 1.0, 1.0, 1.0), 1.0
FAINT = WHITE[0], 0.25
BLUE = (0.0, 0.0, 1.0, 0.5), 1.0


@pytest.fixture
def shapes():
    return {
        "wall": (
            np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], "f4"),
            np.array([(0, 1, 2), (0, 2, 3)], "u4"),
        ),
        "roof": (
            np.array([(0, 1, 0), (1, 1, 0), (0.5, 2, 0)], "f4"),
            np.array([(0, 1, 2)], "u4"),
        ),
    }


@pytest.mark.parametrize("strategy", [Individual, Batched])
def test_updates_preserve_group_and_release_obsolete_meshes(strategy, shapes):
    meshes = strategy()
    group = meshes.group
    meshes.update(shapes, {"wall": BLUE})
    (wall,) = group.children
    assert isinstance(wall, gfx.Mesh)
    assert isinstance(wall.material, gfx.MeshPhongMaterial)
    assert wall.material.flat_shading and wall.material.pick_write
    assert wall.material.side == "both"
    assert tuple(wall.material.color) == BLUE[0]
    assert meshes.pick(wall, 1) == "wall"
    assert meshes.pick(wall, -1) is meshes.pick(wall, 2) is None
    assert meshes.pick(gfx.Mesh(), 0) is None

    old = wall.geometry
    shapes["wall"] = shapes["roof"]
    meshes.update(shapes, {"wall": BLUE})
    assert wall.geometry is not old
    assert meshes.pick(wall, 0) == "wall"
    assert meshes.pick(wall, 1) is None

    meshes.update(shapes, {})
    assert not group.children and wall.parent is None
    assert meshes.pick(wall, 0) is None
    meshes.update(shapes, {"roof": FAINT})
    (roof,) = group.children
    assert roof.material.opacity == FAINT[1]
    assert meshes.pick(roof, 0) == "roof"
    meshes.clear()
    assert meshes.group is group and not group.children
    assert meshes.pick(roof, 0) is None


def test_individual_appearance_change_keeps_geometry_and_other_material(
    shapes,
):
    meshes = Individual()
    meshes.update(shapes, {"wall": WHITE, "roof": WHITE})
    wall, roof = meshes.group.children
    geometry = wall.geometry
    original = roof.material
    assert wall.material is original
    meshes.update(shapes, {"wall": FAINT, "roof": WHITE})
    assert meshes.group.children == (wall, roof)
    assert wall.geometry is geometry
    assert wall.material.opacity == FAINT[1]
    assert roof.material is original and roof.material.opacity == 1.0


def test_batched_rebases_indices_and_picks_across_face_boundaries(shapes):
    meshes = Batched()
    meshes.update(shapes, {"wall": WHITE, "roof": WHITE})
    (combined,) = meshes.group.children
    geometry = combined.geometry
    np.testing.assert_array_equal(
        geometry.positions.data,
        np.concatenate([shapes["wall"][0], shapes["roof"][0]]),
    )
    np.testing.assert_array_equal(
        geometry.indices.data, [(0, 1, 2), (0, 2, 3), (4, 5, 6)]
    )
    np.testing.assert_array_equal(shapes["roof"][1], [(0, 1, 2)])
    meshes.update(shapes, {"roof": WHITE, "wall": WHITE})
    assert combined.geometry is geometry
    assert [meshes.pick(combined, i) for i in range(3)] == [
        "wall",
        "wall",
        "roof",
    ]

    meshes.update(shapes, {"roof": WHITE, "wall": FAINT})
    roof, wall = meshes.group.children
    assert roof is combined and roof.geometry is not geometry
    assert meshes.pick(roof, 0) == "roof"
    assert meshes.pick(wall, 1) == "wall"
    unchanged = roof.geometry
    meshes.update(shapes, {"roof": WHITE})
    assert roof.geometry is unchanged
    assert meshes.pick(wall, 1) is None
