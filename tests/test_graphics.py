"""Test native geometry reconciliation without a renderer or GPU."""

import gc
from types import SimpleNamespace
from weakref import ref

import numpy as np
import pygfx as gfx
import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from examples.aggregate_geometry import aggregate
from rebimboca._models import get_geometry


@pytest.fixture
def canvases(monkeypatch):
    from rebimboca import _viewport

    opened = []

    def create_canvas(**kwargs):
        canvas = RenderCanvas(**kwargs)
        opened.append(canvas)
        return canvas

    monkeypatch.setattr(_viewport, "RenderCanvas", create_canvas)
    monkeypatch.setattr(gfx, "WgpuRenderer", lambda canvas: SimpleNamespace())
    monkeypatch.setattr(gfx, "OrbitController", lambda *args, **kwargs: None)
    yield opened
    for canvas in opened:
        canvas.close()


def meshes(scene):
    return scene._viewport._graphics.meshes


def test_geometry_is_registered_without_copying_or_retaining_it():
    geometry = gfx.cylinder_geometry()
    scene = bim.Scene(geometry)
    assert scene.models[0] is geometry
    assert get_geometry(geometry) is geometry
    assert geometry in bim.models

    reference = ref(geometry)
    del geometry
    gc.collect()
    assert reference() is scene.models[0]
    del scene.models
    gc.collect()
    assert reference() is None


@pytest.mark.parametrize("case", ["mesh", "no_indices", "quads", "bounds"])
def test_incompatible_geometry_does_not_replace_scene_models(case):
    geometry = gfx.box_geometry()
    scene = bim.Scene(geometry)
    positions = geometry.positions
    if case == "mesh":
        invalid = gfx.Mesh(geometry, gfx.MeshPhongMaterial())
    elif case == "no_indices":
        invalid = gfx.Geometry(positions=positions)
    elif case == "quads":
        invalid = gfx.Geometry(positions=positions, indices=[[0, 1, 2, 3]])
    else:
        invalid = gfx.Geometry(positions=positions, indices=[[0, 1, 999]])

    with pytest.raises((ValueError, TypeError)):
        scene.models = (invalid,)
    assert scene.models == (geometry,)
    assert invalid not in bim.models


def test_show_reports_unsupported_ifc_before_allocating_a_canvas(
    canvases, ifc_file
):
    scene = bim.Scene(ifc_file)
    with pytest.raises(NotImplementedError, match="IFC geometry"):
        scene.show()
    assert not canvases
    assert scene.models == (ifc_file,)


def test_unsupported_ifc_update_can_be_reconciled_after_replacement(
    canvases, ifc_file
):
    geometry = gfx.box_geometry()
    parent = bim.Scene(geometry)
    child = parent.derive()
    parent.show()
    child.show()

    with pytest.RaisesGroup(
        pytest.RaisesExc(NotImplementedError, match="IFC geometry"),
        pytest.RaisesExc(NotImplementedError, match="IFC geometry"),
    ):
        parent.models = (ifc_file,)
    assert parent.models == child.models == (ifc_file,)
    assert geometry in meshes(parent) and geometry in meshes(child)

    parent.models = ()
    assert not meshes(parent) and not meshes(child)


def test_parent_refresh_failure_does_not_block_renderable_child(
    canvases, ifc_file
):
    geometry = gfx.box_geometry()
    parent = bim.Scene(geometry).derive()
    child = parent.derive(geometry)
    parent.show()
    child.show()
    child_mesh = meshes(child)[geometry]
    source = bim.Scene(ifc_file, background="blue")

    with pytest.raises(NotImplementedError, match="IFC geometry"):
        parent.parent = source

    assert parent.parent is source
    assert parent.models == (ifc_file,)
    assert child.models == (geometry,)
    assert meshes(child)[geometry] is child_mesh
    background = child._viewport._background.material
    assert child.background == "blue"
    assert background.color_bottom_left.hex == "#0000ff"


@pytest.mark.parametrize("close_method", ["scene", "canvas"])
def test_temporary_scene_outlives_only_its_open_viewport(
    canvases, close_method
):
    def show_temporary():
        scene = bim.Scene()
        scene.show()
        return ref(scene)

    reference = show_temporary()
    gc.collect()
    assert reference() is not None
    assert reference() in bim.scenes
    if close_method == "scene":
        reference().close()
    else:
        canvases[0].close()
    gc.collect()
    assert reference() is None


def test_existing_meshes_reconcile_geometry_materials_and_inheritance(
    canvases,
):
    cylinder = gfx.cylinder_geometry()
    box = gfx.box_geometry()
    smooth = gfx.MeshPhongMaterial()
    flat = gfx.MeshPhongMaterial(flat_shading=True)
    wire = gfx.MeshPhongMaterial(wireframe=True)
    style = bim.Style(background="gray", material={cylinder: smooth})
    parent = bim.Scene(cylinder, style=style)
    child = parent.derive()
    parent.show()
    child.show()
    viewport = child._viewport
    camera = viewport.camera
    assert np.linalg.norm(camera.local.position) > 0
    camera_position = camera.local.position.copy()
    mesh = meshes(child)[cylinder]
    assert mesh is not meshes(parent)[cylinder]
    assert mesh.geometry is meshes(parent)[cylinder].geometry is cylinder
    assert mesh.geometry.positions is cylinder.positions
    assert mesh.material is child.material[cylinder] is smooth

    parent.material[(cylinder, box)] = flat
    assert mesh.material is flat
    child.material[cylinder] = wire
    assert mesh.material is wire and meshes(parent)[cylinder].material is flat
    del child.material[cylinder]
    assert mesh.material is flat
    del parent.material
    assert mesh.material is smooth

    child.style = bim.Style(background="blue", material={cylinder: wire})
    assert mesh.material is wire
    del child.style
    assert mesh.material is smooth
    child.parent = bim.Scene(cylinder, box, background="red")
    assert mesh is meshes(child)[cylinder]
    default = meshes(child)[box].material
    assert isinstance(default, gfx.MeshPhongMaterial)
    assert default is mesh.material
    assert viewport._background.material.color_bottom_left.hex == "#ff0000"
    child.models = (cylinder,)
    assert list(meshes(child)) == [cylinder]
    assert meshes(child)[cylinder] is mesh
    assert child._viewport is viewport and len(canvases) == 2
    assert np.array_equal(camera.local.position, camera_position)

    child.close()
    child.show()
    assert child._viewport.camera is camera
    assert np.array_equal(camera.local.position, camera_position)


def test_invalid_background_and_material_preserve_declarations(canvases):
    model = gfx.box_geometry()
    material = gfx.MeshPhongMaterial()
    style = bim.Style(background="gray", material={model: material})
    scene = bim.Scene(model, style=style)
    scene.show()
    with pytest.raises(ValueError):
        style.background = "xyz"
    with pytest.raises(TypeError, match="mesh material"):
        style.material[model] = gfx.LineMaterial()
    assert style._declared["background"] == "gray"
    assert style.material[model] is material
    assert meshes(scene)[model].material is material
    assert (
        scene._viewport._background.material.color_bottom_left.hex == "#808080"
    )


def test_aggregate_subsets_reuse_positions_and_normals():
    base, parts = aggregate()
    assert all(part.positions is base.positions for part in parts)
    assert all(part.normals is base.normals for part in parts)
    for source, part in enumerate(parts):
        expected = base.indices.data[base.face_source.data == source]
        assert np.array_equal(part.indices.data, expected)
    assert sum(part.indices.nitems for part in parts) == base.indices.nitems
