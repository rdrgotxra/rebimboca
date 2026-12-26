"""Exercise shared definitions with real IFC finishes and live views."""

import gc
import weakref
from unittest.mock import Mock

import numpy as np
import pygfx as gfx
import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _ifc, _runtime
from rebimboca._materials import Palette

from .test_materials import _two_parts


@pytest.mark.parametrize("kind", [bim.Style, bim.Material])
def test_ordered_sources_keep_all_decisions(kind):
    first = kind(color="red", opacity=0.2)
    second = kind(color="blue")
    composed = kind(first, second)
    assert composed.resolve() == {"color": "blue", "opacity": 0.2}
    composed.color = "green"
    first.color = "orange"
    assert composed.resolve()["color"] == "green"
    del composed.color
    assert composed.color is None and composed.resolve()["color"] == "blue"
    second.color = None
    assert composed.resolve()["color"] == "orange"
    second.color = "blue"
    repeated = kind(first, second, first)
    report = repeated.explain()
    assert report["resolved"]["color"] == "orange"
    assert [d["value"] for d in report["decisions"]["color"]] == [
        "orange",
        "blue",
        "orange",
    ]


def test_validation_separates_domains_and_keeps_extensions():
    class Finish(bim.Material):
        grain = bim.Setting(int, "element")

    finish = Finish(grain=4)
    assert bim.Material(finish).resolve() == {"grain": 4}
    with pytest.raises(TypeError):
        bim.Style(finish @ "wall")
    with pytest.raises(TypeError):
        bim.View(style=finish @ "wall")
    with pytest.raises(TypeError):
        bim.Material(bim.Style())
    with pytest.raises(TypeError):
        bim.Style(material=(finish, bim.Style() @ "door"))
    with pytest.raises(TypeError):
        finish.opacity = True
    with pytest.raises(ValueError):
        finish.blend = "invalid"
    with pytest.raises(ValueError):
        finish.side = "up"
    with pytest.raises(ValueError, match="contextual"):
        _ = bim.Material(finish @ "wall").pygfx


def test_restrictions_match_both_domains_and_keep_queries_live():
    group = ["glass"]
    query = group.copy
    blue = bim.Material(color="blue")
    frozen = blue @ query()
    live = blue @ "window" @ query
    assert live.source is blue
    assert [scope() for scope in live.selections] == [{"window"}, {"glass"}]
    with pytest.raises(AttributeError, match="selections"):
        _ = live.selection
    assert frozen.selections == (frozen.selection,)
    assert live.resolve("window", surface="glass") == blue.declared
    assert live.resolve("window", surface="frame") == {}
    assert live.resolve("wall", surface="glass") == {}
    assert frozen.resolve(surface="glass") == blue.declared
    group.clear()
    finishes = bim.Material(live)
    bim.update(finishes)
    assert finishes.resolve("window", surface="glass") == {}
    assert frozen.resolve("glass") == blue.declared
    group.append("frame")
    bim.update(query)
    assert live.resolve("window", surface="frame") == blue.declared


def test_federated_surface_identity_and_unmatched_ifc_fallback():
    a, wall, red, blue = _two_parts()
    b, other, same_id, _ = _two_parts()
    assert red.id() == same_id.id()
    green = bim.Material(color="lime")
    paper = bim.Style(material=green @ red)
    view = bim.View(source=(a, b), style=paper)
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    assert parts[wall, red].material.color == gfx.Color("lime")
    assert parts[wall, blue].material.color == gfx.Color("blue")
    assert parts[other, same_id].material.color == gfx.Color("red")
    assert parts[other, same_id].material.opacity == pytest.approx(0.8)


def test_surface_composition_is_independent_of_style_overrides():
    model, wall, red, blue = _two_parts()
    clay = bim.Material(color="ivory", shading="flat")
    wood = bim.Material(color="tan")
    glass = bim.Material(color="cyan", opacity=0.3, blend="blend")
    rules = clay, wood @ red, glass @ wall @ blue
    paper = bim.Style(material=rules)
    assert paper.material is rules
    view = bim.View(source=model, style=paper)
    palette = Palette()
    shapes = view._geometry.shapes()

    def parts():
        return palette.resolve(view._visible(), shapes)

    original = parts()
    assert original[wall, red].material.color == gfx.Color("tan")
    window = original[wall, blue].material
    assert window.flat_shading and window.alpha_mode == "blend"
    assert window.opacity == pytest.approx(0.3)
    paper.material = bim.Material(*rules)
    assert parts() == original
    paper.material = rules[:2]
    study = bim.Style(material=rules[2])
    view.style = paper, study
    assert parts() == original
    orange = bim.Style(color="orange", opacity=0.2)
    for layers in [(orange, paper, study), (paper, study, orange)]:
        view.style = layers
        mesh = parts()[wall, blue].material
        assert mesh.color == gfx.Color("orange")
        assert mesh.opacity == pytest.approx(0.2)
        report = view.explain(wall, surface=blue)
        assert report["presented"]["opacity"] == 0.2
        assert report["appearance"]["resolved"] == {
            "color": "cyan",
            "opacity": 0.3,
            "shading": "flat",
            "blend": "blend",
        }
        choices = report["appearance"]["decisions"]["color"]
        assert [d["value"] for d in choices] == ["cyan", "ivory"]
    assert glass.opacity == 0.3


def test_diamond_rebinds_once_without_tessellating(monkeypatch):
    model, wall, red, _ = _two_parts()
    shared = bim.Material(opacity=0.3)
    left = bim.Material(shared, color="blue")
    right = bim.Material(shared, color="green")
    finishes = bim.Material(left, right @ red)
    paper = bim.Style(material=finishes)
    view = bim.View(source=model, style=paper)
    panel = view.present(RenderCanvas(size=(120, 100)))
    try:
        before = np.asarray(panel.canvas.draw()).copy()
        geometry = {m.geometry for m in panel._layout.group.children}
        monkeypatch.setattr(
            _ifc, "triangulate", Mock(side_effect=AssertionError)
        )
        update = Mock(wraps=panel.update)
        monkeypatch.setattr(panel, "update", update)
        shared.opacity = 0.8
        update.assert_called_once()
        assert not np.array_equal(before, panel.canvas.draw())
        assert geometry == {m.geometry for m in panel._layout.group.children}
        paper.material = bim.Material(color="yellow")
        update.reset_mock()
        shared.opacity = 0.4
        update.assert_not_called()
        assert shared not in view._dependencies.definitions
        ref = weakref.ref(finishes)
        del finishes
        gc.collect()
        assert ref() is None
        del paper.material
        assert view.resolve(wall) == {}
    finally:
        panel.close()


def test_live_scopes_attach_only_until_replacement():
    model, wall, red, _ = _two_parts()
    focus = bim.Selection()
    blue = bim.Material(color="blue")
    rule = blue @ focus @ red
    material = bim.Material(rule)
    paper = bim.Style(material=material)
    view = bim.View(source=model, style=paper)
    assert blue in view._dependencies.definitions
    assert focus in view._groups()
    panel = view.present(RenderCanvas(size=(100, 100)))
    try:
        assert blue in view._dependencies.definitions
        focus.set(wall)
        assert any(
            m.material.color == gfx.Color("blue")
            for m in panel._layout.group.children
        )
        paper.material = bim.Material(shading="flat")
        panel.canvas.draw()
        assert blue not in view._dependencies.definitions
        assert focus not in view._groups()
    finally:
        panel.close()


def test_same_surface_has_distinct_element_scopes_and_live_replacement():
    model, wall, red, _ = _two_parts()
    second = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    targets = [wall]
    green = bim.Material(color="lime")
    rule = green @ targets.copy @ red
    paper = bim.Style(material=rule)
    view = bim.View(source=model, style=paper)
    panel = view.present(RenderCanvas(size=(100, 100)))

    def colors():
        return {
            part: tuple(mesh.material.color)
            for mesh in panel._layout.group.children
            for part in panel._layout._ranges[mesh][0]
        }

    try:
        assert colors()[wall, red] == tuple(gfx.Color("lime"))
        assert colors()[second, red] == tuple(gfx.Color("red"))
        targets[:] = [second]
        bim.update(paper)
        assert colors()[second, red] == tuple(gfx.Color("lime"))
        assert colors()[wall, red] == tuple(gfx.Color("red"))
        paper.material = None
        panel.canvas.draw()
        assert all(group not in view._groups() for group in rule.selections)
        assert green not in view._dependencies.definitions
        assert colors()[second, red] == tuple(gfx.Color("red"))
    finally:
        panel.close()


def test_partial_finishes_preserve_undeclared_ifc_properties():
    model, wall, red, blue = _two_parts()
    finish = bim.Material(shading="flat")
    paper = bim.Style(material=finish)
    view = bim.View(source=model, style=paper)
    palette = Palette()

    def get(surface):
        return palette.resolve(*view._representation())[wall, surface].material

    assert get(red).flat_shading
    assert get(red).color == gfx.Color("red")
    assert get(blue).color == gfx.Color("blue")
    assert get(red).opacity == pytest.approx(0.8)
    assert get(red).alpha_mode == "weighted_blend"
    finish.color = "lime"
    assert get(red) is get(blue)
    assert get(red).opacity == pytest.approx(0.8)
    finish.opacity = 1
    assert get(red).alpha_mode == "auto"
    paper.opacity = 0.4
    assert get(red).opacity == pytest.approx(0.4)
    del paper.opacity
    del finish.color
    del finish.opacity
    assert get(red).opacity == pytest.approx(0.8)
    assert get(red).color == gfx.Color("red")


def test_shared_definitions_release_views_and_detach_after_change():
    shared = bim.Material(opacity=0.4)
    paper = bim.Style(material=bim.Material(shared, shading="flat"))

    def consumers():
        return {
            v
            for v in _runtime._live_views
            if shared in v._dependencies.definitions
        }

    views = [bim.View(style=paper) for _ in range(2)]
    panels = [v.present(RenderCanvas(size=(64, 64))) for v in views]
    try:
        assert consumers() == set(views)
        views[0].style = None
        assert consumers() == {views[1]}
        panels[1].view = views[0]
        ref = weakref.ref(views.pop())
        gc.collect()
        assert ref() is None
        assert not consumers()
    finally:
        for panel in panels:
            panel.close()


def test_surface_is_only_a_target_for_material_rules():
    style = bim.Style(color="red") @ "glass"
    finish = bim.Material(color="blue") @ "glass"
    assert style.resolve("wall", surface="glass") == {}
    assert finish.resolve("wall", surface="glass") == {"color": "blue"}


def test_two_canvases_share_one_resolution_per_edit_burst(monkeypatch):
    model, wall, _, _ = _two_parts()
    paper = bim.Style(color="red")
    view = bim.View(source=model, style=paper)
    a, b = [view.present(RenderCanvas(size=(80, 80))) for _ in range(2)]
    try:
        original = bim.View._visible
        calls = []

        def visible(self):
            calls.append(self)
            return original(self)

        monkeypatch.setattr(bim.View, "_visible", visible)
        monkeypatch.setattr(
            _ifc, "triangulate", Mock(side_effect=AssertionError)
        )
        paper.color = "blue"
        paper.opacity = 0.7
        paper.color = "lime"
        assert not calls
        view.resolve(wall).clear()
        assert view.resolve(wall) == {"color": "lime", "opacity": 0.7}
        for panel in (a, b):
            panel.canvas.draw()
            for mesh in panel._layout.group.children:
                assert mesh.material.color == gfx.Color("lime")
                assert mesh.material.opacity == pytest.approx(0.7)
        assert calls == [view]
    finally:
        view.close()
    paper.color = "blue"
    assert view.resolve(wall)["color"] == "blue"


def test_surface_names_are_exact_and_can_be_narrowed_by_element():
    model, wall, red, blue = _two_parts()
    other, second, same, _ = _two_parts()
    red.Name = same.Name = wall.Name = "concrete_material"
    blue.Name = "Concrete_Material"
    construction = model.create_entity("IfcMaterial", Name=red.Name)
    finish = bim.Material(color="lime")
    rule = finish @ "concrete_material"
    assert rule.resolve(red) == finish.declared
    assert rule.resolve(wall) == rule.resolve(construction) == {}
    assert rule.resolve(wall, surface=blue) == {}
    assert (bim.Style(visible=False) @ red.Name).resolve(wall) == {}
    paper = bim.Style(material=rule)
    view = bim.View(source=(model, other), style=paper)
    palette = Palette()
    parts = palette.resolve(*view._representation())
    assert parts[wall, red].material is parts[second, same].material
    assert parts[wall, red].material.color == gfx.Color("lime")
    assert parts[wall, blue].material.color == gfx.Color("blue")
    paper.material = rule @ wall
    parts = palette.resolve(*view._representation())
    assert parts[second, same].material.color == gfx.Color("red")
    assert view.explain(wall, surface=red)["appearance"]["resolved"] == (
        finish.declared
    )


def test_explain_uses_the_same_finish_as_the_palette():
    model, wall, red, _ = _two_parts()
    glass = bim.Material(color="blue", opacity=0.3, blend="blend")
    paper = bim.Style(material=glass @ red, color="orange")
    view = bim.View(source=model, style=paper)
    report = view.explain(wall, surface=red)["appearance"]
    assert report["original"]["opacity"] == pytest.approx(0.8)
    assert report["resolved"]["color"] == "blue"
    effective = report["effective"]
    assert effective["color"] == "orange"
    assert view._frame is None
    parts = Palette().resolve(*view._representation())
    mesh = parts[wall, red].material
    assert gfx.Color(effective["color"]) == mesh.color
    assert effective["opacity"] == pytest.approx(mesh.opacity)
    assert effective["blend"] == mesh.alpha_mode
    view.style = bim.presets.ghost
    ghost = view.explain(wall, surface=red)["appearance"]["effective"]
    assert ghost["shading"] == "unlit"
    assert ghost["blend"] == "screen_bayer"
    assert not ghost["selectable"]


def test_mixed_material_scope_keeps_fixed_elements_when_cursor_is_empty():
    model, wall, red, _ = _two_parts()
    focus = bim.Selection()
    finish = bim.Material(color="lime")
    paper = bim.Style(material=finish @ (wall, focus))
    view = bim.View(source=model, style=paper)
    parts = Palette().resolve(*view._representation())
    assert parts[wall, red].material.color == gfx.Color("lime")
