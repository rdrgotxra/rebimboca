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


def test_closed_views_keep_independent_studies_on_a_shared_base():
    walls = {"w1", "w2"}
    paper = bim.Style(background="ivory", opacity=0.8)
    night = bim.Style(background="#263648", opacity=0.6)
    ghost = bim.Style(opacity=0.3)
    plan = bim.View(style=paper)
    section = bim.View(style=paper)
    layers = plan.overlays
    assert layers.enabled and not layers
    layers[10] = ghost @ walls
    layers[20] = bim.Style(opacity=0.5) @ {"w1"}
    layers[15] = bim.hidden @ walls
    assert plan.resolve() == {"background": "ivory"}
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    assert plan.resolve("w2") == {"opacity": 0.3, "visible": False}
    assert plan.resolve("door") == {"opacity": 0.8}
    assert section.resolve("w1") == {"opacity": 0.8}
    assert not section.overlays and not paper._observers
    assert not ghost._observers and not layers[10]._observers

    layers[10].opacity = 0.1
    ghost.opacity = 0.4
    assert plan.resolve("w2")["opacity"] == 0.1
    del layers[10].opacity
    assert plan.resolve("w2")["opacity"] == 0.4

    layers.enabled = False
    plan.style = night
    assert plan.overlays is layers
    assert plan.resolve("w1") == {"opacity": 0.6}
    layers.enabled = True
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    top = layers.pop(20)
    assert plan.resolve("w1")["opacity"] == 0.4
    layers[20] = top
    layers.clear()
    assert plan.style is night
    assert plan.resolve("w1") == {"opacity": 0.6}
    assert section.style is paper


def test_priority_is_numeric_and_replacement_keeps_other_keys():
    view = bim.View()
    layers = view.overlays
    a, b, c = (bim.Style(opacity=x) for x in (0.3, 0.5, 0.1))
    layers[10], layers[20], layers[15] = a, b, c
    assert list(layers.items()) == [(10, a), (15, c), (20, b)]
    assert view.resolve("wall") == {"opacity": 0.5}
    del layers[20]
    assert view.resolve("wall") == {"opacity": 0.1}
    layers[20] = b
    replacement = bim.Style(opacity=0)
    layers[15] = replacement
    assert list(layers) == [10, 15, 20]
    assert layers.pop(15) is replacement
    assert list(layers.items()) == [(10, a), (20, b)]
    with pytest.raises(KeyError):
        layers[15]
    with pytest.raises(KeyError):
        del layers[15]
    with pytest.raises(KeyError):
        layers.pop(15)


def test_resolution_is_fresh_and_preserves_zero_and_false():
    view = bim.View(style=bim.Style(opacity=1, visible=True))
    assert view.resolve() == {}
    view.overlays[0] = bim.hidden @ "wall"
    view.overlays[-1] = bim.Style(opacity=0, background="blue")
    assert list(view.overlays) == [-1, 0]
    view.resolve("wall").clear()
    assert view.resolve("wall") == {"opacity": 0, "visible": False}
    assert view.resolve("door") == {"opacity": 0, "visible": True}
    assert view.resolve() == {"background": "blue"}


def test_view_rejects_singular_overlay_and_collection_replacement():
    view = bim.View()
    with pytest.raises(TypeError):
        bim.View(overlay=bim.hidden)
    with pytest.raises(AttributeError):
        view.overlay = bim.hidden
    with pytest.raises(AttributeError):
        view.overlays = {}


@pytest.mark.parametrize("invalid", [True, False, 1.0, "1", None])
def test_invalid_priorities_cannot_alias_integer_keys(invalid):
    layers = bim.View().overlays
    layers[0] = layers[1] = bim.hidden
    with pytest.raises(TypeError):
        layers[invalid] = bim.visible
    with pytest.raises(TypeError):
        layers[invalid]
    with pytest.raises(TypeError):
        del layers[invalid]
    with pytest.raises(TypeError):
        layers.pop(invalid)
    assert layers == {0: bim.hidden, 1: bim.hidden}


def test_overlay_is_temporary_and_does_not_change_other_views():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    plan = bim.View(style=paper)
    plan.overlays[10] = night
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
    del plan.overlays[10]
    assert plan.style is paper and not plan.overlays
    assert reopened.colors == ["blue", "orange"]
    assert right.colors == ["white", "orange"]


def test_shared_occurrences_resolve_in_order_and_notify_once():
    paper = bim.Style(background="white")
    view = bim.View(style=paper)
    view.overlays[5] = paper
    view.overlays[10] = bim.Style(background="black")
    view.overlays[20] = paper
    viewport = view.show()
    paper.background = "red"
    assert viewport.colors == ["white", "red"]
    del view.overlays[20]
    del view.overlays[10]
    del view.overlays[5]
    paper.background = "blue"
    assert viewport.colors == ["white", "red", "black", "red", "red", "blue"]


def test_disabled_edits_and_clear_preserve_current_base_and_enabled_flag():
    paper = bim.Style(background="white")
    view = bim.View(style=paper)
    layers = view.overlays
    layers[10] = paper(background="black")
    viewport = view.show()
    layers[10] = layers[10]
    layers.enabled = True
    layers.enabled = False
    layers.enabled = False
    assert not layers[10]._observers
    paper.background = "red"
    view.style = bim.Style(background="blue")
    layers[20] = bim.Style(background="green")
    layers[20].background = "orange"
    del layers[10].background
    paper.background = "yellow"
    assert viewport.colors == ["black", "white", "red", "blue"]
    layers.enabled = True
    del layers[20].background
    paper.background = "black"
    layers.clear()
    layers.clear()
    assert viewport.colors[4:] == ["orange", "yellow", "black", "blue"]
    assert not paper._observers
    layers.enabled = False
    layers[10] = paper
    layers.clear()
    assert not layers and not layers.enabled


def test_replacing_either_style_tracks_only_valid_current_sources():
    old = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(style=old)
    view.overlays[10] = night
    viewport = view.show()
    overlay = bim.Style(background="blue")
    view.overlays[10] = overlay
    view.style = bim.Style(background="orange")
    for invalid in (1, None):
        with pytest.raises(TypeError):
            view.overlays[10] = invalid
        with pytest.raises(TypeError):
            view.style = invalid
        with pytest.raises(TypeError):
            view.overlays.enabled = invalid
    assert view.overlays[10] is overlay
    old.background = "red"
    night.background = "red"
    overlay.background = "green"
    del view.overlays[10]
    assert viewport.colors == ["black", "blue", "blue", "green", "orange"]


def test_shared_preset_and_separate_specializations_notify_once():
    original = bim.ghost.opacity
    plan, section = bim.View(), bim.View()
    plan.overlays[10] = section.overlays[10] = bim.ghost
    left, right = plan.show(), section.show()
    try:
        plan.overlays[10].opacity = 0.2
        assert section.resolve("wall") == {"opacity": 0.2}
        plan.overlays[20] = bim.ghost @ "wall"
        section.overlays[20] = bim.ghost @ "wall"
        plan.overlays[20].opacity = 0.1
        assert section.resolve("wall") == {"opacity": 0.2}
        del bim.ghost.opacity
        assert plan.resolve("wall") == {"opacity": 0.1}
        assert section.resolve("wall") == {}
        assert len(left.colors) == 5 and len(right.colors) == 4
    finally:
        plan.close()
        section.close()
        bim.ghost.opacity = original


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


def test_shared_specialization_keeps_its_source_after_partial_removal():
    paper = bim.Style(background="white")
    middle = paper()
    review = middle()
    plan, section = bim.View(), bim.View()
    plan.overlays[10] = section.overlays[10] = review
    plan.overlays[20] = middle
    left, right = plan.show(), section.show()
    middle.background = "red"
    plan.overlays.pop(20)
    section.overlays[10].background = "black"
    paper.background = "blue"
    del review.background
    del middle.background
    assert left.colors == [
        "white",
        "red",
        "red",
        "black",
        "black",
        "red",
        "blue",
    ]
    assert right.colors == ["white", "red", "black", "black", "red", "blue"]


def test_source_edits_do_not_change_precedence_or_override_scope():
    base = bim.Style(visible=False, opacity=0.3)
    view = bim.View(style=base)
    view.overlays[10] = bim.visible @ {"wall_1", "wall_2"}
    floor = bim.Style(opacity=0.7)
    view.overlays[20] = floor @ {"wall_1", "slab_1"}
    base.opacity = 0.4
    assert view.resolve("wall_1") == {"visible": True, "opacity": 0.7}
    assert view.resolve("wall_2") == {"visible": True, "opacity": 0.4}
    assert view.resolve("slab_1") == {"visible": False, "opacity": 0.7}
    del floor.opacity
    assert view.resolve("wall_1") == {"visible": True, "opacity": 0.4}
