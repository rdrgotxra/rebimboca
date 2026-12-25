"""Exercise real pygfx meshes and face ownership without a renderer."""

import numpy as np
import pygfx as gfx
import pytest

from rebimboca._geometry import Occurrence, Triangulation
from rebimboca._materials import Part
from rebimboca._meshes import Layout, by_material, by_surface, plan


def _parts(shapes, materials):
    return {k: Part(shapes[k], material) for k, material in materials.items()}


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


def test_plan_separates_regions_and_reuses_identity_across_finishes(shapes):
    shape = shapes["wall"]
    transform = np.eye(4)
    transform[0, 3] = 3000
    remote = Occurrence(shape.geometry, transform)
    parts = {"a": Part(shape, WHITE), "b": Part(remote, WHITE)}
    groups = plan(parts, np.zeros(3), by_material)
    assert len(groups) == 2
    assert len({key.cell for key in groups}) == 2
    assert all(key.geometry is None for key in groups)
    parts["b"] = Part(remote, BLUE)
    updated = plan(parts, np.zeros(3), by_material)
    assert updated.keys() == groups.keys()
    assert {g.material for g in updated.values()} == {WHITE, BLUE}
    assert all(g.members == groups[k].members for k, g in updated.items())


def test_updates_preserve_group_and_release_obsolete_meshes(shapes):
    meshes = Layout(by_material)
    group = meshes.group
    meshes.update(_parts(shapes, {"wall": BLUE}))
    (wall,) = group.children
    assert isinstance(wall, gfx.Mesh)
    assert isinstance(wall.material, gfx.MeshPhongMaterial)
    assert wall.material is BLUE
    assert meshes.pick(wall, 1) == "wall"
    assert meshes.pick(wall, None) is None
    assert meshes.pick(wall, -1) is meshes.pick(wall, 2) is None
    assert meshes.pick(gfx.Mesh(), 0) is None

    old = wall.geometry
    shapes["wall"] = shapes["roof"]
    meshes.update(_parts(shapes, {"wall": BLUE}))
    assert wall.geometry is not old
    assert meshes.pick(wall, 0) == "wall"
    assert meshes.pick(wall, 1) is None

    meshes.update(_parts(shapes, {}))
    assert not group.children and wall.parent is None
    assert meshes.pick(wall, 0) is None
    meshes.update(_parts(shapes, {"roof": FAINT}))
    (roof,) = group.children
    assert roof.material.opacity == FAINT.opacity
    assert meshes.pick(roof, 0) == "roof"
    meshes.clear()
    assert meshes.group is group and not group.children
    assert meshes.pick(roof, 0) is None


def test_selectable_translucent_meshes_get_depth_writing_pick_proxies(shapes):
    faint = gfx.MeshPhongMaterial(
        opacity=0.25, alpha_mode="weighted_blend", pick_write=True
    )
    layout = Layout(by_material)
    layout.update(_parts({"wall": shapes["wall"]}, {"wall": faint}))
    (mesh,) = layout.group.children
    (proxy,) = layout.pick_group.children
    assert isinstance(mesh, gfx.Mesh) and isinstance(proxy, gfx.Mesh)
    assert proxy.geometry is mesh.geometry
    assert layout.pick(proxy, 0) == "wall"
    assert layout.pick(proxy, 2) is None
    assert proxy.material.opacity == 0
    assert proxy.material.pick_write is True
    assert proxy.material.depth_write is True

    layout.update(
        _parts(
            {"wall": shapes["wall"]},
            {"wall": gfx.MeshPhongMaterial(pick_write=True)},
        )
    )
    assert not layout.pick_group.children
    assert layout.pick(proxy, 0) is None
    layout.clear()
    assert not layout.pick_group.children


def test_instanced_pick_proxy_preserves_matrices_and_clears(shapes):
    faint = gfx.MeshPhongMaterial(
        opacity=0.25, alpha_mode="weighted_blend", pick_write=True
    )
    matrix = np.eye(4)
    matrix[0, 3] = 2
    parts = {
        "a": Part(shapes["roof"], faint),
        "b": Part(Occurrence(shapes["roof"].geometry, matrix), faint),
    }
    layout = Layout(by_material)
    layout.update(parts)
    (mesh,) = layout.group.children
    (proxy,) = layout.pick_group.children
    assert isinstance(mesh, gfx.InstancedMesh)
    assert isinstance(proxy, gfx.InstancedMesh)
    assert proxy.geometry is mesh.geometry
    np.testing.assert_array_equal(
        proxy.instance_buffer.data["matrix"],
        mesh.instance_buffer.data["matrix"],
    )
    assert layout.pick(proxy, 0, 1) == "b"
    assert layout.pick(proxy, 0, 2) is None

    layout.update({})
    assert not layout.pick_group.children
    assert layout.pick(proxy, 0, 0) is None


def test_instance_pick_rejects_invalid_face_or_occurrence(shapes):
    layout = Layout(by_material)
    layout.update(dict.fromkeys("ab", Part(shapes["roof"], WHITE)))
    (mesh,) = layout.group.children
    assert isinstance(mesh, gfx.InstancedMesh)
    assert layout.pick(mesh, 0, 1) == "b"
    assert layout.pick(mesh, -1, 1) is None
    assert layout.pick(mesh, 1, 1) is None
    assert layout.pick(mesh, 0, 2) is None


def test_normals_are_transformed_and_shared_with_instances(shapes):
    base = shapes["roof"]
    normals = np.array(
        [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0]],
        dtype=np.float32,
    )
    geometry = Triangulation(
        base.geometry.positions, base.geometry.indices, normals
    )
    rotated = np.eye(4)
    rotated[:3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    transformed = Occurrence(geometry, rotated).normals()
    np.testing.assert_allclose(transformed, [[0, 1, 0]] * 3)
    layout = Layout(by_material)
    layout.update(
        dict.fromkeys("ab", Part(Occurrence(geometry, np.eye(4)), WHITE))
    )
    (mesh,) = layout.group.children
    assert isinstance(mesh, gfx.InstancedMesh)
    assert mesh.geometry.normals is not None
    np.testing.assert_array_equal(mesh.geometry.normals.data, normals)


def test_mixed_small_pairs_batch_but_frequent_shape_is_instanced(shapes):
    layout = Layout(by_material)
    parts = dict.fromkeys("ab", shapes["roof"]) | dict.fromkeys(
        "cd", shapes["wall"]
    )
    layout.update(_parts(parts, dict.fromkeys(parts, WHITE)))
    (mesh,) = layout.group.children
    assert not isinstance(mesh, gfx.InstancedMesh)
    assert layout.pick(mesh, 1) == "b"
    parts.update(dict.fromkeys(range(60), shapes["wall"]))
    layout.update(_parts(parts, dict.fromkeys(parts, WHITE)))
    assert len(layout.group.children) == 2
    assert (
        sum(isinstance(m, gfx.InstancedMesh) for m in layout.group.children)
        == 1
    )


def test_surface_swap_preserves_geometry_and_other_material(shapes):
    meshes = Layout(by_surface)
    wall, roof = ("wall", "a"), ("roof", "b")
    parts = {wall: shapes["wall"], roof: shapes["roof"]}
    meshes.update(_parts(parts, {wall: WHITE, roof: WHITE}))
    first, second = meshes.group.children
    geometry = first.geometry
    meshes.update(_parts(parts, {wall: FAINT, roof: WHITE}))
    assert meshes.group.children == (first, second)
    assert first.geometry is geometry
    assert first.material is FAINT
    assert second.material is WHITE


def test_batched_rebases_indices_and_picks_across_face_boundaries(shapes):
    meshes = Layout(by_material)
    meshes.update(_parts(shapes, {"wall": WHITE, "roof": WHITE}))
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
    meshes.update(_parts(shapes, {"roof": WHITE, "wall": WHITE}))
    assert combined.geometry is geometry
    assert [meshes.pick(combined, i) for i in range(3)] == [
        "wall",
        "wall",
        "roof",
    ]

    meshes.update(_parts(shapes, {"roof": WHITE, "wall": FAINT}))
    roof, wall = meshes.group.children
    assert meshes.pick(combined, 0) is None
    assert roof.geometry is not geometry
    assert meshes.pick(roof, 0) == "roof"
    assert meshes.pick(wall, 1) == "wall"
    unchanged = roof.geometry
    meshes.update(_parts(shapes, {"roof": WHITE}))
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
    layout.update(_parts(parts, {"wall": WHITE, "roof": BLUE}))
    wall, roof = layout.group.children
    origin = layout.origin.copy()
    for mesh, key in [(wall, "wall"), (roof, "roof")]:
        local = mesh.geometry.positions.data
        assert local.dtype == np.float32
        np.testing.assert_allclose(
            local + origin, parts[key].positions(), rtol=0, atol=1e-8
        )
        assert layout.pick(mesh, 0) == key
    layout.update(_parts(parts, {"wall": WHITE}))
    np.testing.assert_array_equal(layout.origin, origin)
    layout.update(_parts(parts, {"wall": WHITE}), reframe=True)
    assert not np.array_equal(layout.origin, origin)
    np.testing.assert_allclose(
        wall.geometry.positions.data + layout.origin,
        parts["wall"].positions(),
        rtol=0,
        atol=1e-8,
    )
