"""Check material declarations, shading and IFC surface packing."""

import numpy as np
import pygfx as gfx
import pytest
from ifcopenshell.api import context, geometry, profile, root, style, unit
from ifcopenshell.util.element import copy_deep
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._material import Palette
from rebimboca._meshes import Layout, by_material, by_surface

from .test_ifc import _wall


def _cylinder():
    import ifcopenshell as ifc

    model = ifc.file(schema="IFC4")
    root.create_entity(model, ifc_class="IfcProject")
    unit.assign_unit(model, length={"is_metric": True, "raw": "METERS"})
    scene = context.add_context(model, context_type="Model")
    body = context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=scene,
    )
    column = root.create_entity(model, ifc_class="IfcColumn")
    solid = profile.add_parameterized_profile(
        model, ifc_class="IfcCircleProfileDef"
    )
    solid.Radius = 0.5
    representation = geometry.add_profile_representation(
        model, context=body, profile=solid, depth=3
    )
    geometry.assign_representation(
        model, product=column, representation=representation
    )
    return model, column


def test_material_exposes_declarative_shading_and_pygfx_access():
    material = bim.Material()
    assert material.shading is None
    assert material.declared == {}
    assert material.pygfx.flat_shading is False
    assert material.pygfx.side == "both"
    assert repr(material) == "Material()"

    material.shading = "flat"
    snapshot = material.pygfx
    assert snapshot.flat_shading is True
    snapshot.opacity = 0.5
    assert material.opacity is None
    assert material.pygfx.opacity == 1
    material.shading = "flat"
    assert material.shading == "flat"
    material.shading = "smooth"
    assert material.pygfx.flat_shading is False
    assert snapshot.flat_shading is True
    with pytest.raises(TypeError, match="Material"):
        bim.Material("flat")
    with pytest.raises(ValueError, match="smooth"):
        bim.Material(shading="blurry")
    with pytest.raises(ValueError, match="smooth"):
        material.shading = "blurry"


def test_material_is_accepted_by_style_validation_and_palette():
    model, wall = _wall(0)
    material = bim.Material(shading="flat")
    view = bim.View(
        source=model,
        style=bim.Style(material=(material, bim.Material(color="#afbaca"))),
    )
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    mesh = parts[wall, None].material
    assert mesh.flat_shading is True
    palette = Palette()
    palette.resolve(view._visible(), view._geometry.shapes())
    assert material in view._dependencies.definitions

    assert bim.Style(material=material).material == (material,)
    with pytest.raises(AttributeError):
        view.style.material = material


def test_ifc_cylinder_keeps_smooth_normals_and_distinguishes_shading():
    model, column = _cylinder()
    view = bim.View(source=model)
    triangle = view._geometry.shapes()[column][None].geometry
    assert triangle.normals is not None
    assert triangle.normals.shape == triangle.positions.shape
    assert len(np.unique(triangle.normals.round(4), axis=0)) > 3

    def render(*sources):
        view = bim.View(
            source=model,
            style=bim.Style(
                material=(*sources, bim.Material(color="#afbaca"))
            ),
            environment=bim.Environment(background="white"),
        )
        return view.render((240, 200))

    smooth = render(bim.Material(shading="smooth"))
    flat = render(bim.Material(shading="flat"))
    default = render()
    np.testing.assert_array_equal(default, smooth)
    assert not np.array_equal(smooth, flat)
    assert np.abs(smooth.astype(int) - flat.astype(int)).mean() > 0


def test_material_shading_changes_refresh_attached_presentation():
    model, _ = _cylinder()
    material = bim.Material()
    view = bim.View(
        source=model,
        material=material,
        environment=bim.Environment(background="white"),
    )
    port = view.present(RenderCanvas(size=(160, 120), pixel_ratio=1))
    try:
        port.canvas.draw()
        before = np.asarray(port.canvas.draw()).copy()
        material.shading = "flat"
        port.canvas.draw()
        after = np.asarray(port.canvas.draw()).copy()
        assert not np.array_equal(before, after)
        mesh = port._layout.group.children[0]
        assert mesh.material.flat_shading is True
        material.shading = "smooth"
        port.canvas.draw()
        assert mesh.material.flat_shading is False
    finally:
        view.close()


def _paint(model, item, red):
    surface = style.add_style(model)
    style.add_surface_style(
        model,
        style=surface,
        ifc_class="IfcSurfaceStyleRendering",
        attributes={
            "SurfaceColour": {"Red": red, "Green": 0.0, "Blue": 1.0 - red},
            "Transparency": 0.2,
        },
    )
    style.assign_item_style(model, item=item, style=surface)
    return surface


def _two_parts():
    model, wall = _wall(0)
    body = wall.Representation.Representations[0]
    first = body.Items[0]
    second = copy_deep(model, first)
    second.Position.Location.Coordinates = (3000.0, 0.0, 0.0)
    body.Items = first, second
    return model, wall, _paint(model, first, 1.0), _paint(model, second, 0.0)


def test_material_is_a_scoped_live_declaration():
    model, wall, red, _ = _two_parts()
    white = bim.Material(color="white")
    rule = white @ red
    paper = bim.Style(material=rule)
    child = bim.Style(paper) @ wall
    view = bim.View(source=model, style=child)
    assert view.resolve(wall, surface=red) == white.declared
    assert child.resolve("outside") == {}
    view.style = bim.Style(child, material=white)
    assert view.resolve(wall) == white.declared
    view.style = child
    assert view.resolve(wall, surface=red) == white.declared
    for bad in (
        {},
        gfx.MeshPhongMaterial(),
        gfx.LineMaterial(),
        {}.get,
        lambda surface: white,
        [white],
        (white, {}.get),
    ):
        with pytest.raises(TypeError, match="Style"):
            view.style = bad
        assert view.style == (child,)
    del view.style
    assert view.resolve(wall, surface=red) == {}


def test_selection_material_and_visibility(monkeypatch):
    model, wall = _wall(0)
    material = bim.Material(color="lime")
    monkeypatch.setattr(
        bim.presets,
        "default",
        bim.Style(bim.Style(material=material) @ bim.selection, bim.Style()),
    )
    view = bim.View(source=model)
    shapes = view._geometry.shapes()
    palette = Palette()
    try:
        bim.selection.set(wall)
        parts = palette.resolve(view._visible(), shapes)
        assert parts[wall, None].material.color == gfx.Color("lime")
        for style in (
            bim.Style(behavior=bim.presets.hidden.behavior[0]),
            bim.Style(material=bim.Material(opacity=0)),
        ):
            view.style = style
            assert view._visible() == {}
    finally:
        bim.selection.set()


@pytest.mark.parametrize("layout", [by_material, by_surface])
def test_local_material_splits_one_surface_and_preserves_picking(layout):
    model, a = _wall(0)
    b = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=a.Representation
    )
    white = bim.Material(color="white")
    metal = bim.Material(color="gray")
    view = bim.View(source=model, material=white)
    palette = Palette()
    meshes = Layout(layout)
    shapes = view._geometry.shapes()
    meshes.update(palette.resolve(view._visible(), shapes))
    assert len(meshes.group.children) == 1
    base = view.material
    view.material += (metal @ a,)
    meshes.update(palette.resolve(view._visible(), shapes))
    assert {
        meshes.pick(m, 0): m.material.color.hex for m in meshes.group.children
    } == {
        (a, None): "#808080",
        (b, None): "#ffffff",
    }
    view.material = base
    meshes.update(palette.resolve(view._visible(), shapes))
    assert len(meshes.group.children) == 1


def test_selectable_style_controls_picking_and_material_batches():
    model, wall = _wall(0)
    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    view = bim.View(
        source=model, behavior=bim.Behavior(selectable=False) @ wall
    )
    shapes = view._geometry.shapes()
    parts = Palette().resolve(view._visible(), shapes)
    first, second = parts[wall, None], parts[other, None]
    assert first.material.pick_write is False
    assert second.material.pick_write is True
    assert first.material is not second.material
    view.behavior = bim.Behavior(selectable=True)
    parts = Palette().resolve(view._visible(), shapes)
    assert all(part.material.pick_write for part in parts.values())
    assert len({part.material for part in parts.values()}) == 1


def test_translucent_materials_use_order_independent_blending():
    model, wall = _wall(0)
    view = bim.View(source=model, material=bim.Material(opacity=0.4))
    palette = Palette()
    shapes = view._geometry.shapes()
    material = next(iter(palette.resolve(view._visible(), shapes).values()))
    assert material.material.alpha_mode == "weighted_blend"
    view.material = bim.Material(opacity=1)
    material = next(iter(palette.resolve(view._visible(), shapes).values()))
    assert material.material.alpha_mode == "auto"

    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    matrix = np.eye(4)
    matrix[:3, 3] = (0.4, -2, 1)
    geometry.edit_object_placement(model, product=other, matrix=matrix)
    red = bim.Material(color="red", opacity=0.5) @ wall
    blue = bim.Material(color="blue", opacity=0.5) @ other
    first = bim.View(source=(wall, other), material=(red, blue))
    second = bim.View(source=(other, wall), material=(red, blue))
    np.testing.assert_array_equal(
        first.render((128, 96)), second.render((128, 96))
    )


def test_surface_ids_are_local_to_the_file():

    first, a, red, _blue = _two_parts()
    second, b, other_red, _other_blue = _two_parts()
    assert first != second
    assert red.id() == other_red.id()
    green = bim.Material(color="lime")
    view = bim.View(source=(a, b), material=green @ red)
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    assert parts[a, red].material.color == gfx.Color(green.color)
    assert parts[b, other_red].material.color == gfx.Color("red")


@pytest.mark.parametrize("layout", [by_material, by_surface])
def test_surface_swaps_and_picking(monkeypatch, layout):
    monkeypatch.setattr(_viewport, "by_surface", layout)
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall, red, blue = _two_parts()
    paper = bim.Style()
    view = bim.View(source=model, style=paper)
    white = bim.Material(color="white", opacity=1)
    try:
        view.show()
        port = _viewport._windows[view]
        group = port._layout.group
        original = np.asarray(port._canvas.draw()).copy()
        assert len(group.children) == 2
        geometries = {mesh.geometry for mesh in group.children}
        for mesh in group.children:
            element, surface = port._layout.pick(mesh, 0)
            assert element == wall and surface in (red, blue)
            assert mesh.material.opacity == pytest.approx(0.8)
            expected = "red" if surface == red else "blue"
            assert mesh.material.color == gfx.Color(expected)
        view.material = white
        port.canvas.draw()
        assert len(group.children) == (1 if layout is by_material else 2)
        assert len({m.material for m in group.children}) == 1
        assert sum(m.geometry.indices.nitems for m in group.children) == 24
        assert {
            port._layout.pick(m, face)
            for m in group.children
            for face in range(m.geometry.indices.nitems)
        } == {(wall, red), (wall, blue)}
        assert not np.array_equal(original, port._canvas.draw())
        view.material = white @ blue
        port.canvas.draw()
        assert len(group.children) == 2
        assert {port._layout.pick(m, 0) for m in group.children} == {
            (wall, red),
            (wall, blue),
        }
        if layout is not by_material:
            assert {m.geometry for m in group.children} == geometries
        del view.material
        view.style = bim.presets.ghost @ wall
        port.canvas.draw()
        assert all(
            m.material.opacity == pytest.approx(0.25) for m in group.children
        )
        assert white.opacity == 1
        bim.selection.set(wall)
        port.canvas.draw()
        assert sum(m.geometry.indices.nitems for m in group.children) == 24
        bim.selection.set()
        view.style = paper
        np.testing.assert_array_equal(port._canvas.draw(), original)
        red.Styles[0].Transparency = 0.5
        bim.update(model)
        assert any(m.material.opacity == 0.5 for m in group.children)
    finally:
        view.close()
        bim.selection.set()


def test_live_finish_reuses_variants_and_keeps_geometry():
    model, wall = _wall(0)
    finish = bim.Material(color="red")
    view = bim.View(source=model, material=finish)
    panel = view.present(RenderCanvas(size=(96, 80)))
    try:
        (mesh,) = panel._layout.group.children
        geometry, original = mesh.geometry, mesh.material
        finish.color = "blue"
        panel.canvas.draw()
        assert mesh.material.color == gfx.Color("blue")
        assert original.color == gfx.Color("red")
        finish.color = "red"
        panel.canvas.draw()
        assert mesh.material is original
        assert panel._layout.group.children == (mesh,)
        assert mesh.geometry is geometry
        assert panel._layout.pick(mesh, 0) == (wall, None)
    finally:
        panel.close()
