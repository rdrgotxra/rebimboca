"""Test view lifetime and observation without a renderer or window."""

import gc
import sys
import weakref
from types import SimpleNamespace

import pytest

import rebimboca as bim
from rebimboca import _style


def consumers(style):
    return {
        v
        for v in bim.users(style)
        if v._presentations and style in v._dependencies.styles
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


def test_local_overlay_follows_the_shared_default():
    default = bim.presets.default
    original = default.background
    a, b = bim.View(), bim.View(overlay=bim.Style(color="red"))
    assert a.overlay is not b.overlay
    left, right = a.show(), b.show()
    try:
        a.overlay = bim.Style(background="black")
        assert left.colors == [original, "black"]
        assert right.colors == [original]
        assert default.background == original
        default.background = "ivory"
        assert left.colors[-1] == "black"
        assert right.colors[-1] == "ivory"
        del a.overlay.background
        assert left.colors[-1] == "ivory"
        assert a.resolve() == b.resolve() == {"background": "ivory"}
    finally:
        a.close()
        b.close()
        default.background = original


def test_only_style_and_overlay_are_public_layers():
    view = bim.View()
    for name in ("default", "selection", "selected", "hover"):
        with pytest.raises(AttributeError):
            setattr(view, name, bim.Style())
        with pytest.raises(TypeError):
            bim.View(**{name: bim.Style()})
    assert view.style.empty and view.overlay.empty
    assert view.style is not view.overlay
    assert view.style is not bim.View().style
    assert view.resolve() == bim.presets.default.resolve()


def test_resetting_a_layer_preserves_the_other_and_its_subscriptions():
    paper = bim.Style(background="ivory", color="gray", opacity=0.5)
    study = bim.Style(color="red") @ "wall"
    view = bim.View(source="wall", style=paper, overlay=study)
    port = view.show()
    assert view.style is paper and view.overlay is study
    assert view.resolve("wall") == {"color": "red", "opacity": 0.5}
    view.style.background = "white"
    assert port.colors[-1] == "white"
    del view.overlay
    assert view.overlay.empty and view.overlay is not study
    assert view.resolve("wall") == paper.resolve("wall")
    assert view.resolve() == {"background": "white"}
    assert view not in consumers(study.style)
    view.overlay = study
    del view.style
    assert view.style.empty and view.style is not paper
    assert view.resolve() == bim.presets.default.resolve()
    assert view.resolve("wall") == {"color": "red"}
    assert view not in consumers(paper)
    assert view in consumers(study.style)
    view.close()


def test_view_keeps_its_definition_without_a_viewport():
    paper = bim.Style()
    view = bim.View(overlay=paper)
    assert view.overlay is paper
    empty = bim.View()
    assert empty.overlay.empty and empty.style.empty
    assert empty.source == frozenset() and empty.exclude == frozenset()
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


def test_views_share_a_base_and_keep_independent_overlays():
    walls = {"w1", "w2"}
    paper = bim.Style(background="ivory", opacity=0.8)
    faint = bim.Style(opacity=0.3)
    review = bim.Style(
        bim.Style(faint) @ walls,
        bim.Style(opacity=0.5) @ {"w1"},
        bim.presets.hidden @ walls,
    )
    plan = bim.View(source=(*walls, "door"), style=paper, overlay=review)
    section = bim.View(source=plan.source, style=paper)
    assert plan.resolve() == {"background": "ivory"}
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    assert plan.resolve("w2") == {"opacity": 0.3, "visible": False}
    assert plan.resolve("door") == {"opacity": 0.8}
    assert section.resolve("w1") == {"opacity": 0.8}
    assert not consumers(paper) and not consumers(faint)
    assert not consumers(review.sources[0].style)

    review.sources[0].style.opacity = 0.1
    faint.opacity = 0.4
    assert plan.resolve("w1")["opacity"] == 0.5
    assert plan.resolve("w2")["opacity"] == 0.1
    del review.sources[0].style.opacity
    assert plan.resolve("w2")["opacity"] == 0.4

    saved = plan.overlay
    plan.overlay = bim.Style(background="#263648", opacity=0.6)
    assert plan.resolve("w1") == {"opacity": 0.6}
    plan.overlay = saved
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    del plan.overlay
    assert plan.resolve("w1") == {"opacity": 0.8}
    assert section.resolve("w1") == {"opacity": 0.8}


def test_overlay_contributes_inherited_values_at_its_own_position():
    paper = bim.Style(opacity=0.8)
    accent = bim.Style(opacity=0.5)
    faint = bim.Style(paper, opacity=0.3)
    plan = bim.View(source="wall", overlay=bim.Style(paper, accent, faint))
    assert plan.resolve("wall") == {"opacity": 0.3}
    del faint.opacity
    assert plan.resolve("wall") == {"opacity": 0.8}
    plan.overlay = bim.Style(paper, accent)
    assert plan.resolve("wall") == {"opacity": 0.5}


def test_resolution_is_fresh_and_preserves_zero_and_false():
    view = bim.View(
        source={"wall", "door"},
        overlay=bim.Style(opacity=1, visible=True),
    )
    assert view.resolve() == bim.presets.default.resolve()
    view.overlay = bim.Style(
        view.overlay,
        bim.Style(opacity=0, background="blue"),
        bim.presets.hidden @ "wall",
    )
    view.resolve("wall").clear()
    assert view.resolve("wall") == {"opacity": 0, "visible": False}
    assert view.resolve("door") == {"opacity": 0, "visible": True}
    assert view.resolve() == {"background": "blue"}


def test_view_rejects_unknown_attributes_and_non_style_values():
    view = bim.View()
    assert not hasattr(view, "overlays")
    with pytest.raises(AttributeError):
        view.overlays = {}
    with pytest.raises(TypeError):
        view.overlay = "wall"
    with pytest.raises(TypeError):
        view.overlay = (bim.presets.hidden, "wall")
    with pytest.raises(TypeError):
        view.overlay = 42


@pytest.mark.parametrize(
    "value", [(), (bim.presets.hidden,), [bim.presets.visible]]
)
def test_layers_require_explicit_composition(value):
    with pytest.raises(TypeError):
        bim.View(overlay=value)
    with pytest.raises(TypeError):
        bim.View(style=value)
    view = bim.View()
    with pytest.raises(TypeError):
        view.style = value
    with pytest.raises(TypeError):
        view.overlay = value
    assert view.overlay.empty and view.style.empty


def test_overlays_are_temporary_and_do_not_change_other_views():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    plan = bim.View(overlay=paper)
    plan.overlay = bim.Style(paper, night)
    section = bim.View(overlay=paper)
    left, right = plan.show(), section.show()
    paper.background = "orange"
    assert left.colors == ["black", "black"]
    assert right.colors == ["white", "orange"]
    plan.close()
    assert not consumers(night)
    night.background = "blue"
    assert plan.resolve() == {"background": "blue"}
    reopened = plan.show()
    plan.overlay = paper
    assert plan.overlay is paper
    assert reopened.colors == ["blue", "orange"]
    assert right.colors == ["white", "orange"]


def test_shared_occurrences_resolve_in_order_and_notify_once():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(overlay=paper)
    view.overlay = bim.Style(paper, night, paper)
    viewport = view.show()
    paper.background = "red"
    assert viewport.colors == ["white", "red"]
    view.overlay = bim.Style(paper, night)
    assert viewport.colors == ["white", "red", "black"]
    view.overlay = paper
    assert viewport.colors == ["white", "red", "black", "red"]
    del view.overlay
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


def test_replacing_overlay_tracks_only_current_sources():
    old = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(overlay=bim.Style(old, night))
    viewport = view.show()
    tint = bim.Style(background="blue")
    view.overlay = tint
    for invalid in (1, "wall"):
        with pytest.raises(TypeError):
            view.overlay = invalid
    assert view.overlay is tint
    old.background = "red"
    night.background = "red"
    tint.background = "green"
    del view.overlay
    assert viewport.colors == [
        "black",
        "blue",
        "green",
        bim.presets.default.background,
    ]


def test_dropping_an_occurrence_unsubscribes_only_that_view():
    paper = bim.Style(background="white")
    review = bim.Style(paper)
    plan, section = bim.View(), bim.View()
    plan.overlay = section.overlay = review
    left, right = plan.show(), section.show()
    del plan.overlay
    assert plan.overlay.empty and plan.overlay is not review
    paper.background = "blue"
    assert left.colors == ["white", bim.presets.default.background]
    assert right.colors == ["white", "blue"]
    assert consumers(review) == {section}
    assert consumers(paper) == {section}


def test_style_assignment_and_deletion_update_live_sources():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View()
    viewport = view.show()
    overlay = view.overlay = bim.Style(paper, night)
    assert view.overlay.sources == (paper, night)
    del view.overlay
    assert view.overlay.empty
    assert view.overlay is not overlay
    assert overlay.sources == (paper, night)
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
    view = bim.View(source="wall", overlay=paper)
    viewport = view.show()
    view.source = ["wall", "wall"]
    view.overlay = paper
    del view.overlay
    del view.exclude
    assert viewport.colors == [bim.presets.default.background]


def test_distinct_styles_with_equal_declarations_switch_subscriptions():
    first = bim.Style(background="white")
    second = bim.Style(background="white")
    view = bim.View(overlay=first)
    viewport = view.show()
    view.overlay = second
    first.background = "red"
    second.background = "blue"
    assert viewport.colors == ["white", "white", "blue"]


def test_content_changes_refresh_without_rebuilding_dependencies(monkeypatch):
    def unexpected_dependencies(self):
        pytest.fail("Content changes cannot affect style subscriptions")

    view = bim.View(overlay=bim.Style())
    viewport = view.show()
    monkeypatch.setattr(bim.View, "_bind_layers", unexpected_dependencies)
    assert viewport.colors == [bim.presets.default.background]
    view.source = {"w1"}
    assert len(viewport.colors) == 2
    view.exclude = {"w1"}
    assert len(viewport.colors) == 3
    del view.exclude
    assert len(viewport.colors) == 4
    view.close()


def test_view_repr_shows_composition_and_open_state():
    study = bim.Style(bim.presets.ghost, bim.presets.hidden)
    view = bim.View(source={"w1", "w2"}, exclude={"w2"}, overlay=study)
    prefix = (
        f"View(source=2, exclude=1, style=Style(), overlay={study!r}, open="
    )
    assert repr(view) == prefix + "False)"
    port = view.show()
    assert repr(view) == prefix + "True)"
    port.close()
    assert repr(view) == prefix + "False)"


def test_style_does_not_keep_observers_alive():
    style = bim.Style()
    view = bim.View(overlay=style)
    view.show()
    ref = weakref.ref(view)
    del view
    gc.collect()
    assert ref() is None
    assert not consumers(style)


def test_failure_does_not_undo_a_declaration_or_skip_other_views():
    style = bim.Style()
    bad, good = bim.View(overlay=style).show(), bim.View(overlay=style).show()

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
    class Paper(bim.Style):
        pass

    paper = Paper(background="white")
    plan = bim.View(overlay=paper)
    left = plan.show()
    detail = bim.Style(paper, background="black")
    section = bim.View(overlay=detail)
    right = section.show()
    detail.background = "blue"
    assert left.colors == ["white"]
    assert right.colors == ["black", "blue"]
    section.close()
    paper.background = "red"
    assert left.colors == ["white", "red"]
    assert right.colors == ["black", "blue"]
    plan.close()


def test_deleting_overlay_restores_default_and_detaches_sources():
    paper = bim.Style(background="white")
    ink = bim.Style(background="black")
    view = bim.View(overlay=bim.Style(paper, ink))
    viewport = view.show()
    del view.overlay
    assert view.overlay.empty
    assert view.resolve() == bim.presets.default.resolve()
    paper.background = "red"
    ink.background = "blue"
    assert viewport.colors == ["black", bim.presets.default.background]
    view.close()


def test_composition_keeps_scopes_and_local_precedence():
    glass = bim.Style(opacity=0.4)
    floor = {"window", "door"}
    study = bim.Style(
        glass @ "window", bim.presets.hidden @ "roof", background="blue"
    )
    plan = bim.Style(study) @ floor
    assert study.resolve() == {"background": "blue"}
    assert plan.resolve() == {}
    assert plan.style.opacity is None
    assert plan.resolve("window") == {"opacity": 0.4}
    assert plan.resolve("roof") == {}
    plan.style.opacity = 1
    assert plan.resolve("door") == {"opacity": 1}
    assert plan.resolve("roof") == {}
    glass.opacity = 0.2
    del plan.style.opacity
    assert plan.resolve("window") == {"opacity": 0.2}
    assert plan.resolve("door") == {}


def test_deep_composition_keeps_live_sources_without_recursion():
    base = bim.Style(opacity=0.3)
    study = base
    for _ in range(1200):
        study = bim.Style(study, bim.presets.visible)
    view = bim.View(source="wall", overlay=study)
    assert view.overlay is study
    assert "..." in repr(view)
    port = view.show()
    base.opacity = 0.6
    assert len(port.colors) == 2
    assert study.opacity == view.resolve("wall")["opacity"] == 0.6
    assert view.resolve("wall")["visible"] is True
    view.close()


def test_nested_sources_refresh_once_and_keep_precedence():
    base = bim.Style(opacity=0.2)
    middle = bim.Style(base, bim.presets.ghost)
    view = bim.View(source="w", overlay=bim.Style(middle, base))
    port = view.show()
    assert view.resolve("w") == {"opacity": 0.2}
    base.opacity = 0.1
    assert len(port.colors) == 2
    assert view.resolve("w")["opacity"] == 0.1
    middle.visible = False
    assert len(port.colors) == 3
    assert view.resolve("w")["visible"] is False
    view.close()
    assert not consumers(middle) and not consumers(base)


@pytest.mark.parametrize("layer", ["style", "overlay"])
def test_nested_linked_scope_refreshes_the_open_view(layer):
    study = bim.Style(bim.presets.ghost, bim.presets.hidden @ bim.selection)
    view = bim.View(source="wall", **{layer: study})
    port = view.show()
    try:
        assert view.resolve("wall") == {"opacity": 0.3}
        # Only the nested scope changes, not the view's content.
        bim.selection.set("outside")
        assert len(port.colors) == 2
        bim.selection.set("wall")
        assert view.resolve("wall")["visible"] is False
        assert len(port.colors) == 3
    finally:
        view.close()
        bim.selection.set()


def test_fresh_layers_are_distinct_empty_local_styles_and_editable_directly():
    view = bim.View(source="wall")
    assert view.style.empty and view.overlay.empty
    assert view.style is not view.overlay
    assert view.style.name is None and view.overlay.name is None
    assert view.style in bim.styles and view.overlay in bim.styles
    assert (
        view.resolve(None) == view.resolve() == bim.presets.default.resolve()
    )
    assert view.explain(None) == view.explain()
    assert "style=Style(), overlay=Style()" in repr(view)
    port = view.show()
    try:
        view.style.background = "black"
        assert port.colors[-1] == "black"
        view.overlay.background = "white"
        assert port.colors[-1] == "white"
        del view.overlay
        assert view.overlay.empty
        assert port.colors[-1] == "black"
        view.overlay.background = "red"
        assert port.colors[-1] == "red"
    finally:
        view.close()


def test_resetting_a_layer_detaches_shared_styles_without_clearing_them():
    paper = bim.Style(background="blue")
    other = bim.View(style=paper)
    view = bim.View(style=paper, overlay=paper)
    view.overlay = None
    assert view.overlay.empty and view.overlay is not paper
    assert view in bim.users(paper)
    assert view.resolve() == {"background": "blue"}
    del view.style
    assert view.style.empty and view.style is not paper
    assert view not in bim.users(paper)
    assert view.resolve() == bim.presets.default.resolve()
    assert paper.background == "blue"
    assert other.style is paper
    assert other.resolve() == {"background": "blue"}
    assert view.style is not view.overlay


def test_shared_style_keeps_each_selection_until_the_layer_is_replaced(
    monkeypatch,
):
    import ifcopenshell as ifc

    # Only a change to a bound selection can trigger a redraw here.
    unrelated = ifc.file(schema="IFC4")
    left, right = [], []

    def first():
        return left

    def second():
        return right

    paint = bim.Style()
    study = bim.Style(paint @ first, paint @ second)
    view = bim.View(source="wall", overlay=study)
    port = view.show()
    try:
        with monkeypatch.context() as patch:

            def unexpected_scan(self):
                pytest.fail("Membership and value changes preserve sources")

            patch.setattr(_style, "dependencies", unexpected_scan)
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

        assert view._dependencies.selections == {
            s.selection for s in study.sources
        }
        view.overlay = paint @ first
        assert view._dependencies.selections == {view.overlay.selection}
        assert view in consumers(paint)
        right.append("wall")
        bim.update(unrelated)
        assert len(port.colors) == 7
        del view.overlay
        assert not view._dependencies.selections
        assert view not in consumers(paint)
    finally:
        view.close()


def test_reopening_observes_the_new_layer_and_drops_old_cursor_links():
    active = bim.presets.ghost @ bim.selection
    view = bim.View(source="wall", overlay=active)
    try:
        view.show()
        view.close()
        assert view._dependencies.selections == {active.selection}
        view.overlay = bim.Style()
        assert not view._dependencies.selections
        port = view.show()
        bim.selection.set("outside")
        assert len(port.colors) == 1
        view.overlay = active
        bim.selection.set("other")
        assert len(port.colors) == 3
        del view.overlay
        bim.selection.set("outside")
        assert len(port.colors) == 4
    finally:
        view.close()
        bim.selection.set()


def test_rejected_high_priority_path_does_not_hide_shared_defaults():
    red = bim.Style(color="red", opacity=0.5)
    blue = bim.Style(color="blue")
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
    base = bim.Style(background="white")
    local = bim.Style(base, background="black")
    first = bim.View(style=local).show()
    second = bim.View(style=local).show()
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
    base = bim.Style(background="white", opacity=0.4)
    lower = bim.Style(base, color="red")
    upper = bim.Style(base @ "wall", bim.presets.hidden @ "door")
    view = bim.View(source=("wall", "door"), style=lower, overlay=upper)
    combined = bim.Style(bim.presets.default, lower, upper)
    assert view.resolve() == combined.resolve()
    for element in view.source:
        assert view.resolve(element) == combined.resolve(element)
    view.style = view.overlay
    screen = view.show()
    del view.overlay
    base.opacity = 0.8
    assert len(screen.colors) == 3
    assert view.resolve("wall")["opacity"] == 0.8
    view.close()
