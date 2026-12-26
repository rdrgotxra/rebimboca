"""Check palette semantics and surface packing with real IFC faces."""

import numpy as np
import pygfx as gfx
import pytest
from ifcopenshell.api import geometry, style
from ifcopenshell.util.element import copy_deep
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._materials import Palette, _variant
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
    white = gfx.MeshPhongMaterial()
    interpret = {red: white}.get
    paper = bim.Style(material=interpret)
    child = bim.Style(paper) @ wall
    view = bim.View(source=model, style=child)
    assert view.resolve() == bim.presets.default.resolve()
    assert view.resolve(wall) == {"material": interpret}
    assert child.resolve("outside") == {}
    child.style.material = white
    assert view.resolve(wall)["material"] is white
    del child.style.material
    assert child.style.material is None
    assert view.resolve(wall)["material"] is interpret
    for bad in ({red: white}, gfx.LineMaterial()):
        with pytest.raises(TypeError):
            paper.material = bad
        assert paper.material is interpret
    paper.material = None
    assert "material" not in view.resolve(wall)


def test_interpreter_runs_once_per_surface_and_cycle():
    model, a, red, blue = _two_parts()
    b = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=a.Representation
    )
    calls = []
    green = gfx.MeshPhongMaterial(color="lime", pick_write=True)

    def interpret(surface):
        calls.append(surface)
        return green if surface == red else None

    view = bim.View(
        source=model,
        style=bim.Style(
            bim.Style(material=gfx.MeshPhongMaterial()), material=interpret
        ),
    )
    assert view.resolve(a)["material"] is interpret
    assert not calls
    palette = Palette()
    shapes = view._geometry.shapes()
    for _ in range(2):
        parts = palette.resolve(view._visible(), shapes)
        assert set(calls) == {red, blue} and len(calls) == 2
        assert parts[a, red].material is parts[b, red].material is green
        assert parts[a, blue].material.color == gfx.Color("blue")
        calls.clear()


def test_selection_material_and_visibility():
    model, wall = _wall(0)
    view = bim.View(source=model)
    shapes = view._geometry.shapes()
    material = gfx.MeshPhongMaterial(color="lime", pick_write=True)
    palette = Palette()
    color, opacity = bim.presets.selected.color, bim.presets.selected.opacity
    try:
        bim.selection.set(wall)
        bim.presets.selected.material = material
        del bim.presets.selected.color
        del bim.presets.selected.opacity
        parts = palette.resolve(view._visible(), shapes)
        assert {part.material for part in parts.values()} == {material}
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
    white = gfx.MeshPhongMaterial(pick_write=True)
    metal = gfx.MeshStandardMaterial(pick_write=True)
    calls = []

    def interpret(surface):
        calls.append(surface)
        return metal

    view = bim.View(source=model, style=bim.Style(material=white))
    palette = Palette()
    meshes = Layout(layout)
    shapes = view._geometry.shapes()
    meshes.update(palette.resolve(view._visible(), shapes))
    assert len(meshes.group.children) == 1
    base = view.style
    view.style = (base, bim.Style(material=interpret) @ a)
    meshes.update(palette.resolve(view._visible(), shapes))
    assert calls == [None]
    assert {meshes.pick(m, 0): m.material for m in meshes.group.children} == {
        (a, None): metal,
        (b, None): white,
    }
    view.style = base
    meshes.update(palette.resolve(view._visible(), shapes))
    assert len(meshes.group.children) == 1


def test_bad_result_fails_at_presentation_and_can_be_corrected():
    model, wall = _wall(0)
    paper = bim.Style(material=lambda surface: 42)
    view = bim.View(source=model, style=paper)
    with pytest.raises(TypeError, match="interpreter"):
        view.render((80, 60))
    assert not view._presentations and not _viewport._windows
    assert view.resolve(wall)["material"] is paper.material
    paper.material = gfx.MeshPhongMaterial()
    assert view.render((80, 60)).shape == (60, 80, 4)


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


def test_selectability_rebuilds_custom_material_without_mutating_it():
    base = gfx.MeshPhongMaterial(color="lime", pick_write=True)
    hidden = _variant(base, None, None, False)
    assert hidden.pick_write is False and base.pick_write is True
    assert hidden.opacity == base.opacity and hidden.color == base.color
    assert _variant(base, None, None) is base
    plain = gfx.MeshPhongMaterial(color="lime")
    assert _variant(plain, None, None, False) is plain


def test_custom_material_variants_are_cached_and_follow_mutations():
    model, wall = _wall(0)
    base = gfx.MeshPhongMaterial(color="lime", pick_write=True)
    view = bim.View(
        source=model,
        style=bim.Style(material=base, selectable=False),
    )
    shapes = view._geometry.shapes()
    palette = Palette()
    first = palette.resolve(view._visible(), shapes)[wall, None].material
    second = palette.resolve(view._visible(), shapes)[wall, None].material
    assert first is second
    base.color = "blue"
    third = palette.resolve(view._visible(), shapes)[wall, None].material
    assert third is not first
    assert third.color == gfx.Color("blue")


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


def test_incompatible_material_explains_variant_failure():
    class Paint(gfx.MeshPhongMaterial):
        def __init__(self, pigment, **options):
            super().__init__(color=pigment, **options)

    base = Paint("green", pick_write=True)
    assert _variant(base, None, None) is base
    with pytest.raises(TypeError, match="Paint.*pick_write") as error:
        _variant(base, None, 0.5)
    assert "pigment" in str(error.value.__cause__)


def test_variant_reads_live_options_from_custom_material():
    class Finish(gfx.MeshPhongMaterial):
        def __init__(self, *, label, **options):
            super().__init__(**options)
            self.label = label

    base = Finish(label="steel", shininess=8)
    first = _variant(base, "red", None)
    base.shininess = 32
    second = _variant(base, "blue", None)
    assert first.label == second.label == "steel"
    assert first.shininess == 8
    assert second.shininess == 32
    assert second.uniform_buffer is not base.uniform_buffer


def test_surface_ids_are_local_to_the_file():

    first, a, red, _blue = _two_parts()
    second, b, other_red, _other_blue = _two_parts()
    assert first != second
    assert red.id() == other_red.id()
    green = gfx.MeshPhongMaterial(color="lime")
    view = bim.View(source=(a, b), style=bim.Style(material={red: green}.get))
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    assert parts[a, red].material.color == green.color
    assert parts[b, other_red].material.color == gfx.Color("red")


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


@pytest.mark.parametrize("layout", [by_material, by_surface])
def test_surface_swaps_and_picking(monkeypatch, layout):
    monkeypatch.setattr(_viewport, "by_surface", layout)
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, wall, red, blue = _two_parts()
    paper = bim.Style()
    view = bim.View(source=model, style=paper)
    white = gfx.MeshStandardMaterial(color="white", roughness=0.37)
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
        paper.material = {blue: white}.get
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


def test_reassigning_interpreter_refreshes_material_and_keeps_geometry(
    monkeypatch,
):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, _ = _wall(0)
    base = gfx.MeshPhongMaterial(color="red")
    mapping = {None: base}
    paper = bim.Style(material=mapping.get)
    view = bim.View(source=model, style=paper)
    try:
        view.show()
        group = _viewport._windows[view]._layout.group
        (mesh,) = group.children
        geometry = mesh.geometry
        assert mesh.material.color == gfx.Color("red")
        base.color = "blue"
        paper.material = paper.material
        _viewport._windows[view].canvas.draw()
        assert mesh.material.color == gfx.Color("blue")
        mapping[None] = gfx.MeshStandardMaterial()
        paper.material = mapping.get
        _viewport._windows[view].canvas.draw()
        assert isinstance(mesh.material, gfx.MeshStandardMaterial)
        assert group.children == (mesh,) and mesh.geometry is geometry
        assert not base.pick_write
    finally:
        view.close()
