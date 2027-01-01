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
from rebimboca._material import Palette

from .models import _two_parts


@pytest.mark.parametrize(
    ("family", "key", "owner"),
    [
        (bim.Style, "color", "Material"),
        (bim.Material, "background", "Environment"),
    ],
)
def test_misplaced_setting_suggests_the_right_constructor(family, key, owner):
    hint = rf"{key!r} belongs to {owner}.*bim\.{owner}\({key}="
    with pytest.raises(TypeError, match=hint):
        family(**{key: "red"})
    with pytest.raises(AttributeError, match=hint):
        setattr(family(), key, "red")


def test_constructor_hints_and_custom_attributes():
    finish = bim.Material()
    with pytest.raises(TypeError, match=r"Style\(\*sources\)"):
        bim.Style((finish,))
    with pytest.raises(
        TypeError, match=r"Style\(material=material @ targets\)"
    ):
        bim.Material(finish @ "wall")

    class Paper(bim.Environment):
        color = bim.Setting(str)

    paper = Paper(color="blue")
    paper.color = "red"
    finish.color = "green"
    assert paper.resolve() == {"color": "red"}
    assert bim.View(
        source="wall", style=bim.Style(environment=paper, material=finish)
    ).resolve("wall") == {"color": "green"}


def test_style_and_view_trace_only_the_requested_domain():
    base = bim.Material(color="red", opacity=0.5)
    finish = bim.Material(base, color="blue")
    paper = bim.Environment(background="ivory")
    study = bim.Style(
        material=finish, behavior=bim.presets.hidden.behavior[0] @ "door"
    )
    view = bim.View(
        source=["wall", "door"], style=(study, bim.Style(environment=paper))
    )
    assert finish.resolve() == {"color": "blue", "opacity": 0.5}
    assert finish.explain()["resolved"] == finish.resolve()
    assert study.resolve() == finish.resolve()
    assert view.resolve() == paper.declared
    assert study.explain()["resolved"] == study.resolve()
    assert set(study.explain()["decisions"]) == {"color", "opacity"}
    for target in view.source:
        assert study.resolve(target) == view.resolve(target)
        assert study.explain(target)["resolved"] == view.resolve(target)
    assert study.resolve("wall") == finish.resolve()
    assert study.resolve("door") == finish.resolve() | {"visible": False}


def test_grouping_and_distribution_preserve_content_and_shared_edits():
    paint = bim.Material(color="red")
    glass = bim.Material(color="blue", opacity=0.3)
    rule = glass @ "Glass"
    group = bim.Style(material=(paint, rule))
    flat = bim.Style(material=(paint @ "a", rule @ "a"))
    nested = (
        bim.Style(bim.Style(material=paint), bim.Style(material=rule)) @ "a"
    )
    for color in ["blue", "lime"]:
        glass.color = color
        for element in ("a", "b"):
            for surface in ("Glass", "Frame"):
                expected = flat.resolve(element, surface=surface)
                assert nested.resolve(element, surface=surface) == expected
                assert (group @ "a").resolve(
                    element, surface=surface
                ) == expected
        assert nested.resolve("a", surface="Glass")["color"] == color


def test_ordered_sources_keep_all_decisions():
    first = bim.Material(color="red", opacity=0.2)
    second = bim.Material(color="blue")
    composed = bim.Material(first, second)
    assert composed.resolve() == {"color": "blue", "opacity": 0.2}
    composed.color = "green"
    first.color = "orange"
    assert composed.resolve()["color"] == "green"
    del composed.color
    assert composed.color is None and composed.resolve()["color"] == "blue"
    second.color = None
    assert composed.resolve()["color"] == "orange"
    second.color = "blue"
    repeated = bim.Material(first, second, first)
    report = repeated.explain()
    assert report["resolved"]["color"] == "orange"
    assert [d["value"] for d in report["decisions"]["color"]] == [
        "orange",
        "blue",
        "orange",
    ]


def test_validation_separates_domains_and_keeps_extensions():
    class Finish(bim.Material):
        grain = bim.Setting(int)

    finish = Finish(grain=4)
    assert bim.Material(finish).resolve() == {"grain": 4}
    rule = finish @ "wall"
    assert bim.Style(material=rule).material == (rule,)
    assert bim.View(style=bim.Style(material=rule)).style[0].material == (
        rule,
    )
    with pytest.raises(TypeError):
        bim.Material(bim.Style())
    with pytest.raises(TypeError):
        bim.Material(finish, bim.Style() @ "door")
    with pytest.raises(TypeError):
        finish.opacity = True
    with pytest.raises(ValueError):
        finish.blend = "invalid"
    with pytest.raises(ValueError):
        finish.side = "up"
    with pytest.raises(TypeError, match="Material"):
        bim.Material(rule)


def test_material_specialization_is_independent_of_distribution():
    glass = bim.Material(opacity=0.3)
    blue = bim.Material(glass, color="blue")
    green = bim.Material(glass, color="green")
    study = bim.Style(material=(blue @ "window", green @ "door"))
    assert blue.composition == (glass,)
    assert blue.declared == {"color": "blue"}
    with pytest.raises(AttributeError):
        blue.composition = ()
    snapshot = blue.pygfx
    glass.opacity = 0.5
    assert snapshot.opacity == pytest.approx(0.3)
    assert blue.pygfx.opacity == green.pygfx.opacity == 0.5
    assert study.explain("door")["appearance"]["resolved"] == green.resolve()


def test_styles_cannot_declare_settings():
    with pytest.raises(TypeError, match="Style"):

        class BadStyle(bim.Style):
            width = bim.Setting(int)

    with pytest.raises(TypeError, match="Behavior"):
        bim.Material(selectable=True)
    with pytest.raises(TypeError, match="Environment"):
        bim.Style(background="red")


def test_mixed_layers_transfer_to_style_without_changing_the_render():
    model, wall, red, blue = _two_parts()
    cursor = bim.Selection()
    clay = bim.Material(color="ivory", opacity=1)
    glass = bim.Material(color="cyan", opacity=0.3)
    highlight = bim.Material(color="tomato")
    rule = glass @ wall @ blue
    layers = clay, highlight @ cursor, rule
    view = bim.View(
        source=model,
        selection=bim.Selection(),
        style=bim.Style(material=layers),
    )
    assert view.style[-1].material is layers
    study = bim.Style(material=layers)
    assert study.material == layers
    assert not hasattr(study, "declared")
    assert view.resolve() == bim.presets.default.environment[0].resolve()
    assert view.resolve(wall) == clay.declared
    assert view.resolve(wall, surface=blue) == glass.declared
    palette = Palette()
    before = palette.resolve(*view._representation())
    assert before[wall, red].material.color == gfx.Color("ivory")
    assert before[wall, blue].material.color == gfx.Color("cyan")
    del view.style
    view.style = study
    view.style += (bim.Style(environment=bim.Environment(background="linen")),)
    assert view.resolve() == {"background": "linen"}
    assert palette.resolve(*view._representation()) == before
    cursor.set(wall)
    after = palette.resolve(*view._representation())
    assert after[wall, blue].material.color == gfx.Color("cyan")
    assert after[wall, red].material.color == gfx.Color("tomato")
    assert after[wall, blue].material.opacity == pytest.approx(0.3)
    report = view.explain(wall, surface=blue)
    assert report["decisions"]["color"][0]["path"] == (study, rule)
    assert report["appearance"]["resolved"]["color"] == "cyan"
    assert report["appearance"]["effective"]["color"] == "cyan"


def test_material_order_under_style_scopes_and_repeated_finishes():
    clay = bim.Material(color="ivory")
    glass = bim.Material(color="blue")
    nested = bim.Style(material=glass @ "glazing") @ "window"
    view = bim.View(
        source=["window", "door"],
        style=bim.Style(bim.Style(material=clay), nested),
    )

    def color(element, surface):
        return view.explain(element, surface=surface)["appearance"]["resolved"]

    assert view.resolve() == bim.presets.default.environment[0].resolve()
    assert color("window", "glazing") == glass.declared
    assert color("window", "frame") == clay.declared
    assert color("door", "glazing") == clay.declared
    view.style = bim.Style(bim.Style(material=clay), nested, material=clay)
    assert color("window", "glazing") == clay.declared
    view.style = bim.Style(material=(clay @ "frame", glass, clay @ "glazing"))
    assert color("window", "frame") == glass.declared
    assert color("window", "glazing") == clay.declared


def test_selection_feedback_does_not_reveal_zero_opacity():
    cursor = bim.Selection()
    cursor.set("first", "second")
    material = bim.Material(color="red", opacity=0)
    view = bim.View(
        source=["first", "second", "third"],
        selection=cursor,
        style=bim.Style(material=material),
    )
    assert view.style[-1].material == (material,)
    assert view.resolve("first") == material.declared
    assert not view._visible()
    assert view.explain("first")["presented"] == material.declared
    assert not hasattr(view, "materials")
    assert not hasattr(bim.Style(), "materials")


def test_frame_matches_point_reads_across_overlapping_style_scopes():
    cursor = bim.Selection()
    scope = bim.Selection()
    cursor.set("a", "b", "e")
    finish = bim.Material(color="blue") @ "glazing"
    study = bim.Style(material=(finish, bim.Material(opacity=0.6)))
    layers = study @ scope, bim.Behavior(selectable=False) @ {"a", "c"}
    view = bim.View(
        source=list("abcdef"),
        selection=cursor,
        style=(layers[0], bim.Style(behavior=layers[1])),
    )
    for targets in ("abcd", "cdef", ""):
        scope.set(*targets)
        visible, _ = view._representation()
        assert visible.keys() == view.source()
        for item, result in visible.items():
            for surface in (None, "glazing"):
                report = view.explain(item, surface=surface)
                assert result.for_surface(surface) == (
                    report["resolved"],
                    report["presented"],
                )


def test_restrictions_match_element_and_surface_and_keep_queries_live():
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
    finishes = bim.Style(material=live)
    bim.update()
    report = finishes.explain("window", surface="glass")
    assert report["appearance"]["resolved"] == {}
    assert frozen.resolve("glass") == blue.declared
    group.append("frame")
    bim.update()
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


def test_surface_composition_obeys_order_across_nested_styles():
    model, wall, red, blue = _two_parts()
    clay = bim.Material(color="ivory", shading="flat")
    wood = bim.Material(color="tan")
    glass = bim.Material(color="cyan", opacity=0.3, blend="blend")
    rules = clay, wood @ red, glass @ wall @ blue
    paper = bim.Style(material=rules)
    assert paper.material == rules
    assert not hasattr(paper, "declared")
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
    with pytest.raises(TypeError, match="Material"):
        bim.Material(*rules)
    assert parts() == original
    view.style = bim.Style(material=rules)
    assert view.style[-1].material is rules
    assert parts() == original
    paper = bim.Style(material=rules[:2])
    study = bim.Style(material=rules[2])
    del view.style
    view.style = paper, study
    assert parts() == original
    orange = bim.Material(color="orange", opacity=0.2)
    for layers, winner, colors in [
        (
            (bim.Style(material=orange), paper, study),
            glass,
            ["cyan", "ivory", "orange"],
        ),
        (
            (paper, study, bim.Style(material=orange)),
            orange,
            ["orange", "cyan", "ivory"],
        ),
    ]:
        view.style = bim.Style(*layers)
        mesh = parts()[wall, blue].material
        assert mesh.color == gfx.Color(winner.color)
        assert mesh.opacity == pytest.approx(winner.opacity)
        report = view.explain(wall, surface=blue)
        assert report["presented"]["opacity"] == winner.opacity
        assert report["appearance"]["resolved"] == {
            "color": winner.color,
            "opacity": winner.opacity,
            "shading": "flat",
            "blend": "blend",
        }
        choices = report["appearance"]["decisions"]["color"]
        assert [d["value"] for d in choices] == colors
    assert glass.opacity == 0.3


def test_diamond_rebinds_once_without_tessellating(monkeypatch):
    model, wall, red, _ = _two_parts()
    shared = bim.Material(opacity=0.3)
    left = bim.Material(shared, color="blue")
    right = bim.Material(shared, color="green")
    finishes = bim.Style(material=(left, right @ red))
    view = bim.View(source=model, style=bim.Style(finishes))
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
        view.style = bim.Style(material=bim.Material(color="yellow"))
        update.reset_mock()
        shared.opacity = 0.4
        update.assert_not_called()
        assert shared not in view._dependencies.definitions
        ref = weakref.ref(finishes)
        del finishes
        gc.collect()
        assert ref() is None
        del view.style
        assert view.resolve(wall) == {}
    finally:
        panel.close()


def test_live_scopes_attach_only_until_replacement():
    model, wall, red, _ = _two_parts()
    focus = bim.Selection()
    blue = bim.Material(color="blue")
    rule = blue @ focus @ red
    view = bim.View(source=model, style=bim.Style(material=rule))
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
        view.style = bim.Style(material=bim.Material(shading="flat"))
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
        view.update()
        assert colors()[second, red] == tuple(gfx.Color("lime"))
        assert colors()[wall, red] == tuple(gfx.Color("red"))
        view.style = None
        panel.canvas.draw()
        assert all(group not in view._groups() for group in rule.selections)
        assert green not in view._dependencies.definitions
        assert colors()[second, red] == tuple(gfx.Color("red"))
    finally:
        panel.close()


def test_partial_finishes_preserve_undeclared_ifc_properties():
    model, wall, red, blue = _two_parts()
    finish = bim.Material(shading="flat")
    paper = bim.Material(finish)
    view = bim.View(source=model, style=bim.Style(material=paper))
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


def test_surface_is_a_target_for_both_families():
    style = bim.Style(material=bim.Material(color="red")) @ "glass"
    finish = bim.Material(color="blue") @ "glass"
    assert style.resolve("wall", surface="glass") == {"color": "red"}
    assert finish.resolve("wall", surface="glass") == {"color": "blue"}


def test_two_canvases_share_one_resolution_per_edit_burst(monkeypatch):
    model, wall, _, _ = _two_parts()
    paper = bim.Material(color="red")
    view = bim.View(source=model, style=bim.Style(material=paper))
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
    assert (bim.Behavior(visible=False) @ red.Name).resolve(wall) == {}
    paper = bim.Style(material=rule)
    view = bim.View(source=(model, other), style=paper)
    palette = Palette()
    parts = palette.resolve(*view._representation())
    assert parts[wall, red].material is parts[second, same].material
    assert parts[wall, red].material.color == gfx.Color("lime")
    assert parts[wall, blue].material.color == gfx.Color("blue")
    view.style = bim.Style(material=rule @ wall)
    parts = palette.resolve(*view._representation())
    assert parts[second, same].material.color == gfx.Color("red")
    assert view.explain(wall, surface=red)["appearance"]["resolved"] == (
        finish.declared
    )


def test_explain_uses_the_same_finish_as_the_palette():
    model, wall, red, _ = _two_parts()
    glass = bim.Material(color="blue", opacity=0.3, blend="blend")
    paper = bim.Style(material=(glass @ red, bim.Material(color="orange")))
    view = bim.View(source=model, style=paper)
    report = view.explain(wall, surface=red)["appearance"]
    assert report["original"]["opacity"] == pytest.approx(0.8)
    assert report["resolved"]["color"] == "orange"
    assert report["decisions"]["color"][1]["definition"] is glass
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
    assert ghost["model"] == "unlit"
    assert ghost["shading"] is None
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


def test_partial_element_rule_preserves_surface_reuse():
    rule = bim.Material(color="red") @ "first" @ "glass"
    view = bim.View(
        source=("first", "second", "third"), style=bim.Style(material=rule)
    )
    groups = view._visible()
    assert groups["second"] is groups["third"]
    assert groups["second"].for_surface("glass") == ({}, {})
    assert groups["first"].for_surface("glass") == (
        {"color": "red"},
        {"color": "red"},
    )
