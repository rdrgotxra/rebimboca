"""Test view lifetime and observation without a renderer or window."""

import gc
import sys
import weakref
from types import SimpleNamespace

import pytest

import rebimboca as bim


class FakeViewport:
    def __init__(self, effects, *, on_close):
        self.colors = [effects.get("background")]
        self.on_close = on_close

    def show(self):
        return self

    def update(self, effects):
        self.colors.append(effects.get("background"))

    def close(self):
        self.on_close(self)


@pytest.fixture(autouse=True)
def fake_viewport(monkeypatch):
    module = SimpleNamespace(Viewport=FakeViewport)
    monkeypatch.setitem(sys.modules, "rebimboca._viewport", module)


def test_view_keeps_its_definition_without_a_viewport():
    view = bim.View()
    assert view.style is not bim.View().style
    assert not view.style._observers
    with pytest.raises(AttributeError):
        view.background = "red"
    first = view.show()
    assert first.colors == [None]
    assert view.show() is first
    first.close()
    assert not view.style._observers
    view.close()
    view.style.background = "blue"
    assert first.colors == [None]
    second = view.show()
    assert second is not first
    assert second.colors == ["blue"]
    view.close()
    assert not view.style._observers


def test_closed_view_resolves_scoped_overlay_without_graphical_defaults():
    base = bim.Style(visible=False, opacity=0.8)
    view = bim.View(style=base)
    assert view.overlay is None
    assert view.resolve() == {}
    view.overlay = bim.Style(opacity=0.3) @ {"wall"}
    assert view.resolve("wall") == {"visible": False, "opacity": 0.3}
    assert view.resolve("door") == {"visible": False, "opacity": 0.8}
    view.overlay.visible = True
    assert view.resolve("wall") == {"visible": True, "opacity": 0.3}
    assert not base._observers and not view.overlay._observers
    del view.overlay
    assert view.style is base
    assert view.resolve("wall") == base.resolve("wall")


def test_overlay_is_temporary_and_does_not_change_other_views():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    plan = bim.View(style=paper, overlay=night)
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
    del plan.overlay
    assert plan.style is paper and plan.overlay is None
    assert reopened.colors == ["blue", "orange"]
    assert right.colors == ["white", "orange"]


def test_specialized_overlay_follows_the_base_after_local_deletion():
    paper = bim.Style(background="white")
    view = bim.View(style=paper)
    viewport = view.show()
    view.overlay = paper(background="black")
    assert paper.background == "white"
    paper.background = "orange"
    assert viewport.colors == ["white", "black", "black"]
    del view.overlay.background
    assert viewport.colors[-1] == "orange"
    paper.background = "blue"
    assert viewport.colors == ["white", "black", "black", "orange", "blue"]


def test_shared_overlay_wins_in_order_but_notifies_only_once():
    a = bim.Style(background="white")
    b = bim.Style(background="black")
    base = a | b
    view = bim.View(style=base)
    viewport = view.show()
    view.overlay = a
    a.background = "red"
    assert viewport.colors == ["black", "white", "red"]
    del view.overlay
    del b.background
    a.background = "blue"
    assert viewport.colors[-3:] == ["black", "red", "blue"]
    view.overlay = base
    del view.overlay
    a.background = "orange"
    assert viewport.colors[-1] == "orange"


def test_replacing_either_style_tracks_only_current_sources():
    old = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(style=old, overlay=night)
    viewport = view.show()
    overlay = bim.Style(background="blue") | bim.Style()
    view.overlay = overlay
    view.style = bim.Style(background="orange")
    for invalid in (1, None):
        with pytest.raises(TypeError, match="overlay"):
            view.overlay = invalid
    assert view.overlay is overlay
    old.background = "red"
    night.background = "red"
    overlay.background = "green"
    del view.overlay
    assert viewport.colors == ["black", "blue", "blue", "green", "orange"]


def test_shared_styles_notify_once_even_when_overridden_or_repeated():
    base = bim.Style(background="white")
    review = base | bim.visible @ "wall"
    a, b = bim.View(style=review), bim.View(style=review | base)
    left, right = a.show(), b.show()
    base.background = "blue"
    assert left.colors == right.colors == ["white", "blue"]
    review.background = "red"
    assert left.colors == ["white", "blue", "red"]
    assert right.colors == ["white", "blue", "blue"]
    a.style = bim.hidden
    assert left.colors[-1] is None
    with pytest.raises(TypeError):
        b.style = 1
    with pytest.raises(ValueError):
        base.background = "invalid"
    del base.background
    del base.background
    assert right.colors == ["white", "blue", "blue", "red"]
    review.visible = False
    assert right.colors == ["white", "blue", "blue", "red", "red"]
    assert left.colors == ["white", "blue", "red", None]


def test_augmented_assignment_rebinds_only_its_target():
    review = bim.Style(background="white")
    a, b = bim.View(style=review), bim.View(style=review)
    left, right = a.show(), b.show()
    night = bim.Style(background="black")
    review |= night
    assert a.style is b.style and a.style is not review
    assert left.colors == right.colors == ["white"]
    a.style |= night
    assert left.colors == ["white", "black"]
    night.background = "blue"
    assert left.colors == ["white", "black", "blue"]
    assert right.colors == ["white"]


def test_shared_preset_notifies_each_view_once_per_edit_and_deletion():
    original = bim.ghost.opacity
    plan = bim.View(style=bim.ghost, overlay=bim.ghost @ "wall")
    section = bim.View(overlay=bim.ghost @ "door")
    left, right = plan.show(), section.show()
    try:
        bim.ghost.opacity = 0.2
        assert (
            plan.resolve("wall") == section.resolve("door") == {"opacity": 0.2}
        )
        assert len(left.colors) == len(right.colors) == 2
        del bim.ghost.opacity
        assert plan.resolve("wall") == section.resolve("door") == {}
        assert len(left.colors) == len(right.colors) == 3
    finally:
        plan.close()
        section.close()
        bim.ghost.opacity = original


def test_overlay_union_rebinds_without_mutating_the_shared_preset():
    view = bim.View(overlay=bim.hidden)
    view.overlay |= bim.visible @ "wall"
    assert view.resolve("wall") == {"visible": True}
    assert view.resolve("door") == {"visible": False}
    assert bim.hidden.resolve("wall") == {"visible": False}
    del view.overlay
    with pytest.raises(TypeError, match="overlay"):
        view.overlay = None
    assert view.overlay is None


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
