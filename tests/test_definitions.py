"""Exercise shared definitions with real IFC finishes and live views."""

import gc
import weakref
from unittest.mock import Mock

import numpy as np
import pygfx as gfx
import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _ifc
from rebimboca._materials import Palette

from .test_materials import _two_parts


@pytest.mark.parametrize("kind", [bim.Style, bim.Material])
def test_ordered_sources_keep_all_decisions(kind):
    first = kind(color="red", opacity=0.2)
    second = kind(color="blue")
    composed = kind(first, second)
    target = "wall" if kind is bim.Style else None
    assert composed.resolve(target) == {"color": "blue", "opacity": 0.2}
    composed.color = "green"
    first.color = "orange"
    assert composed.resolve(target)["color"] == "green"
    del composed.color
    assert composed.color is None
    assert composed.resolve(target)["color"] == "blue"
    second.color = None
    assert composed.resolve(target)["color"] == "orange"
    second.color = "blue"
    repeated = kind(first, second, first)
    report = repeated.explain(target)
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
    assert live.resolve("window", surface="glass") == blue.declared
    assert live.resolve(element="window", surface="glass") == blue.declared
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
        assert view not in shared._users
        ref = weakref.ref(finishes)
        del finishes
        gc.collect()
        assert ref() is None
        del paper.material
        assert view.resolve(wall) == {}
    finally:
        panel.close()


def test_interpreter_and_live_scopes_attach_only_until_replacement():
    model, wall, red, _ = _two_parts()
    focus = bim.Selection()
    blue = bim.Material(color="blue")
    rule = blue @ focus @ red
    material = bim.Material(rule)
    interpret = Mock(return_value=material)
    paper = bim.Style(material=interpret)
    view = bim.View(source=model, style=paper)
    assert (
        view.explain(wall, surface=red)["appearance"]["fallback"] is interpret
    )
    paper.explain(wall, surface=red)
    interpret.assert_not_called()
    panel = view.present(RenderCanvas(size=(100, 100)))
    try:
        assert view in blue._users
        focus.set(wall)
        assert any(
            m.material.color == gfx.Color("blue")
            for m in panel._layout.group.children
        )
        paper.material = bim.Material(shading="flat")
        assert view not in blue._users
        assert view not in focus._users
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
        assert view not in rule.selection._users
        assert view not in green._users
        assert colors()[second, red] == tuple(gfx.Color("red"))
    finally:
        panel.close()


def test_native_finish_is_replaced_only_where_declaration_matches():
    model, wall, red, blue = _two_parts()
    native = gfx.MeshStandardMaterial(color="yellow", pick_write=True)
    rule = bim.Material(color="lime") @ red
    view = bim.View(
        source=model,
        style=(bim.Style(material=native), bim.Style(material=rule)),
    )
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    assert parts[wall, blue].material is native
    assert parts[wall, red].material.color == gfx.Color("lime")
    assert native.color == gfx.Color("yellow")


def test_shared_definitions_release_views_and_detach_after_change():
    shared = bim.Material(opacity=0.4)
    paper = bim.Style(material=bim.Material(shared, shading="flat"))
    views = [bim.View(style=paper) for _ in range(2)]
    panels = [v.present(RenderCanvas(size=(64, 64))) for v in views]
    try:
        assert set(shared._users) == set(views)
        views[0].style = None
        assert set(shared._users) == {views[1]}
        panels[1].view = views[0]
        ref = weakref.ref(views.pop())
        gc.collect()
        assert ref() is None
        assert not shared._users
    finally:
        for panel in panels:
            panel.close()


def test_surface_is_only_a_target_for_material_rules():
    style = bim.Style(color="red") @ "glass"
    finish = bim.Material(color="blue") @ "glass"
    assert style.resolve("wall", surface="glass") == {}
    assert finish.resolve("wall", surface="glass") == {"color": "blue"}


def test_material_defaults_options_and_native_snapshot():
    empty = bim.Material()
    assert bim.Material.shading.default == "smooth"
    assert empty.declared == {} and empty.resolve() == {}
    # Direct reads keep the historical default on an empty Material.
    assert empty.shading == "smooth"
    assert repr(empty) == "Material(shading='smooth')"
    assert empty.pygfx.flat_shading is False
    assert empty.pygfx.side == "both"
    assert empty.pygfx.alpha_mode == "auto"

    partial = bim.Material(
        color="red",
        opacity=0.4,
        shading="flat",
        blend="blend",
        side="front",
    )
    assert partial.resolve() == {
        "color": "red",
        "opacity": 0.4,
        "shading": "flat",
        "blend": "blend",
        "side": "front",
    }
    snapshot = partial.pygfx
    assert snapshot.color == gfx.Color("red")
    assert snapshot.opacity == pytest.approx(0.4)
    assert snapshot.alpha_mode == "blend"
    assert snapshot.flat_shading is True
    assert snapshot.side == "front"
    partial.color = "blue"
    assert partial.pygfx.color == gfx.Color("blue")
    assert snapshot.color == gfx.Color("red")

    translucent = bim.Material(opacity=0.5)
    assert translucent.pygfx.alpha_mode == "weighted_blend"
    with pytest.raises(TypeError):
        partial.opacity = True
    with pytest.raises(ValueError):
        partial.color = "not-a-color"
    assert partial.color == "blue"


def test_empty_material_does_not_replace_native_finish():
    model, wall, red, blue = _two_parts()
    native = gfx.MeshStandardMaterial(color="yellow", pick_write=True)
    view = bim.View(
        source=model,
        style=(bim.Style(material=native), bim.Style(material=bim.Material())),
    )
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    assert parts[wall, red].material is native
    assert parts[wall, blue].material is native


def test_material_rules_contextually_compose_on_ifc_surfaces():
    model, wall, red, blue = _two_parts()
    clay = bim.Material(color="ivory", shading="flat")
    glass = bim.Material(color="cyan", opacity=0.3, blend="blend")
    rule = glass @ wall @ red
    paper = bim.Style(material=(clay, rule))

    assert rule.source is rule.style is glass
    assert rule.resolve(wall, surface=red) == glass.declared
    assert rule.resolve(wall, surface=blue) == {}
    assert rule.resolve("door", surface=red) == {}
    with pytest.raises(AttributeError):
        rule.source = glass
    with pytest.raises(AttributeError):
        rule.selection = ["wall"]
    with pytest.raises(TypeError):
        glass @ bim.Style()

    view = bim.View(source=model, style=paper)
    shapes = view._geometry.shapes()
    parts = Palette().resolve(view._visible(), shapes)
    tinted = parts[wall, red].material
    assert tinted.color == gfx.Color("cyan")
    assert tinted.opacity == pytest.approx(0.3)
    assert tinted.flat_shading is True
    assert tinted.alpha_mode == "blend"
    fallback = parts[wall, blue].material
    assert fallback.color == gfx.Color("ivory")
    assert fallback.flat_shading is True

    report = view.explain(wall, surface=red)
    assert report["appearance"]["resolved"] == {
        "color": "cyan",
        "opacity": 0.3,
        "shading": "flat",
        "blend": "blend",
    }
    assert [
        d["value"] for d in report["appearance"]["decisions"]["color"]
    ] == [
        "cyan",
        "ivory",
    ]

    glass.color = "lightgreen"
    updated = Palette().resolve(view._visible(), shapes)
    assert updated[wall, red].material.color == gfx.Color("lightgreen")
    assert updated[wall, blue].material.color == gfx.Color("ivory")


def test_style_layers_keep_material_when_later_rules_miss():
    clay = bim.Material(color="ivory", shading="flat")
    glass = bim.Material(color="blue", opacity=0.3)
    base = bim.Style(material=clay)
    windows = bim.Style(material=glass @ {"window"} @ {"glass"})
    view = bim.View(source="window", style=(base, windows))
    assert view.explain("window", surface="frame")["appearance"][
        "resolved"
    ] == {"color": "ivory", "shading": "flat"}
    assert view.explain("window", surface="glass")["appearance"][
        "resolved"
    ] == {"color": "blue", "opacity": 0.3, "shading": "flat"}

    report = view.explain("window", surface="glass")["appearance"]
    assert [d["value"] for d in report["decisions"]["color"]] == [
        "blue",
        "ivory",
    ]
    assert [d["value"] for d in report["decisions"]["opacity"]] == [0.3]


def test_material_interpreter_accepts_tuple_and_rejects_bad_items():
    model, wall, red, blue = _two_parts()
    green = bim.Material(color="lime")

    def interpret(surface):
        return (green,) if surface == red else None

    view = bim.View(source=model, style=bim.Style(material=interpret))
    shapes = view._geometry.shapes()
    parts = Palette().resolve(view._visible(), shapes)
    assert parts[wall, red].material.color == gfx.Color("lime")
    assert parts[wall, blue].material.color == gfx.Color("blue")
    assert view in green._users

    view.style = bim.Style(material=lambda surface: (42,))
    with pytest.raises(TypeError, match="interpreter"):
        view.render((80, 60))
    assert view not in green._users


def test_material_color_edits_refresh_once_without_triangulating(monkeypatch):
    model, _wall, _red, _blue = _two_parts()
    glass = bim.Material(color="cyan", opacity=0.6)
    view = bim.View(
        source=model,
        style=bim.Style(background="white", material=glass),
    )
    panel = view.present(RenderCanvas(size=(96, 80)))
    try:
        before = np.asarray(panel.canvas.draw()).copy()
        monkeypatch.setattr(
            _ifc, "triangulate", Mock(side_effect=AssertionError)
        )
        update = Mock(wraps=panel.update)
        monkeypatch.setattr(panel, "update", update)
        glass.color = "lightgreen"
        update.assert_called_once()
        after = np.asarray(panel.canvas.draw()).copy()
        assert not np.array_equal(before, after)
        glass.opacity = 0.25
        assert update.call_count == 2
        assert glass.color == "lightgreen" and glass.opacity == 0.25
        assert {
            tuple(mesh.material.color) for mesh in panel._layout.group.children
        } == {tuple(gfx.Color("lightgreen"))}
    finally:
        panel.close()


def test_interpreter_material_rule_preserves_previous_declarations():
    model, wall, red, blue = _two_parts()
    clay = bim.Material(color="ivory", shading="flat")
    glass = bim.Material(color="blue")
    rule = glass @ red
    view = bim.View(
        source=model,
        style=(
            bim.Style(material=clay),
            bim.Style(material=lambda surface: rule),
        ),
    )
    parts = Palette().resolve(view._visible(), view._geometry.shapes())
    tinted = parts[wall, red].material
    assert tinted.color == gfx.Color("blue")
    assert tinted.flat_shading is True
    fallback = parts[wall, blue].material
    assert fallback.color == gfx.Color("ivory")
    assert fallback.flat_shading is True


def test_material_explain_traces_restrictions():
    clay = bim.Material(color="ivory", shading="flat")
    glass = bim.Material(color="blue")
    rule = glass @ "window" @ "glass"
    finishes = bim.Material(clay, rule)
    report = finishes.explain("window", surface="glass")
    assert report["resolved"] == {"color": "blue", "shading": "flat"}
    assert [d["value"] for d in report["decisions"]["color"]] == [
        "blue",
        "ivory",
    ]
    assert report["decisions"]["color"][0]["path"][-1] is rule
    assert finishes.explain("window", surface="frame")["resolved"] == (
        clay.declared
    )
    assert (
        rule.explain("window", surface="glass")["resolved"] == glass.declared
    )
    assert rule.explain("window", surface="frame")["resolved"] == {}
    style = bim.Style(material=finishes)
    assert style.explain("window", surface="glass")["resolved"] == {
        "material": finishes
    }
    assert rule.style.pygfx.color == gfx.Color("blue")
    with pytest.raises(ValueError, match="contextual"):
        _ = bim.Material(rule).pygfx
