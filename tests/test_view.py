"""Test view lifetime and observation without a renderer or window."""

import gc
import sys
import weakref
from types import SimpleNamespace

import pytest

import rebimboca as bim
from rebimboca import _runtime


def consumers(style):
    return {
        v
        for v in _runtime._live_views
        if v._presentations and style in v._dependencies.definitions
    }


class FakeViewport:
    def __init__(self, view):
        self.colors = [view.resolve().get("background")]
        self.view = view
        view._presentations.add(self)

    def reset_framing(self):
        pytest.fail("No framing change expected for this view")

    def update(self, view, *, view_only=False):
        self.colors.append(view.resolve().get("background"))

    def close(self):
        self.view._presentations.discard(self)


@pytest.fixture(autouse=True)
def fake_viewport(monkeypatch):
    def show(view, size):
        if view._presentations:
            return next(iter(view._presentations))
        return FakeViewport(view)

    module = SimpleNamespace(show=show)
    monkeypatch.setitem(sys.modules, "rebimboca._viewport", module)


def test_selection_propagates_a_single_failure_after_refreshing_peers():
    first = bim.View(source="wall")
    second = bim.View(source="wall")
    bad = first.show()
    good = second.show()

    def fail(view, **kwargs):
        raise RuntimeError("cannot select")

    bad.update = fail
    try:
        with pytest.raises(RuntimeError, match="cannot select"):
            bim.selection.set("wall")
        assert len(good.colors) == 2
    finally:
        first.close()
        second.close()
        bim.selection.set()


def test_local_style_follows_the_shared_default():
    default = bim.presets.default
    original = default.background
    a, b = bim.View(), bim.View(layers=bim.Display(color="red"))
    assert a.layers is not b.layers
    left, right = a.show(), b.show()
    try:
        a.layers = bim.Environment(background="black")
        assert left.colors == [original, "black"]
        assert right.colors == [original]
        assert default.background == original
        default.background = "ivory"
        assert left.colors[-1] == "black"
        assert right.colors[-1] == "ivory"
        del a.layers.background
        assert left.colors[-1] == "ivory"
        assert a.resolve() == b.resolve() == {"background": "ivory"}
    finally:
        a.close()
        b.close()
        default.background = original


def test_only_style_is_a_public_layer():
    view = bim.View()
    for name in (
        "default",
        "selection",
        "selected",
        "hover",
        "exclude",
        "overlay",
    ):
        with pytest.raises(AttributeError):
            setattr(view, name, bim.Style())
        with pytest.raises(TypeError):
            bim.View(**{name: bim.Style()})
    assert view.layers is None
    assert view.resolve() == bim.presets.default.resolve()


def test_resetting_style_restores_default_and_detaches_sources():
    paper = bim.Environment(background="ivory")
    study = bim.Display(color="red") @ "wall"
    composed = bim.Style(paper, bim.Display(color="gray", opacity=0.5), study)
    view = bim.View(source="wall", layers=composed)
    port = view.show()
    assert view.layers is composed
    assert view.resolve("wall") == {"color": "red", "opacity": 0.5}
    assert view.resolve() == {"background": "ivory"}
    paper.background = "white"
    assert port.colors[-1] == "white"
    del view.layers
    assert view.resolve("wall") == bim.presets.default.resolve("wall")
    assert view.resolve() == bim.presets.default.resolve()
    assert view not in consumers(paper)
    assert view not in consumers(study.source)
    view.layers = composed
    assert view.resolve("wall") == {"color": "red", "opacity": 0.5}
    assert view in consumers(paper)
    assert view in consumers(study.source)
    view.close()


def test_view_keeps_its_definition_without_a_viewport():
    paper = bim.Environment()
    view = bim.View(layers=paper)
    assert view.layers is paper
    empty = bim.View()
    assert empty.layers is None
    assert empty.source() == frozenset()
    assert not consumers(paper)
    with pytest.raises(AttributeError):
        view.background = "red"
    first = view.show()
    assert first.colors == [bim.presets.default.background]
    assert view.show() is first
    first.close()
    assert not consumers(paper)
    view.close()
    paper.background = "blue"
    assert first.colors == [bim.presets.default.background]
    second = view.show()
    assert second is not first
    assert second.colors == ["blue"]
    view.close()
    assert not consumers(paper)


def test_views_share_a_base_and_keep_independent_styles():
    walls = {"w1", "w2"}
    paper = bim.Style(
        bim.Environment(background="ivory"), bim.Display(opacity=0.8)
    )
    faint = bim.Display(opacity=0.3)
    first = bim.Display(faint) @ walls
    review = bim.Style(
        first, bim.Display(opacity=0.5) @ {"w1"}, bim.presets.hidden @ walls
    )
    plan = bim.View(source=(*walls, "door"), layers=(paper, review))
    section = bim.View(source=plan.source, layers=paper)
    assert plan.resolve() == {"background": "ivory"}
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    assert plan.resolve("w2") == {"opacity": 0.3, "visible": False}
    assert plan.resolve("door") == {"opacity": 0.8}
    assert section.resolve("w1") == {"opacity": 0.8}
    assert not consumers(paper) and not consumers(faint)
    assert not consumers(first.source)

    first.source.opacity = 0.1
    faint.opacity = 0.4
    assert plan.resolve("w1")["opacity"] == 0.5
    assert plan.resolve("w2")["opacity"] == 0.1
    del first.source.opacity
    assert plan.resolve("w2")["opacity"] == 0.4

    saved = plan.layers
    plan.layers = (
        bim.Environment(background="#263648"),
        bim.Display(opacity=0.6),
    )
    assert plan.resolve("w1") == {"opacity": 0.6}
    plan.layers = saved
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    del plan.layers
    assert plan.resolve("w1") == bim.presets.default.resolve("w1")
    assert section.resolve("w1") == {"opacity": 0.8}


def test_style_contributes_inherited_values_at_its_own_position():
    paper = bim.Display(opacity=0.8)
    accent = bim.Display(opacity=0.5)
    faint = bim.Display(paper, opacity=0.3)
    plan = bim.View(source="wall", layers=(paper, accent, faint))
    assert plan.resolve("wall") == {"opacity": 0.3}
    del faint.opacity
    assert plan.resolve("wall") == {"opacity": 0.8}
    plan.layers = (paper, accent)
    assert plan.resolve("wall") == {"opacity": 0.5}


def test_resolution_is_fresh_and_preserves_zero_and_false():
    view = bim.View(
        source={"wall", "door"},
        layers=bim.Display(opacity=1, visible=True),
    )
    assert view.resolve() == bim.presets.default.resolve()
    view.layers = (
        view.layers,
        bim.Display(opacity=0),
        bim.Environment(background="blue"),
        bim.presets.hidden @ "wall",
    )
    view.resolve("wall").clear()
    assert view.resolve("wall") == {"opacity": 0, "visible": False}
    assert view.resolve("door") == {"opacity": 0, "visible": True}
    assert view.resolve() == {"background": "blue"}


def test_view_rejects_unknown_attributes_and_non_style_values():
    view = bim.View()
    assert not hasattr(view, "styles")
    with pytest.raises(AttributeError):
        view.styles = {}
    with pytest.raises(TypeError):
        view.layers = "wall"
    with pytest.raises(TypeError):
        view.layers = (bim.presets.hidden, "wall")
    with pytest.raises(TypeError):
        view.layers = 42


def test_single_style_edits_reach_tuple_consumers_once():
    paper = bim.Environment(background="white")
    single = bim.View(layers=paper)
    study = bim.View()
    study.layers = paper, bim.Environment(background="gray"), paper
    port = study.show()
    try:
        single.layers.background = "blue"
        assert paper.background == "blue"
        assert port.colors == ["white", "blue"]
        assert study.resolve()["background"] == "blue"
    finally:
        study.close()


def test_tuple_is_preserved_and_has_no_local_settings():
    paper = bim.Environment(background="white")
    rule = bim.Display(color="red") @ "wall"
    layers = paper, rule
    view = bim.View(source="wall", layers=layers)
    assert view.layers is layers
    with pytest.raises(AttributeError):
        view.layers.background = "black"
    assert paper.background == "white"
    assert view.resolve("wall") == {"color": "red"}
    view.layers = (paper,)
    assert view.layers == (paper,)
    view.layers = ()
    assert view.layers == ()
    assert view.resolve() == bim.presets.default.resolve()


@pytest.mark.parametrize("bad", [[bim.Style()], (None,), ((),)])
def test_invalid_layers_preserve_previous_binding(bad):
    with pytest.raises(TypeError):
        bim.View(layers=bad)
    paper = bim.Style()
    view = bim.View(layers=paper)
    with pytest.raises(TypeError):
        view.layers = bad
    assert view.layers is paper


def test_styles_are_temporary_and_do_not_change_other_views():
    paper = bim.Environment(background="white")
    night = bim.Environment(background="black")
    plan = bim.View(layers=paper)
    plan.layers = (paper, night)
    section = bim.View(layers=paper)
    left, right = plan.show(), section.show()
    paper.background = "orange"
    assert left.colors == ["black", "black"]
    assert right.colors == ["white", "orange"]
    plan.close()
    assert not consumers(night)
    night.background = "blue"
    assert plan.resolve() == {"background": "blue"}
    reopened = plan.show()
    plan.layers = paper
    assert plan.layers is paper
    assert reopened.colors == ["blue", "orange"]
    assert right.colors == ["white", "orange"]


def test_shared_occurrences_resolve_in_order_and_notify_once():
    paper = bim.Environment(background="white")
    night = bim.Environment(background="black")
    view = bim.View(layers=paper)
    view.layers = (paper, night, paper)
    viewport = view.show()
    paper.background = "red"
    assert viewport.colors == ["white", "red"]
    view.layers = (paper, night)
    assert viewport.colors == ["white", "red", "black"]
    view.layers = paper
    assert viewport.colors == ["white", "red", "black", "red"]
    del view.layers
    assert viewport.colors == [
        "white",
        "red",
        "black",
        "red",
        bim.presets.default.background,
    ]
    paper.background = "blue"
    assert len(viewport.colors) == 5
    assert not consumers(paper)


def test_replacing_style_tracks_only_current_sources():
    old = bim.Environment(background="white")
    night = bim.Environment(background="black")
    view = bim.View(layers=(old, night))
    viewport = view.show()
    tint = bim.Environment(background="blue")
    view.layers = tint
    for invalid in (1, "wall"):
        with pytest.raises(TypeError):
            view.layers = invalid
    assert view.layers is tint
    old.background = "red"
    night.background = "red"
    tint.background = "green"
    del view.layers
    assert viewport.colors == [
        "black",
        "blue",
        "green",
        bim.presets.default.background,
    ]


def test_dropping_an_occurrence_unsubscribes_only_that_view():
    paper = bim.Environment(background="white")
    review = bim.Style(paper)
    plan, section = bim.View(), bim.View()
    plan.layers = section.layers = review
    left, right = plan.show(), section.show()
    del plan.layers
    paper.background = "blue"
    assert left.colors == ["white", bim.presets.default.background]
    assert right.colors == ["white", "blue"]
    assert consumers(review) == {section}
    assert consumers(paper) == {section}


def test_style_assignment_and_deletion_update_live_sources():
    paper = bim.Environment(background="white")
    night = bim.Environment(background="black")
    view = bim.View()
    viewport = view.show()
    view.layers = (paper, night)
    assert view.layers == (paper, night)
    del view.layers
    assert view.layers is None
    paper.background = "red"
    night.background = "blue"
    assert viewport.colors == [
        bim.presets.default.background,
        "black",
        bim.presets.default.background,
    ]
    view.close()


def test_equal_components_and_empty_deletions_do_not_refresh():
    paper = bim.Style()
    view = bim.View(source="wall", layers=paper)
    viewport = view.show()
    view.source = ["wall", "wall"]
    view.layers = paper
    del view.layers
    assert viewport.colors == [bim.presets.default.background]


def test_distinct_styles_with_equal_declarations_switch_subscriptions():
    first = bim.Environment(background="white")
    second = bim.Environment(background="white")
    view = bim.View(layers=first)
    viewport = view.show()
    view.layers = second
    first.background = "red"
    second.background = "blue"
    assert viewport.colors == ["white", "white", "blue"]


def test_content_changes_refresh_without_rebuilding_dependencies(monkeypatch):
    def unexpected_dependencies(self):
        pytest.fail("Content changes cannot affect style subscriptions")

    view = bim.View(layers=bim.Style())
    viewport = view.show()
    monkeypatch.setattr(bim.View, "_bind_layers", unexpected_dependencies)
    assert viewport.colors == [bim.presets.default.background]
    view.source = {"w1"}
    assert len(viewport.colors) == 2
    view.source = {"w1", "w2"}
    assert len(viewport.colors) == 3
    view.close()


def test_view_repr_shows_composition_and_open_state():
    study = bim.Style(bim.presets.ghost, bim.presets.hidden)
    view = bim.View(source={"w1", "w2"}, layers=study)
    prefix = f"View(source=2, layers={study!r}, open="
    assert repr(view) == prefix + "False)"
    port = view.show()
    assert repr(view) == prefix + "True)"
    port.close()
    assert repr(view) == prefix + "False)"


def test_style_does_not_keep_observers_alive():
    style = bim.Style()
    view = bim.View(layers=style)
    view.show()
    ref = weakref.ref(view)
    del view
    gc.collect()
    assert ref() is None
    assert not consumers(style)


def test_failure_does_not_undo_a_declaration_or_skip_other_views():
    style = bim.Environment()
    bad, good = bim.View(layers=style).show(), bim.View(layers=style).show()

    def fail(color, **kwargs):
        raise RuntimeError("cannot draw")

    bad.update = fail
    with pytest.raises(RuntimeError, match="cannot draw"):
        style.background = "red"
    assert style.background == "red"
    assert good.colors == [bim.presets.default.background, "red"]
    bad.close()
    good.close()


def test_specialization_does_not_copy_source_subscriptions():
    class Paper(bim.Environment):
        pass

    paper = Paper(background="white")
    plan = bim.View(layers=paper)
    left = plan.show()
    detail = bim.Environment(paper, background="black")
    section = bim.View(layers=detail)
    right = section.show()
    detail.background = "blue"
    assert left.colors == ["white"]
    assert right.colors == ["black", "blue"]
    section.close()
    paper.background = "red"
    assert left.colors == ["white", "red"]
    assert right.colors == ["black", "blue"]
    plan.close()


def test_deleting_style_restores_default_and_detaches_sources():
    paper = bim.Environment(background="white")
    ink = bim.Environment(background="black")
    view = bim.View(layers=(paper, ink))
    viewport = view.show()
    del view.layers
    assert view.layers is None
    assert view.resolve() == bim.presets.default.resolve()
    paper.background = "red"
    ink.background = "blue"
    assert viewport.colors == ["black", bim.presets.default.background]
    view.close()


def test_composition_keeps_scopes_and_local_precedence():
    glass = bim.Display(opacity=0.4)
    floor = {"window", "door"}
    study = bim.Style(
        glass @ "window",
        bim.presets.hidden @ "roof",
        bim.Environment(background="blue"),
    )
    override = bim.Display()
    plan = bim.Style(study, override) @ floor
    assert study.resolve() == {"background": "blue"}
    assert plan.resolve() == {}
    assert override.opacity is None
    assert plan.resolve("window") == {"opacity": 0.4}
    assert plan.resolve("roof") == {}
    override.opacity = 1
    assert plan.resolve("door") == {"opacity": 1}
    assert plan.resolve("roof") == {}
    glass.opacity = 0.2
    del override.opacity
    assert plan.resolve("window") == {"opacity": 0.2}
    assert plan.resolve("door") == {}


def test_deep_composition_keeps_live_sources_without_recursion():
    base = bim.Display(opacity=0.3)
    study = base
    for _ in range(1200):
        study = bim.Style(study, bim.presets.visible)
    view = bim.View(source="wall", layers=study)
    assert view.layers is study
    assert "..." in repr(view)
    port = view.show()
    base.opacity = 0.6
    assert len(port.colors) == 2
    assert not hasattr(study, "opacity")
    assert study.resolve("wall") == view.resolve("wall")
    assert view.resolve("wall")["opacity"] == 0.6
    assert view.resolve("wall")["visible"] is True
    view.close()


def test_nested_sources_refresh_once_and_keep_precedence():
    base = bim.Display(opacity=0.2)
    middle = bim.Style(base, bim.Display(opacity=0.3))
    view = bim.View(source="w", layers=(middle, base))
    port = view.show()
    assert view.resolve("w") == {"opacity": 0.2}
    base.opacity = 0.1
    assert len(port.colors) == 2
    assert view.resolve("w")["opacity"] == 0.1
    middle.layers[1].visible = False
    assert len(port.colors) == 3
    assert view.resolve("w")["visible"] is False
    view.close()
    assert not consumers(middle) and not consumers(base)


def test_nested_linked_scope_refreshes_the_open_view():
    study = bim.Style(bim.presets.ghost, bim.presets.hidden @ bim.selection)
    view = bim.View(source="wall", layers=study)
    port = view.show()
    try:
        assert view.resolve("wall") == bim.presets.ghost.resolve("wall")
        # Only the nested scope changes, not the view's content.
        bim.selection.set("outside")
        assert len(port.colors) == 2
        bim.selection.set("wall")
        assert view.resolve("wall")["visible"] is False
        assert len(port.colors) == 3
    finally:
        view.close()
        bim.selection.set()


def test_absent_layers_create_no_styles_and_none_detaches():
    a = bim.View()
    assert a.resolve(None) == a.resolve() == bim.presets.default.resolve()
    assert a.explain(None) == a.explain()
    assert "layers=None" in repr(a)
    paper = bim.Environment(background="blue")
    a.layers = paper
    assert paper in a._dependencies.definitions
    assert a.resolve() == {"background": "blue"}
    a.layers = None
    assert paper not in a._dependencies.definitions
    assert a.layers is None
    assert a.resolve() == bim.presets.default.resolve()


def test_shared_style_keeps_each_selection_until_the_layer_is_replaced(
    monkeypatch,
):
    import ifcopenshell as ifc

    # During unrelated updates, only bound selections cause redraws.
    unrelated = ifc.file(schema="IFC4")
    left, right = [], []

    def first():
        return left

    def second():
        return right

    paint = bim.Display()
    study = bim.Style(paint @ first, paint @ second)
    view = bim.View(source="wall", layers=study)
    port = view.show()
    try:
        with monkeypatch.context() as patch:

            def unexpected_scan(self):
                pytest.fail("Membership and value changes preserve sources")

            patch.setattr("rebimboca._view.dependencies", unexpected_scan)
            paint.color = "red"
            assert view.resolve("wall") == {}
            for group in (left, right):
                group.append("wall")
                bim.update(unrelated)
                assert view.resolve("wall") == {"color": "red"}
                group.clear()
                bim.update(unrelated)
                assert view.resolve("wall") == {}
            assert len(port.colors) == 6

        assert view._style_inputs == {s.selection for s in study.layers}
        view.layers = paint @ first
        assert view._style_inputs == {view.layers.selection}
        assert view in consumers(paint)
        right.append("wall")
        bim.update(unrelated)
        assert len(port.colors) == 7
        del view.layers
        assert not view._style_inputs
        assert view not in consumers(paint)
    finally:
        view.close()


def test_reopening_observes_the_new_layer_and_drops_old_cursor_links():
    active = bim.presets.ghost @ bim.selection
    view = bim.View(source="wall", layers=active)
    try:
        view.show()
        view.close()
        assert view._style_inputs == {active.selection}
        view.layers = bim.Style()
        assert not view._style_inputs
        port = view.show()
        bim.selection.set("outside")
        assert len(port.colors) == 1
        view.layers = active
        bim.selection.set("other")
        assert len(port.colors) == 3
        del view.layers
        bim.selection.set("outside")
        assert len(port.colors) == 4
    finally:
        view.close()
        bim.selection.set()


def test_rejected_high_priority_path_does_not_hide_shared_defaults():
    red = bim.Display(color="red", opacity=0.5)
    blue = bim.Display(color="blue")
    study = bim.Style(red, blue @ "door", red @ "wall")
    assert study.resolve("door") == {"color": "blue", "opacity": 0.5}
    assert (
        study.resolve("wall")
        == study.resolve("roof")
        == {
            "color": "red",
            "opacity": 0.5,
        }
    )


def test_none_restores_shared_background_and_only_notifies_on_change():
    base = bim.Environment(background="white")
    local = bim.Environment(base, background="black")
    first = bim.View(layers=local).show()
    second = bim.View(layers=local).show()
    try:
        local.background = None
        local.background = None
        del local.background
        base.background = "blue"
        assert first.colors == second.colors == ["black", "white", "blue"]
    finally:
        first.close()
        second.close()


def test_view_and_style_resolve_the_same_shared_graph():
    base = bim.Display(opacity=0.4)
    lower = bim.Style(
        bim.Environment(background="white"), bim.Display(base, color="red")
    )
    upper = bim.Style(base @ "wall", bim.presets.hidden @ "door")
    view = bim.View(source=("wall", "door"), layers=(lower, upper))
    combined = bim.Style(bim.presets.default, lower, upper)
    assert view.resolve() == {"background": combined.resolve()["background"]}
    for element in view.source:
        assert view.resolve(element) == combined.resolve(element)
    view.layers = upper
    screen = view.show()
    base.opacity = 0.8
    assert len(screen.colors) == 2
    assert view.resolve("wall")["opacity"] == 0.8
    del view.layers
    assert view.resolve("wall") == bim.presets.default.resolve("wall")
    view.close()


def test_closed_view_tracks_replacement_without_disturbing_other_frames():
    old = bim.Material(color="red")
    new = bim.Material(color="blue")
    paper = bim.Style(old)
    study = bim.View(source="wall", layers=paper)
    other = bim.View(source="wall", layers=paper)
    other_frame = other._representation()

    study.layers = new
    study_frame = study._representation()
    new.opacity = 0.4
    assert study._representation() is not study_frame
    assert other._representation() is other_frame

    study_frame = study._representation()
    old.opacity = 0.2
    assert study._representation() is study_frame
    assert other._representation() is not other_frame
