"""Exercise real pygfx meshes and face ownership without a renderer."""

import numpy as np
import pygfx as gfx
import pytest

from rebimboca._meshes import Layout, by_material, by_surface
from rebimboca._shape import Occurrence, Triangulation

WHITE = gfx.MeshPhongMaterial()
FAINT = gfx.MeshPhongMaterial(opacity=0.25)
BLUE = gfx.MeshPhongMaterial(color="blue")


@pytest.fixture
def shapes():
    buffers = {
        "wall": (
            np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], "f4"),
            np.array([(0, 1, 2), (0, 2, 3)], "u4"),
        ),
        "roof": (
            np.array([(0, 1, 0), (1, 1, 0), (0.5, 2, 0)], "f4"),
            np.array([(0, 1, 2)], "u4"),
        ),
    }
    return {
        key: Occurrence(Triangulation(points, faces), np.eye(4))
        for key, (points, faces) in buffers.items()
    }


def test_updates_preserve_group_and_release_obsolete_meshes(shapes):
    meshes = Layout(by_material)
    group = meshes.group
    meshes.update(shapes, {"wall": BLUE})
    (wall,) = group.children
    assert isinstance(wall, gfx.Mesh)
    assert isinstance(wall.material, gfx.MeshPhongMaterial)
    assert wall.material is BLUE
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
    assert roof.material.opacity == FAINT.opacity
    assert meshes.pick(roof, 0) == "roof"
    meshes.clear()
    assert meshes.group is group and not group.children
    assert meshes.pick(roof, 0) is None


def test_instance_pick_rejects_invalid_face_or_occurrence(shapes):
    layout = Layout(by_material)
    layout.update(
        dict.fromkeys("ab", shapes["roof"]), dict.fromkeys("ab", WHITE)
    )
    (mesh,) = layout.group.children
    assert isinstance(mesh, gfx.InstancedMesh)
    assert layout.pick(mesh, 0, 1) == "b"
    assert layout.pick(mesh, -1, 1) is None
    assert layout.pick(mesh, 1, 1) is None
    assert layout.pick(mesh, 0, 2) is None


def test_mixed_small_pairs_batch_but_frequent_shape_is_instanced(shapes):
    layout = Layout(by_material)
    parts = dict.fromkeys("ab", shapes["roof"]) | dict.fromkeys(
        "cd", shapes["wall"]
    )
    layout.update(parts, dict.fromkeys(parts, WHITE))
    (mesh,) = layout.group.children
    assert not isinstance(mesh, gfx.InstancedMesh)
    assert layout.pick(mesh, 1) == "b"
    parts.update(dict.fromkeys(range(60), shapes["wall"]))
    layout.update(parts, dict.fromkeys(parts, WHITE))
    assert len(layout.group.children) == 2
    assert (
        sum(isinstance(m, gfx.InstancedMesh) for m in layout.group.children)
        == 1
    )


def test_surface_swap_preserves_geometry_and_other_material(shapes):
    meshes = Layout(by_surface)
    wall, roof = ("wall", "a"), ("roof", "b")
    parts = {wall: shapes["wall"], roof: shapes["roof"]}
    meshes.update(parts, {wall: WHITE, roof: WHITE})
    first, second = meshes.group.children
    geometry = first.geometry
    meshes.update(parts, {wall: FAINT, roof: WHITE})
    assert meshes.group.children == (first, second)
    assert first.geometry is geometry
    assert first.material is FAINT
    assert second.material is WHITE


def test_batched_rebases_indices_and_picks_across_face_boundaries(shapes):
    meshes = Layout(by_material)
    meshes.update(shapes, {"wall": WHITE, "roof": WHITE})
    (combined,) = meshes.group.children
    geometry = combined.geometry
    np.testing.assert_array_equal(
        geometry.positions.data + meshes.origin,
        np.concatenate(
            [
                shapes["wall"].geometry.positions,
                shapes["roof"].geometry.positions,
            ]
        ),
    )
    np.testing.assert_array_equal(
        geometry.indices.data, [(0, 1, 2), (0, 2, 3), (4, 5, 6)]
    )
    np.testing.assert_array_equal(shapes["roof"].geometry.indices, [(0, 1, 2)])
    meshes.update(shapes, {"roof": WHITE, "wall": WHITE})
    assert combined.geometry is geometry
    assert [meshes.pick(combined, i) for i in range(3)] == [
        "wall",
        "wall",
        "roof",
    ]

    meshes.update(shapes, {"roof": WHITE, "wall": FAINT})
    roof, wall = meshes.group.children
    assert meshes.pick(combined, 0) is None
    assert roof.geometry is not geometry
    assert meshes.pick(roof, 0) == "roof"
    assert meshes.pick(wall, 1) == "wall"
    unchanged = roof.geometry
    meshes.update(shapes, {"roof": WHITE})
    assert roof.geometry is unchanged
    assert meshes.pick(wall, 1) is None


def test_large_coordinates_share_one_frame_across_batches_and_picking(shapes):
    offset = np.array([282270.275, 9114184.123, 8.62])
    transform = np.eye(4)
    transform[:3, 3] = offset
    parts = {
        key: Occurrence(
            Triangulation(
                item.geometry.positions / 1000, item.geometry.indices
            ),
            transform,
        )
        for key, item in shapes.items()
    }
    layout = Layout(by_material)
    layout.update(parts, {"wall": WHITE, "roof": BLUE})
    wall, roof = layout.group.children
    origin = layout.origin.copy()
    for mesh, key in [(wall, "wall"), (roof, "roof")]:
        local = mesh.geometry.positions.data
        assert local.dtype == np.float32
        np.testing.assert_allclose(
            local + origin, parts[key].positions(), rtol=0, atol=1e-8
        )
        assert layout.pick(mesh, 0) == key
    layout.update(parts, {"wall": WHITE})
    np.testing.assert_array_equal(layout.origin, origin)
    layout.update(parts, {"wall": WHITE}, reframe=True)
    assert not np.array_equal(layout.origin, origin)
    np.testing.assert_allclose(
        wall.geometry.positions.data + layout.origin,
        parts["wall"].positions(),
        rtol=0,
        atol=1e-8,
    )
