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
from rebimboca._models import _converters, get_geometries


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
    return {
        mesh.geometry: mesh
        for mesh in scene._viewport._graphics.meshes.values()
    }


def test_geometry_is_registered_without_copying_or_retaining_it():
    geometry = gfx.cylinder_geometry()
    scene = bim.Scene(geometry)
    assert scene.models[0] is geometry
    assert get_geometries(geometry)[0] is geometry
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


@pytest.fixture
def failed_converter(monkeypatch, ifc_file):
    def convert(source):
        raise NotImplementedError("IFC geometry conversion failed")

    monkeypatch.setitem(_converters, type(ifc_file), convert)


def test_show_reports_failed_ifc_conversion_before_allocating_a_canvas(
    canvases, ifc_file, failed_converter
):
    scene = bim.Scene(ifc_file)
    with pytest.raises(NotImplementedError, match="IFC geometry"):
        scene.show()
    assert not canvases
    assert scene.models == (ifc_file,)


def test_failed_ifc_conversion_update_can_be_reconciled_after_replacement(
    canvases, ifc_file, failed_converter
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
    canvases, ifc_file, failed_converter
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


def test_converter_reuses_ordered_geometry_and_releases_source(
    canvases, monkeypatch
):
    class Source:
        pass

    calls = []
    shared = gfx.box_geometry()
    another = gfx.sphere_geometry()
    empty, first, second = Source(), Source(), Source()

    def convert(source):
        calls.append(id(source))
        return () if id(source) == empty_id else (shared, another)

    empty_id = id(empty)
    monkeypatch.setitem(_converters, Source, convert)
    scene = bim.Scene(empty)
    scene.show()
    assert not meshes(scene)
    assert get_geometries(empty) == ()
    assert calls == [empty_id]

    scene.models = (first, second)
    scene.material[first] = gfx.MeshPhongMaterial(color="red")
    scene.material[second] = gfx.MeshPhongMaterial(color="blue")
    graphics = scene._viewport._graphics
    assert [mesh.geometry for mesh in graphics.meshes.values()] == [
        shared,
        another,
        shared,
        another,
    ]
    assert len({id(mesh) for mesh in graphics.meshes.values()}) == 4
    assert calls == [empty_id, id(first), id(second)]

    reference = ref(first)
    del scene.material[first]
    scene.models = (second,)
    del first
    gc.collect()
    assert reference() is None


@pytest.mark.parametrize("layout", ["aggregate", "style", "element"])
def test_same_scene_contract_for_all_ifc_layouts(
    canvases, monkeypatch, styled_model, layout
):
    from rebimboca._ifc_importer import extract, organize

    source, elements, (red, _) = styled_model
    data = extract(source)
    geometries = organize(data, layout)
    calls = []

    def convert(model):
        assert model is source
        calls.append(True)
        return geometries

    monkeypatch.setitem(_converters, type(source), convert)
    parent = bim.Scene(source)
    child = parent.derive()
    parent.show()
    child.show()

    def face_materials(scene):
        viewport = scene._viewport
        result = {}
        for mesh in viewport._graphics.meshes.values():
            for i in range(mesh.geometry.indices.nitems):
                viewport._renderer.get_pick_info = lambda xy, mesh=mesh, i=i: {
                    "world_object": mesh,
                    "face_index": i,
                }
                pick = scene.pick((1, 1))
                assert pick["source"] is source
                assert pick["entity"].id() == pick["element_id"]
                assert pick["geometry"] in geometries
                assert mesh.geometry.positions is pick["geometry"].positions
                assert mesh.geometry.normals is pick["geometry"].normals
                face = pick["original_face"]
                assert face not in result
                assert pick["element_id"] == data["element_ids"][face]
                assert pick["item_id"] == data["item_ids"][face]
                result[face] = mesh.material
        assert len(result) == len(data["indices"])
        return result

    original = face_materials(parent)
    red_face = int(np.flatnonzero(data["style_ids"] == 0)[0])
    assert original[red_face].color.hex == "#ff0000"

    gray = gfx.MeshPhongMaterial(color="gray", pick_write=True)
    wire = gfx.MeshPhongMaterial(wireframe=True, pick_write=True)
    child.material[red] = gray
    assert face_materials(child)[red_face] is gray
    child.material[elements[0]] = wire
    assert face_materials(child)[red_face] is wire
    child.material[red] = gray
    assert face_materials(child)[red_face] is gray
    parent.material[red] = wire
    assert face_materials(child)[red_face] is gray

    copy = bim.Scene(source, material=child.material)
    copy.show()
    assert face_materials(copy)[red_face] is gray
    del child.material[red]
    assert face_materials(child)[red_face] is wire
    del child.material[elements[0]]
    assert face_materials(child)[red_face] is wire

    child.material[source] = gray
    assert all(mat is gray for mat in face_materials(child).values())
    assert list(meshes(child)) == list(geometries)
    assert face_materials(parent)[red_face] is wire
    assert calls == [True]
    child.close()
    assert child.pick((1, 1)) is None


def test_equal_step_ids_do_not_apply_to_an_independent_source(
    canvases, monkeypatch, styled_model
):
    import ifcopenshell

    from rebimboca._ifc_importer import extract, organize

    source, [element, _], _ = styled_model
    other = ifcopenshell.file.from_string(source.to_string())
    bases = organize(extract(source), "aggregate")
    monkeypatch.setitem(_converters, type(source), lambda model: bases)
    scene = bim.Scene(source, other)
    scene.show()
    red = gfx.MeshPhongMaterial(color="red")
    scene.material[element] = red
    graphics = scene._viewport._graphics
    for mesh, (model, _, _) in graphics._regions.items():
        if mesh.material is red:
            assert model is source
    assert any(mesh.material is red for mesh in graphics.meshes.values())


def test_show_requests_a_frame_after_mutating_a_material(
    canvases, monkeypatch
):
    geometry = gfx.box_geometry()
    mat = gfx.MeshPhongMaterial(color="red")
    scene = bim.Scene(geometry, material={geometry: mat})
    scene.show()
    mesh = meshes(scene)[geometry]
    requests = []
    monkeypatch.setattr(canvases[0], "request_draw", requests.append)
    mat.color = "blue"
    scene.show()
    assert len(requests) == 1
    assert meshes(scene)[geometry] is mesh
    assert mesh.material.color.hex == "#0000ff"


def test_failed_mesh_preparation_leaves_no_untracked_objects(monkeypatch):
    from rebimboca._graphics import Graphics

    graphics = Graphics()
    first = gfx.box_geometry()
    second = gfx.sphere_geometry()
    cls = gfx.Mesh

    def mesh(geometry, material):
        if geometry is second:
            raise ValueError("Invalid mesh")
        return cls(geometry, material)

    monkeypatch.setattr(gfx, "Mesh", mesh)
    with pytest.raises(ValueError, match="Invalid mesh"):
        graphics.sync([(first, (first, second))], ())
    assert not graphics.group.children
    assert not graphics.meshes


def test_split_projects_face_colors_but_preserves_vertex_attributes(
    canvases, monkeypatch, styled_model
):
    from rebimboca._ifc_importer import convert

    source, _, (red, _) = styled_model
    (base,) = convert(source)
    n_vertices = base.positions.nitems
    n_faces = base.indices.nitems
    base.colors = gfx.Buffer(np.ones((n_vertices, 4), np.float32))
    base.texcoords = gfx.Buffer(np.zeros((n_vertices, 2), np.float32))
    monkeypatch.setitem(_converters, type(source), lambda model: (base,))
    scene = bim.Scene(source)
    scene.material[red] = gfx.MeshBasicMaterial(color_mode="vertex")
    scene.show()
    graphics = scene._viewport._graphics
    (vertex_mesh,) = [
        m
        for m in graphics.meshes.values()
        if m.material is scene.material[red]
    ]
    assert vertex_mesh.geometry.colors is base.colors
    assert vertex_mesh.geometry.texcoords is base.texcoords

    base.colors = gfx.Buffer(np.arange(n_faces * 4, dtype="f4").reshape(-1, 4))
    scene.material[red] = gfx.MeshBasicMaterial(color_mode="face")
    (face_mesh,) = [
        m
        for m in graphics.meshes.values()
        if m.material is scene.material[red]
    ]
    assert face_mesh is not vertex_mesh
    faces = graphics._regions[face_mesh][2]
    np.testing.assert_array_equal(
        face_mesh.geometry.colors.data, base.colors.data[faces]
    )
    assert face_mesh.geometry.texcoords is base.texcoords


def test_initial_fit_reads_shared_positions_only_once(
    canvases, monkeypatch, styled_model
):
    calls = []
    bounding_box = gfx.Mesh.get_world_bounding_box

    def measured(mesh):
        calls.append(mesh.geometry.positions)
        return bounding_box(mesh)

    monkeypatch.setattr(gfx.Mesh, "get_world_bounding_box", measured)
    source, _, _ = styled_model
    scene = bim.Scene(source)
    scene.show()
    assert len(meshes(scene)) == 3
    assert len(calls) == 1

    viewport = scene._viewport
    expected = gfx.PerspectiveCamera()
    expected.show_object(
        viewport._graphics.group, view_dir=(-1, 1, -1), up=(0, 0, 1)
    )
    np.testing.assert_allclose(
        viewport.camera.local.position, expected.local.position
    )


def test_closing_viewport_releases_its_mesh_but_not_the_source(canvases):
    geometry = gfx.box_geometry()
    scene = bim.Scene(geometry)
    scene.show()
    viewport_ref = ref(scene._viewport)
    mesh_ref = ref(meshes(scene)[geometry])
    scene.close()
    gc.collect()
    assert viewport_ref() is None
    assert mesh_ref() is None
    assert scene.models == (geometry,)


@pytest.mark.parametrize("layout", ["aggregate", "style", "element"])
def test_visible_filters_faces_and_restores_the_base(
    canvases, monkeypatch, styled_model, layout
):
    from rebimboca._ifc_importer import extract, organize

    source, elements, (red, _) = styled_model
    data = extract(source)
    bases = organize(data, layout)
    monkeypatch.setitem(_converters, type(source), lambda model: bases)
    shared = bim.Style()
    parent = bim.Scene(source, style=shared)
    child = parent.derive(style=shared)
    material = gfx.MeshPhongMaterial(color="red")
    child.material[source] = material
    parent.show()
    child.show()
    graphics = child._viewport._graphics
    position = child._viewport.camera.local.position.copy()
    mesh_ref = ref(next(iter(graphics.meshes.values())))

    def faces_drawn():
        faces = set()
        for mesh in graphics.meshes.values():
            assert mesh.material is material
            for index in range(mesh.geometry.indices.nitems):
                hit = graphics.pick_info(
                    {"world_object": mesh, "face_index": index}
                )
                assert hit is not None
                assert hit["original_face"] not in faces
                assert mesh.geometry.positions is hit["geometry"].positions
                faces.add(hit["original_face"])
        return faces

    all_faces = set(range(len(data["indices"])))
    first, _ = elements
    first_faces = set(np.flatnonzero(data["element_ids"] == first.id()))
    red_faces = set(np.flatnonzero(data["style_ids"] == 0))
    assert faces_drawn() == all_faces
    shared.visible[source] = False
    assert not meshes(parent) and not meshes(child)
    child._viewport.fit()
    assert mesh_ref() is None

    child.visible[first] = True
    assert faces_drawn() == first_faces
    child.visible[red] = False
    assert faces_drawn() == first_faces - red_faces
    child.visible[first] = True
    assert faces_drawn() == first_faces
    del child.visible[first]
    assert not meshes(child)
    child.visible[source] = True
    assert faces_drawn() == all_faces
    assert set(meshes(child)) == set(bases)
    assert not meshes(parent)
    np.testing.assert_array_equal(
        child._viewport.camera.local.position, position
    )


def test_visible_native_geometry_restores_from_parent(canvases):
    geometry = gfx.box_geometry()
    base = bim.Scene(geometry)
    child = base.derive()
    base.show()
    child.show()
    base.visible[geometry] = False
    assert not meshes(base) and not meshes(child)
    child.visible[geometry] = True
    assert geometry in meshes(child) and not meshes(base)
    del child.visible[geometry]
    assert not meshes(child)
    with pytest.raises(TypeError, match="visible expects bool"):
        base.visible[geometry] = 1
    del base.visible[geometry]
    assert geometry in meshes(base) and geometry in meshes(child)


def test_callbacks_receive_resolved_state_and_deduplicate_on_link_change(
    canvases,
):
    from rebimboca._descriptors import DirectSetting, IndexedSetting

    calls = []

    def remember(scene, changes=None):
        calls.append((scene.background, dict(scene.mark), changes))

    class AnnotatedScene(bim.Scene):
        mark = IndexedSetting(str, apply=remember)
        note = DirectSetting(str, default="", apply=remember)

    reference = AnnotatedScene(mark={"a": "base"}, background="black")
    scene = AnnotatedScene(mark={"a": "own"})
    scene.mark["b"] = "closed"
    assert not calls
    scene.show()
    scene.parent = reference
    assert calls == [("black", {"a": "own", "b": "closed"}, None)]
    scene.mark[["a", "c"]] = "edited"
    assert calls[-1] == (
        "black",
        {"a": "edited", "b": "closed", "c": "edited"},
        ("a", "c"),
    )
    del scene.mark[["a", "missing"]]
    assert calls[-1] == (
        "black",
        {"a": "base", "b": "closed", "c": "edited"},
        ("a",),
    )
    del scene.mark
    assert calls[-1] == ("black", {"a": "base"}, None)


def test_conversion_replacement_keeps_ifc_addressing_current(
    canvases, monkeypatch, styled_model
):
    from rebimboca._ifc_importer import convert

    source, (element, _), _ = styled_model
    alias = element.file
    assert alias is not source
    scene = bim.Scene(alias)
    scene.show()
    baseline = get_geometries(alias)
    scene.visible[alias.by_id(element.id())] = False

    def converter(model):
        return convert(model, "element")

    monkeypatch.setitem(_converters, type(source), converter)
    scene.show()
    assert get_geometries(alias) is not baseline
    (mesh,) = meshes(scene).values()
    hit = scene._viewport._graphics.pick_info(
        {"world_object": mesh, "face_index": 0}
    )
    assert hit["element_id"] != element.id()
