"""Test view lifetime and observation without a renderer or window."""

import gc
import sys
import weakref
from types import SimpleNamespace

import pytest

import rebimboca as bim


class FakeViewport:
    def __init__(self, view, *, on_close):
        self.colors = [view.resolve().get("background")]
        self.on_close = on_close

    def show(self):
        return self

    def update(self, view):
        self.colors.append(view.resolve().get("background"))

    def close(self):
        self.on_close(self)


@pytest.fixture(autouse=True)
def fake_viewport(monkeypatch):
    module = SimpleNamespace(Viewport=FakeViewport)
    monkeypatch.setitem(sys.modules, "rebimboca._viewport", module)


def test_selection_propagates_a_single_failure_after_refreshing_peers():
    first = bim.View(source="wall")
    second = bim.View(source="wall")
    bad = first.show()
    good = second.show()

    def fail(view):
        raise RuntimeError("cannot select")

    bad.update = fail
    try:
        with pytest.raises(RuntimeError, match="cannot select"):
            bim.select("wall")
        assert len(good.colors) == 2
    finally:
        first.close()
        second.close()
        bim.select()


def test_default_style_is_live_and_can_be_replaced_or_omitted():
    default = bim.styles.default
    original = default.background
    view = bim.View(source="wall")
    local = bim.View(style=bim.Style(default, background="black"))
    bare = bim.View(style=bim.Style())
    assert view.resolve("wall") == {}
    assert bare.resolve() == {}
    viewport = view.show()
    try:
        default.background = "ivory"
        assert viewport.colors == [original, "ivory"]
        assert local.resolve() == {"background": "black"}
        assert bare.resolve() == {}
    finally:
        view.close()
        default.background = original


def test_view_keeps_its_definition_without_a_viewport():
    paper = bim.Style()
    view = bim.View(style=paper)
    assert view.style is paper
    empty = bim.View()
    assert empty.style is bim.styles.default and empty.overlay.sources == ()
    assert empty.source == frozenset() and empty.exclude == frozenset()
    assert not paper._observers
    with pytest.raises(AttributeError):
        view.background = "red"
    first = view.show()
    assert first.colors == [None]
    assert view.show() is first
    first.close()
    assert not paper._observers
    view.close()
    paper.background = "blue"
    assert first.colors == [None]
    second = view.show()
    assert second is not first
    assert second.colors == ["blue"]
    view.close()
    assert not paper._observers


def test_views_share_a_style_and_keep_independent_overlays():
    walls = {"w1", "w2"}
    paper = bim.Style(background="ivory", opacity=0.8)
    faint = bim.Style(opacity=0.3)
    plan = bim.View(style=paper, source={"w1", "w2", "door"})
    section = bim.View(style=paper, source={"w1", "w2", "door"})
    plan.overlay = bim.Style(
        faint @ walls,
        bim.Style(opacity=0.5) @ {"w1"},
        bim.hidden @ walls,
    )
    assert plan.resolve() == {"background": "ivory"}
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    assert plan.resolve("w2") == {"opacity": 0.3, "visible": False}
    assert plan.resolve("door") == {"opacity": 0.8}
    assert section.resolve("w1") == {"opacity": 0.8}
    assert section.overlay.sources == () and not paper._observers
    assert not faint._observers and not plan.overlay.sources[0]._observers

    plan.overlay.sources[0].opacity = 0.1
    faint.opacity = 0.4
    assert plan.resolve("w1")["opacity"] == 0.5
    assert plan.resolve("w2")["opacity"] == 0.1
    del plan.overlay.sources[0].opacity
    assert plan.resolve("w2")["opacity"] == 0.4

    saved = plan.overlay
    del plan.overlay
    plan.style = bim.Style(background="#263648", opacity=0.6)
    assert plan.resolve("w1") == {"opacity": 0.6}
    plan.overlay = saved
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    del plan.overlay
    assert plan.resolve("w1") == {"opacity": 0.6}
    assert section.resolve("w1") == {"opacity": 0.8}


def test_overlay_contributes_inherited_values_at_its_own_position():
    paper = bim.Style(opacity=0.8)
    accent = bim.Style(opacity=0.5)
    faint = bim.Style(paper, opacity=0.3)
    plan = bim.View(
        source="wall", style=bim.Style(paper, accent), overlay=faint
    )
    assert plan.resolve("wall") == {"opacity": 0.3}
    del faint.opacity
    assert plan.resolve("wall") == {"opacity": 0.8}
    del plan.overlay
    assert plan.resolve("wall") == {"opacity": 0.5}


def test_resolution_is_fresh_and_preserves_zero_and_false():
    view = bim.View(
        source={"wall", "door"},
        style=bim.Style(opacity=1, visible=True),
    )
    assert view.resolve() == {}
    view.overlay = bim.Style(
        bim.Style(opacity=0, background="blue"),
        bim.hidden @ "wall",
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
        view.overlay = (bim.hidden, "wall")
    with pytest.raises(TypeError):
        view.overlay = 42


@pytest.mark.parametrize("value", [(), (bim.hidden,), [bim.visible], None])
def test_layers_require_explicit_composition(value):
    with pytest.raises(TypeError):
        bim.View(style=value)
    view = bim.View()
    with pytest.raises(TypeError):
        view.overlay = value
    assert view.overlay.sources == ()


def test_overlays_are_temporary_and_do_not_change_other_views():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    plan = bim.View(style=paper)
    plan.overlay = night
    section = bim.View(style=paper)
    left, right = plan.show(), section.show()
    paper.background = "orange"
    assert left.colors == ["black", "black"]
    assert right.colors == ["white", "orange"]
    plan.close()
    assert not night._observers
    night.background = "blue"
    assert plan.resolve() == {"background": "blue"}
    reopened = plan.show()
    del plan.overlay
    assert plan.style is paper and plan.overlay.sources == ()
    assert reopened.colors == ["blue", "orange"]
    assert right.colors == ["white", "orange"]


def test_shared_occurrences_resolve_in_order_and_notify_once():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(style=paper)
    view.overlay = bim.Style(paper, night, paper)
    viewport = view.show()
    paper.background = "red"
    assert viewport.colors == ["white", "red"]
    view.overlay = bim.Style(paper, night)
    assert viewport.colors == ["white", "red", "black"]
    view.overlay = paper
    assert viewport.colors == ["white", "red", "black", "red"]
    del view.overlay
    assert viewport.colors == ["white", "red", "black", "red", "red"]
    paper.background = "blue"
    assert viewport.colors == ["white", "red", "black", "red", "red", "blue"]


def test_replacing_sequences_tracks_only_current_sources():
    old = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(style=old)
    view.overlay = night
    viewport = view.show()
    tint = bim.Style(background="blue")
    view.overlay = tint
    view.style = bim.Style(background="orange")
    for invalid in (1, None, "wall"):
        with pytest.raises(TypeError):
            view.overlay = invalid
        with pytest.raises(TypeError):
            view.style = invalid
    assert view.overlay is tint
    old.background = "red"
    night.background = "red"
    tint.background = "green"
    del view.overlay
    assert viewport.colors == ["black", "blue", "blue", "green", "orange"]


def test_dropping_an_occurrence_unsubscribes_only_that_view():
    paper = bim.Style(background="white")
    review = bim.Style(paper)
    plan, section = bim.View(), bim.View()
    plan.overlay = section.overlay = review
    left, right = plan.show(), section.show()
    del plan.overlay
    paper.background = "blue"
    assert left.colors == ["white", bim.styles.default.background]
    assert right.colors == ["white", "blue"]
    assert set(review._observers) == {section}
    assert set(paper._observers) == {section}


def test_style_assignment_and_deletion_update_live_sources():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View()
    viewport = view.show()
    view.style = bim.Style(paper, night)
    assert view.style.sources == (paper, night)
    del view.style
    assert view.style.sources == ()
    paper.background = "red"
    night.background = "blue"
    assert viewport.colors == [bim.styles.default.background, "black", None]
    view.close()


def test_equal_components_and_empty_deletions_do_not_refresh():
    paper = bim.Style()
    view = bim.View(source="wall", style=paper)
    viewport = view.show()
    view.source = ["wall", "wall"]
    view.style = paper
    del view.overlay
    del view.exclude
    assert viewport.colors == [None]


def test_distinct_styles_with_equal_declarations_switch_subscriptions():
    first = bim.Style(background="white")
    second = bim.Style(background="white")
    view = bim.View(style=first)
    viewport = view.show()
    view.style = second
    first.background = "red"
    second.background = "blue"
    assert viewport.colors == ["white", "white", "blue"]


def test_content_changes_refresh_without_rebuilding_dependencies(monkeypatch):
    def unexpected_dependencies(self):
        pytest.fail("Content changes cannot affect style subscriptions")

    view = bim.View(style=bim.Style())
    viewport = view.show()
    monkeypatch.setattr(bim.View, "_dependencies", unexpected_dependencies)
    assert viewport.colors == [None]
    view.source = {"w1"}
    assert len(viewport.colors) == 2
    view.exclude = {"w1"}
    assert len(viewport.colors) == 3
    del view.exclude
    assert len(viewport.colors) == 4
    view.close()


def test_view_repr_shows_composition_and_open_state():
    paper = bim.Style()
    view = bim.View(
        source={"w1", "w2"},
        exclude={"w2"},
        style=bim.Style(paper, bim.ghost),
        overlay=bim.hidden,
    )
    assert repr(view) == (
        "View(source=2, exclude=1, style=Style(Style(), Style(opacity=0.3)), "
        "overlay=Style(visible=False), open=False)"
    )
    view.show()
    assert repr(view) == (
        "View(source=2, exclude=1, style=Style(Style(), Style(opacity=0.3)), "
        "overlay=Style(visible=False), open=True)"
    )
    view.close()
    assert repr(view) == (
        "View(source=2, exclude=1, style=Style(Style(), Style(opacity=0.3)), "
        "overlay=Style(visible=False), open=False)"
    )


def test_style_does_not_keep_observers_alive():
    style = bim.Style()
    view = bim.View(style=style)
    view.show()
    ref = weakref.ref(view)
    del view
    gc.collect()
    assert ref() is None
    assert not style._observers


def test_failure_does_not_undo_a_declaration_or_skip_other_views():
    style = bim.Style()
    bad, good = bim.View(style=style).show(), bim.View(style=style).show()

    def fail(color):
        raise RuntimeError("cannot draw")

    bad.update = fail
    with pytest.raises(RuntimeError, match="cannot draw"):
        style.background = "red"
    assert style.background == "red"
    assert good.colors == [None, "red"]
    bad.close()
    good.close()


def test_specialization_does_not_copy_source_subscriptions():
    class Paper(bim.Style):
        pass

    paper = Paper(background="white")
    plan = bim.View(style=paper)
    left = plan.show()
    detail = bim.Style(paper, background="black")
    section = bim.View(style=detail)
    right = section.show()
    detail.background = "blue"
    assert left.colors == ["white"]
    assert right.colors == ["black", "blue"]
    section.close()
    paper.background = "red"
    assert left.colors == ["white", "red"]
    assert right.colors == ["black", "blue"]
    plan.close()


@pytest.mark.parametrize("attribute", ["style", "overlay"])
def test_deletion_resets_only_one_sequence_and_its_observers(attribute):
    paper = bim.Style(background="white")
    ink = bim.Style(background="black")
    view = bim.View(style=paper, overlay=ink)
    viewport = view.show()
    removed, kept = (paper, ink) if attribute == "style" else (ink, paper)
    delattr(view, attribute)
    assert getattr(view, attribute).resolve() == {}
    assert view.resolve() == {"background": kept.background}
    removed.background = "red"
    kept.background = "blue"
    assert viewport.colors == [
        "black",
        "black" if kept is ink else "white",
        "blue",
    ]
    view.close()


def test_composition_keeps_scopes_and_local_precedence():
    glass = bim.Style(opacity=0.4)
    floor = {"window", "door"}
    study = bim.Style(glass @ "window", bim.hidden @ "roof", background="blue")
    plan = study @ floor
    assert study.resolve() == {"background": "blue"}
    assert plan.resolve() == {}
    assert plan.opacity is None
    assert plan.resolve("window") == {"opacity": 0.4}
    assert plan.resolve("roof") == {}
    plan.opacity = 1
    assert plan.resolve("door") == {"opacity": 1}
    assert plan.resolve("roof") == {}
    glass.opacity = 0.2
    del plan.opacity
    assert plan.resolve("window") == {"opacity": 0.2}
    assert plan.resolve("door") == {}


def test_deep_composition_keeps_live_sources_without_recursion():
    base = bim.Style(opacity=0.3)
    study = base
    for _ in range(1200):
        study = bim.Style(study, bim.visible)
    view = bim.View(source="wall", overlay=study)
    assert view.overlay is study
    assert "..." in repr(view)
    port = view.show()
    base.opacity = 0.6
    assert len(port.colors) == 2
    assert study.opacity == view.resolve("wall")["opacity"] == 0.6
    assert view.explain("wall")["origins"]["opacity"][2] is base
    view.close()


def test_nested_sources_refresh_once_and_keep_the_winning_owner():
    base = bim.Style(opacity=0.2)
    middle = bim.Style(base, bim.ghost)
    view = bim.View(source="w", style=bim.Style(middle, base))
    port = view.show()
    assert view.resolve("w") == {"opacity": 0.2}
    base.opacity = 0.1
    assert len(port.colors) == 2
    assert view.explain("w")["origins"]["opacity"] == ("style", 1, base)
    middle.visible = False
    assert len(port.colors) == 3
    assert view.resolve("w")["visible"] is False
    view.close()
    assert not middle._observers and not base._observers


def test_nested_linked_scope_refreshes_the_open_view():
    study = bim.Style(bim.ghost, bim.hidden @ bim.selection)
    view = bim.View(source="wall", style=study)
    port = view.show()
    try:
        assert view.resolve("wall") == {"opacity": 0.3}
        # Only the nested scope changes, not the view's content.
        bim.select("outside")
        assert len(port.colors) == 2
        bim.select("wall")
        assert view.resolve("wall")["visible"] is False
        assert len(port.colors) == 3
    finally:
        view.close()
        bim.select()


def test_empty_layers_are_independent_and_detach_on_deletion():
    a, b = bim.View(), bim.View()
    old = a.overlay
    del a.overlay
    old.background = "white"
    assert a.overlay.background is None
    a.overlay.background = "blue"
    assert b.overlay.background is None
