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
    default = bim.presets.default.environment[0]
    original = default.background
    a, b = (
        bim.View(),
        bim.View(style=bim.Style(material=bim.Material(color="red"))),
    )
    assert a.style != b.style
    left, right = a.show(), b.show()
    try:
        a.style = bim.Style(environment=bim.Environment(background="black"))
        assert left.colors == [original, "black"]
        assert right.colors == [original]
        assert default.background == original
        default.background = "ivory"
        assert left.colors[-1] == "black"
        assert right.colors[-1] == "ivory"
        del a.style[-1].environment[0].background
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
    assert view.style == ()
    assert view.resolve() == bim.presets.default.environment[0].resolve()


def test_resetting_style_restores_default_and_detaches_sources():
    paper = bim.Material(color="gray", opacity=0.5)
    scene = bim.Environment(background="ivory")
    study = bim.Material(color="red") @ "wall"
    composed = bim.Style(material=(paper, study))
    view = bim.View(
        source="wall", style=(composed, bim.Style(environment=scene))
    )
    port = view.show()
    assert view.style[0] is composed
    assert view.resolve("wall") == {"color": "red", "opacity": 0.5}
    assert view.resolve() == {"background": "ivory"}
    scene.background = "white"
    assert port.colors[-1] == "white"
    del view.style
    assert view.resolve("wall") == {}
    assert view.resolve() == bim.environment.default.resolve()
    assert view not in consumers(paper)
    assert view not in consumers(study.source)
    view.style = composed
    assert view.resolve("wall") == {"color": "red", "opacity": 0.5}
    assert view in consumers(paper)
    assert view in consumers(study.source)
    view.close()


def test_view_keeps_its_definition_without_a_viewport():
    paper = bim.Environment()
    view = bim.View(style=bim.Style(environment=paper))
    assert view.style[-1].environment == (paper,)
    empty = bim.View()
    assert empty.style == ()
    assert empty.source() == frozenset()
    assert not consumers(paper)
    with pytest.raises(AttributeError):
        view.background = "red"
    first = view.show()
    assert first.colors == [bim.presets.default.environment[0].background]
    assert view.show() is first
    first.close()
    assert not consumers(paper)
    view.close()
    paper.background = "blue"
    assert first.colors == [bim.presets.default.environment[0].background]
    second = view.show()
    assert second is not first
    assert second.colors == ["blue"]
    view.close()
    assert not consumers(paper)


def test_views_share_a_base_and_keep_independent_styles():
    walls = {"w1", "w2"}
    paper = bim.Material(opacity=0.8)
    faint = bim.Material(opacity=0.3)
    first = bim.Material(faint) @ walls
    review = bim.Style(
        material=(first, bim.Material(opacity=0.5) @ {"w1"}),
        behavior=bim.presets.hidden.behavior[0] @ walls,
    )
    plan = bim.View(
        source=(*walls, "door"),
        style=(
            bim.Style(bim.Style(material=paper), review),
            bim.Style(environment=bim.Environment(background="ivory")),
        ),
    )
    section = bim.View(source=plan.source, style=bim.Style(material=paper))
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

    plan.style += (bim.Style(material=bim.Material(opacity=0.6)),)
    assert plan.resolve("w1") == {"opacity": 0.6, "visible": False}
    plan.style = plan.style[:-1]
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    del plan.style
    assert plan.resolve("w1") == {}
    assert section.resolve("w1") == {"opacity": 0.8}


def test_style_contributes_inherited_values_at_its_own_position():
    paper = bim.Material(opacity=0.8)
    accent = bim.Material(opacity=0.5)
    faint = bim.Material(paper, opacity=0.3)
    plan = bim.View(
        source="wall", style=bim.Style(material=(paper, accent, faint))
    )
    assert plan.resolve("wall") == {"opacity": 0.3}
    del faint.opacity
    assert plan.resolve("wall") == {"opacity": 0.8}
    plan.style = bim.Style(material=(paper, accent))
    assert plan.resolve("wall") == {"opacity": 0.5}


def test_resolution_is_fresh_and_preserves_zero_and_false():
    view = bim.View(
        source={"wall", "door"},
        style=bim.Style(
            material=bim.Material(opacity=1),
            behavior=bim.Behavior(visible=True),
        ),
    )
    assert view.resolve() == bim.presets.default.environment[0].resolve()
    view.style += (bim.Style(environment=bim.Environment(background="blue")),)
    view.style = bim.Style(
        *view.style,
        material=bim.Material(opacity=0),
        behavior=bim.presets.hidden.behavior[0] @ "wall",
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
        view.style = "wall"
    with pytest.raises(TypeError):
        view.style = (bim.presets.hidden.behavior[0], "wall")
    with pytest.raises(TypeError):
        view.style = 42


def test_single_style_edits_reach_tuple_consumers_once():
    paper = bim.Material(color="white")
    single = bim.View(style=bim.Style(material=paper))
    study = bim.View(
        source="wall",
        style=bim.Style(material=(paper, bim.Material(color="gray"), paper)),
    )
    port = study.show()
    try:
        single.style[-1].material[0].color = "blue"
        assert paper.color == "blue"
        assert len(port.colors) == 2
        assert study.resolve("wall")["color"] == "blue"
    finally:
        study.close()


def test_tuple_is_preserved_and_has_no_local_settings():
    paper = bim.Material(color="white")
    rule = bim.Material(color="red") @ "wall"
    layers = paper, rule
    view = bim.View(source="wall", style=bim.Style(material=layers))
    assert view.style[-1].material is layers
    with pytest.raises(AttributeError):
        view.style[-1].material.color = "black"
    assert paper.color == "white"
    assert view.resolve("wall") == {"color": "red"}
    view.style = bim.Style(material=(paper,))
    assert view.style[-1].material == (paper,)
    view.style = bim.Style(material=())
    assert view.style[-1].material == ()
    assert view.resolve() == bim.presets.default.environment[0].resolve()


@pytest.mark.parametrize("bad", [[bim.Style()], (None,), ((),)])
def test_invalid_layers_preserve_previous_binding(bad):
    with pytest.raises(TypeError):
        bim.View(style=bad)
    paper = bim.Style()
    view = bim.View(style=paper)
    with pytest.raises(TypeError):
        view.style = bad
    assert view.style == (paper,)


def test_environments_are_temporary_and_do_not_change_other_views():
    paper = bim.Environment(background="white")
    night = bim.Environment(background="black")
    plan = bim.View(style=bim.Style(environment=paper))
    plan.style = bim.Style(environment=bim.Environment(paper, night))
    section = bim.View(style=bim.Style(environment=paper))
    left, right = plan.show(), section.show()
    paper.background = "orange"
    assert left.colors == ["black", "black"]
    assert right.colors == ["white", "orange"]
    plan.close()
    assert not consumers(night)
    night.background = "blue"
    assert plan.resolve() == {"background": "blue"}
    reopened = plan.show()
    plan.style = bim.Style(environment=paper)
    assert plan.style[-1].environment == (paper,)
    assert reopened.colors == ["blue", "orange"]
    assert right.colors == ["white", "orange"]


def test_shared_occurrences_resolve_in_order_and_notify_once():
    paper = bim.Environment(background="white")
    night = bim.Environment(background="black")
    view = bim.View(style=bim.Style(environment=paper))
    view.style = bim.Style(environment=bim.Environment(paper, night, paper))
    viewport = view.show()
    paper.background = "red"
    assert viewport.colors == ["white", "red"]
    view.style = bim.Style(environment=bim.Environment(paper, night))
    assert viewport.colors == ["white", "red", "black"]
    view.style = bim.Style(environment=paper)
    assert viewport.colors == ["white", "red", "black", "red"]
    del view.style
    assert viewport.colors == [
        "white",
        "red",
        "black",
        "red",
        bim.presets.default.environment[0].background,
    ]
    paper.background = "blue"
    assert len(viewport.colors) == 5
    assert not consumers(paper)


def test_replacing_environment_tracks_only_current_sources():
    old = bim.Environment(background="white")
    night = bim.Environment(background="black")
    view = bim.View(style=bim.Style(environment=bim.Environment(old, night)))
    viewport = view.show()
    tint = bim.Environment(background="blue")
    view.style = bim.Style(environment=tint)
    for invalid in (1, "wall"):
        with pytest.raises(TypeError):
            view.style = bim.Style(environment=invalid)
    assert view.style[-1].environment == (tint,)
    old.background = "red"
    night.background = "red"
    tint.background = "green"
    del view.style
    assert viewport.colors == [
        "black",
        "blue",
        "green",
        bim.presets.default.environment[0].background,
    ]


def test_dropping_an_occurrence_unsubscribes_only_that_view():
    paper = bim.Environment(background="white")
    review = bim.Environment(paper)
    plan, section = bim.View(), bim.View()
    plan.style = section.style = bim.Style(environment=review)
    left, right = plan.show(), section.show()
    del plan.style
    paper.background = "blue"
    assert left.colors == [
        "white",
        bim.presets.default.environment[0].background,
    ]
    assert right.colors == ["white", "blue"]
    assert consumers(review) == {section}
    assert consumers(paper) == {section}


def test_environment_assignment_and_deletion_update_live_sources():
    paper = bim.Environment(background="white")
    night = bim.Environment(background="black")
    view = bim.View()
    viewport = view.show()
    view.style = bim.Style(environment=bim.Environment(paper, night))
    assert view.style[-1].environment[0].composition == (paper, night)
    del view.style
    assert view.style == ()
    paper.background = "red"
    night.background = "blue"
    assert viewport.colors == [
        bim.presets.default.environment[0].background,
        "black",
        bim.presets.default.environment[0].background,
    ]
    view.close()


def test_equal_components_and_empty_deletions_do_not_refresh():
    paper = bim.Style()
    view = bim.View(source="wall", style=paper)
    viewport = view.show()
    view.source = ["wall", "wall"]
    view.style = paper
    del view.style
    assert viewport.colors == [bim.presets.default.environment[0].background]


def test_distinct_environments_with_equal_declarations_switch_subscriptions():
    first = bim.Environment(background="white")
    second = bim.Environment(background="white")
    view = bim.View(style=bim.Style(environment=first))
    viewport = view.show()
    view.style = bim.Style(environment=second)
    first.background = "red"
    second.background = "blue"
    assert viewport.colors == ["white", "white", "blue"]


def test_content_changes_refresh_without_rebuilding_dependencies(monkeypatch):
    def unexpected_dependencies(self):
        pytest.fail("Content changes cannot affect style subscriptions")

    view = bim.View(style=bim.Style())
    viewport = view.show()
    monkeypatch.setattr(bim.View, "_bind_layers", unexpected_dependencies)
    assert viewport.colors == [bim.presets.default.environment[0].background]
    view.source = {"w1"}
    assert len(viewport.colors) == 2
    view.source = {"w1", "w2"}
    assert len(viewport.colors) == 3
    view.close()


def test_view_repr_shows_composition_and_open_state():
    study = bim.Style(
        bim.presets.ghost, behavior=bim.presets.hidden.behavior[0]
    )
    view = bim.View(source={"w1", "w2"}, style=study)
    prefix = f"View(source=2, style={(study,)!r}, open="
    assert repr(view) == prefix + "False)"
    port = view.show()
    assert repr(view) == prefix + "True)"
    port.close()
    assert repr(view) == prefix + "False)"


def test_style_does_not_keep_observers_alive():
    style = bim.Style()
    view = bim.View(style=style)
    view.show()
    ref = weakref.ref(view)
    del view
    gc.collect()
    assert ref() is None
    assert not consumers(style)


def test_failure_does_not_undo_a_declaration_or_skip_other_views():
    style = bim.Environment()
    bad, good = (
        bim.View(style=bim.Style(environment=style)).show(),
        bim.View(style=bim.Style(environment=style)).show(),
    )

    def fail(color, **kwargs):
        raise RuntimeError("cannot draw")

    bad.update = fail
    with pytest.raises(RuntimeError, match="cannot draw"):
        style.background = "red"
    assert style.background == "red"
    assert good.colors == [
        bim.presets.default.environment[0].background,
        "red",
    ]
    bad.close()
    good.close()


def test_specialization_does_not_copy_source_subscriptions():
    class Paper(bim.Environment):
        pass

    paper = Paper(background="white")
    plan = bim.View(style=bim.Style(environment=paper))
    left = plan.show()
    detail = bim.Environment(paper, background="black")
    section = bim.View(style=bim.Style(environment=detail))
    right = section.show()
    detail.background = "blue"
    assert left.colors == ["white"]
    assert right.colors == ["black", "blue"]
    section.close()
    paper.background = "red"
    assert left.colors == ["white", "red"]
    assert right.colors == ["black", "blue"]
    plan.close()


def test_deleting_environment_restores_default_and_detaches_sources():
    paper = bim.Environment(background="white")
    ink = bim.Environment(background="black")
    view = bim.View(style=bim.Style(environment=bim.Environment(paper, ink)))
    viewport = view.show()
    del view.style
    assert view.style == ()
    assert view.resolve() == bim.presets.default.environment[0].resolve()
    paper.background = "red"
    ink.background = "blue"
    assert viewport.colors == [
        "black",
        bim.presets.default.environment[0].background,
    ]
    view.close()


def test_composition_keeps_scopes_and_local_precedence():
    glass = bim.Material(opacity=0.4)
    floor = {"window", "door"}
    study = bim.Style(
        material=glass @ "window",
        behavior=bim.presets.hidden.behavior[0] @ "roof",
    )
    override = bim.Material()
    plan = bim.Style(study, material=override) @ floor
    assert study.resolve() == {}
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
    base = bim.Material(opacity=0.3)
    study = bim.Style(material=base)
    for _ in range(1200):
        study = bim.Style(study, behavior=bim.presets.visible.behavior[0])
    view = bim.View(source="wall", style=study)
    assert view.style == (study,)
    assert "..." in repr(view)
    port = view.show()
    base.opacity = 0.6
    assert len(port.colors) == 2
    assert not hasattr(study, "declared")
    assert study.resolve("wall") == view.resolve("wall")
    assert view.resolve("wall")["opacity"] == 0.6
    assert view.resolve("wall")["visible"] is True
    view.close()


def test_nested_sources_refresh_once_and_keep_precedence():
    base = bim.Material(opacity=0.2)
    behavior = bim.Behavior()
    middle = bim.Style(
        material=bim.Material(base, opacity=0.3), behavior=behavior
    )
    view = bim.View(source="w", style=bim.Style(middle, material=base))
    port = view.show()
    assert view.resolve("w") == {"opacity": 0.2}
    base.opacity = 0.1
    assert len(port.colors) == 2
    assert view.resolve("w")["opacity"] == 0.1
    behavior.visible = False
    assert len(port.colors) == 3
    assert view.resolve("w")["visible"] is False
    view.close()
    assert not consumers(middle) and not consumers(base)


def test_nested_linked_scope_refreshes_the_open_view():
    study = bim.Style(
        bim.presets.ghost,
        behavior=bim.presets.hidden.behavior[0] @ bim.selection,
    )
    view = bim.View(source="wall", style=study)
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
    assert (
        a.resolve(None)
        == a.resolve()
        == bim.presets.default.environment[0].resolve()
    )
    assert a.explain(None) == a.explain()
    assert "style=" not in repr(a)
    paper = bim.Environment(background="blue")
    a.style = bim.Style(environment=paper)
    assert paper in a._dependencies.definitions
    assert a.resolve() == {"background": "blue"}
    a.style = None
    assert paper not in a._dependencies.definitions
    assert a.style == ()
    assert a.resolve() == bim.presets.default.environment[0].resolve()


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

    paint = bim.Material()
    study = bim.Style(material=(paint @ first, paint @ second))
    view = bim.View(source="wall", style=study)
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

        assert view._style_inputs == {s.selection for s in study.material}
        view.style = bim.Style(material=paint) @ first
        assert view._style_inputs == {view.style[0].selection}
        assert view in consumers(paint)
        right.append("wall")
        bim.update(unrelated)
        assert len(port.colors) == 7
        del view.style
        assert not view._style_inputs
        assert view not in consumers(paint)
    finally:
        view.close()


def test_reopening_observes_the_new_layer_and_drops_old_cursor_links():
    active = bim.presets.ghost @ bim.selection
    view = bim.View(source="wall", style=active)
    try:
        view.show()
        view.close()
        assert view._style_inputs == {active.selection}
        view.style = bim.Style()
        assert not view._style_inputs
        port = view.show()
        bim.selection.set("outside")
        assert len(port.colors) == 1
        view.style = active
        bim.selection.set("other")
        assert len(port.colors) == 3
        del view.style
        bim.selection.set("outside")
        assert len(port.colors) == 4
    finally:
        view.close()
        bim.selection.set()


def test_rejected_high_priority_path_does_not_hide_shared_defaults():
    red = bim.Material(color="red", opacity=0.5)
    blue = bim.Material(color="blue")
    study = bim.Style(material=(red, blue @ "door", red @ "wall"))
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
    first = bim.View(style=bim.Style(environment=local)).show()
    second = bim.View(style=bim.Style(environment=local)).show()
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
    finish = bim.Material(opacity=0.4)
    base = bim.Style(material=finish)
    lower = bim.Style(base, material=bim.Material(color="red"))
    upper = bim.Style(
        base @ "wall", behavior=bim.presets.hidden.behavior[0] @ "door"
    )
    view = bim.View(source=("wall", "door"), style=(lower, upper))
    combined = bim.Style(lower, upper)
    assert view.resolve() == bim.presets.default.environment[0].resolve()
    for element in view.source:
        assert view.resolve(element) == combined.resolve(element)
    view.style = upper
    screen = view.show()
    finish.opacity = 0.8
    assert len(screen.colors) == 2
    assert view.resolve("wall")["opacity"] == 0.8
    del view.style
    assert view.resolve("wall") == {}
    view.close()


def test_closed_view_tracks_replacement_without_disturbing_other_frames():
    old = bim.Material(color="red")
    new = bim.Material(color="blue")
    paper = bim.Style(material=old)
    study = bim.View(source="wall", style=paper)
    other = bim.View(source="wall", style=paper)
    other_frame = other._representation()

    study.style = bim.Style(material=new)
    study_frame = study._representation()
    new.opacity = 0.4
    assert study._representation() is not study_frame
    assert other._representation() is other_frame

    study_frame = study._representation()
    old.opacity = 0.2
    assert study._representation() is study_frame
    assert other._representation() is not other_frame
