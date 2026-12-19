"""Check palette semantics and surface packing with real IFC faces."""

import numpy as np
import pygfx as gfx
import pytest
from ifcopenshell.api import style
from ifcopenshell.util.element import copy_deep
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._materials import _variant
from rebimboca._meshes import Batched, BySurface, Individual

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


def test_palette_is_one_frozen_view_wide_declaration():
    model, wall, red, blue = _two_parts()
    white = gfx.MeshPhongMaterial()
    mapping = {red: white}
    paper = bim.Style(materials=mapping)
    mapping.clear()
    assert paper.materials == {red: white}
    with pytest.raises(TypeError):
        paper.materials[blue] = white
    child = paper()
    view = bim.View(source=model, style=child)
    assert view.resolve()["materials"] == {red: white}
    assert view.resolve(wall) == {}
    assert (child @ wall).materials is None
    with pytest.raises(ValueError):
        (child @ wall).materials = white
    child.materials = child.materials | {blue: white}
    assert len(child.materials) == 2
    del child.materials
    assert child.materials is paper.materials
    view.overlay = bim.Style(materials={})
    assert view.resolve()["materials"] == {}
    for bad in (None, {wall: white}, {red: 1}, gfx.LineMaterial()):
        with pytest.raises(TypeError):
            paper.materials = bad
        assert paper.materials == {red: white}


def test_surface_ids_are_local_to_the_file():
    from rebimboca._ifc import triangulate
    from rebimboca._materials import Palette

    first, a, red, _blue = _two_parts()
    second, b, other_red, _other_blue = _two_parts()
    assert first != second
    assert red.id() == other_red.id()
    green = gfx.MeshPhongMaterial(color="lime")
    view = bim.View(source=(a, b), style=bim.Style(materials={red: green}))
    _, finishes = Palette().resolve(view, triangulate(view.source), set())
    assert finishes[a, red].material.color == green.color
    assert finishes[b, other_red].material.color == gfx.Color("red")


@pytest.mark.parametrize(
    "material",
    [
        gfx.MeshPhongMaterial(shininess=12),
        gfx.MeshStandardMaterial(metalness=0.7),
        gfx.MeshPhysicalMaterial(ior=1.7),
    ],
)
def test_local_effects_do_not_change_input_material(material):
    clone = _variant(material, "red", 0.3)
    assert clone.pick_write and not material.pick_write
    assert type(clone) is type(material)
    assert clone.opacity == pytest.approx(0.3)
    assert material.opacity == 1 and material.color != clone.color
    for prop in ("shininess", "metalness", "ior"):
        if hasattr(material, prop):
            assert getattr(clone, prop) == getattr(material, prop)


@pytest.mark.parametrize("layout", [Individual, Batched, BySurface])
def test_surface_swaps_and_picking(monkeypatch, layout):
    monkeypatch.setattr(_viewport, "BySurface", layout)
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall, red, blue = _two_parts()
    paper = bim.Style()
    view = bim.View(source=model, style=paper)
    white = gfx.MeshStandardMaterial(color="white", roughness=0.37)
    try:
        view.show()
        port = view._viewport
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
        paper.materials = white
        assert len(group.children) == (1 if layout is Batched else 2)
        assert len({m.material for m in group.children}) == 1
        assert sum(m.geometry.indices.nitems for m in group.children) == 24
        assert not np.array_equal(original, port._canvas.draw())
        paper.materials = {blue: white}
        assert len(group.children) == 2
        if layout is not Batched:
            assert {m.geometry for m in group.children} == geometries
        view.overlay = bim.ghost @ wall
        assert all(
            m.material.opacity == pytest.approx(0.3) for m in group.children
        )
        assert white.opacity == 1
        bim.select(wall)
        assert sum(m.geometry.indices.nitems for m in group.children) == 24
        bim.select()
        del view.overlay
        del paper.materials
        np.testing.assert_array_equal(port._canvas.draw(), original)
        red.Styles[0].Transparency = 0.5
        bim.update(model)
        assert any(m.material.opacity == 0.5 for m in group.children)
    finally:
        view.close()
        bim.select()
