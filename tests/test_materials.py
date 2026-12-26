"""Check palette semantics and surface packing with real IFC faces."""

import numpy as np
import pygfx as gfx
import pytest
from ifcopenshell.api import geometry, style
from ifcopenshell.util.element import copy_deep
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._materials import Palette
from rebimboca._meshes import Layout, by_material, by_surface

from .test_ifc import _wall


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
    assert view.resolve(wall) == {"material": rule}
    assert child.resolve("outside") == {}
    child.source.material = white
    assert view.resolve(wall)["material"] == (rule, white)
    del child.source.material
    assert view.resolve(wall)["material"] is rule
    for bad in (
        {},
        gfx.MeshPhongMaterial(),
        gfx.LineMaterial(),
        {}.get,
        lambda surface: white,
        [white],
        (white, {}.get),
    ):
        with pytest.raises(TypeError, match="Material"):
            paper.material = bad
        assert paper.material is rule
    paper.material = None
    assert "material" not in view.resolve(wall)


def test_selection_material_and_visibility():
    model, wall = _wall(0)
    view = bim.View(source=model)
    shapes = view._geometry.shapes()
    material = bim.Material(color="lime")
    palette = Palette()
    color, opacity = bim.presets.selected.color, bim.presets.selected.opacity
    try:
        bim.selection.set(wall)
        bim.presets.selected.material = material
        del bim.presets.selected.color
        del bim.presets.selected.opacity
        parts = palette.resolve(view._visible(), shapes)
        assert parts[wall, None].material.color == gfx.Color("lime")
        for style in (bim.presets.hidden, bim.Style(opacity=0)):
            view.style = style
            assert view._visible() == {}
    finally:
        bim.selection.set()
        del bim.presets.selected.material
        bim.presets.selected.color = color
        bim.presets.selected.opacity = opacity


@pytest.mark.parametrize("layout", [by_material, by_surface])
def test_local_material_splits_one_surface_and_preserves_picking(layout):
    model, a = _wall(0)
    b = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=a.Representation
    )
    white = bim.Material(color="white")
    metal = bim.Material(color="gray")
    view = bim.View(source=model, style=bim.Style(material=white))
    palette = Palette()
    meshes = Layout(layout)
    shapes = view._geometry.shapes()
    meshes.update(palette.resolve(view._visible(), shapes))
    assert len(meshes.group.children) == 1
    base = view.style
    view.style = (base, bim.Style(material=metal) @ a)
    meshes.update(palette.resolve(view._visible(), shapes))
    assert {
        meshes.pick(m, 0): m.material.color.hex for m in meshes.group.children
    } == {
        (a, None): "#808080",
        (b, None): "#ffffff",
    }
    view.style = base
    meshes.update(palette.resolve(view._visible(), shapes))
    assert len(meshes.group.children) == 1


def test_selectable_style_controls_picking_and_material_batches():
    model, wall = _wall(0)
    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    view = bim.View(source=model, style=bim.Style(selectable=False) @ wall)
    shapes = view._geometry.shapes()
    parts = Palette().resolve(view._visible(), shapes)
    first, second = parts[wall, None], parts[other, None]
    assert first.material.pick_write is False
    assert second.material.pick_write is True
    assert first.material is not second.material
    view.style = bim.Style(selectable=True)
    parts = Palette().resolve(view._visible(), shapes)
    assert all(part.material.pick_write for part in parts.values())
    assert len({part.material for part in parts.values()}) == 1


def test_translucent_materials_use_order_independent_blending():
    model, wall = _wall(0)
    view = bim.View(source=model, style=bim.Style(opacity=0.4))
    palette = Palette()
    shapes = view._geometry.shapes()
    material = next(iter(palette.resolve(view._visible(), shapes).values()))
    assert material.material.alpha_mode == "weighted_blend"
    view.style = bim.Style(opacity=1)
    material = next(iter(palette.resolve(view._visible(), shapes).values()))
    assert material.material.alpha_mode == "auto"

    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    matrix = np.eye(4)
    matrix[:3, 3] = (0.4, -2, 1)
    geometry.edit_object_placement(model, product=other, matrix=matrix)
    red = bim.Style(color="red", opacity=0.5) @ wall
    blue = bim.Style(color="blue", opacity=0.5) @ other
    first = bim.View(source=(wall, other), style=(red, blue))
    second = bim.View(source=(other, wall), style=(red, blue))
    np.testing.assert_array_equal(
        first.render((128, 96)), second.render((128, 96))
    )


def test_surface_ids_are_local_to_the_file():

    first, a, red, _blue = _two_parts()
    second, b, other_red, _other_blue = _two_parts()
    assert first != second
    assert red.id() == other_red.id()
    green = bim.Material(color="lime")
    view = bim.View(source=(a, b), style=bim.Style(material=green @ red))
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
        paper.material = white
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
        paper.material = white @ blue
        port.canvas.draw()
        assert len(group.children) == 2
        assert {port._layout.pick(m, 0) for m in group.children} == {
            (wall, red),
            (wall, blue),
        }
        if layout is not by_material:
            assert {m.geometry for m in group.children} == geometries
        view.style = (paper, bim.presets.ghost @ wall)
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
        del paper.material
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
    view = bim.View(source=model, style=bim.Style(material=finish))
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
