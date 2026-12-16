"""Test view lifetime and observation without a renderer or window."""

import gc
import sys
import weakref
from types import SimpleNamespace

import numpy as np
import pytest

import rebimboca as bim


class FakeViewport:
    def __init__(self, effects, *, on_close):
        self.colors = [effects.get("background")]
        self.syncs = []
        self.on_close = on_close

    def show(self):
        return self

    def update(self, effects):
        self.colors.append(effects.get("background"))

    def sync(self, models, rules):
        self.syncs.append((len(models), len(rules)))

    def close(self):
        self.on_close(self)


@pytest.fixture(autouse=True)
def fake_viewport(monkeypatch):
    module = SimpleNamespace(Viewport=FakeViewport)
    monkeypatch.setitem(sys.modules, "rebimboca._viewport", module)


def test_view_keeps_its_definition_without_a_viewport():
    paper = bim.Style()
    view = bim.View(base=paper)
    assert view.base == (paper,)
    assert bim.View().base == () and bim.View().overlay == ()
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


def test_views_share_a_base_and_keep_independent_overlays():
    walls = {"w1", "w2"}
    paper = bim.Style(background="ivory", opacity=0.8)
    faint = bim.Style(opacity=0.3)
    plan = bim.View(base=paper)
    section = bim.View(base=paper)
    plan.overlay = (
        faint @ walls,
        bim.Style(opacity=0.5) @ {"w1"},
        bim.hidden @ walls,
    )
    assert plan.resolve() == {"background": "ivory"}
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    assert plan.resolve("w2") == {"opacity": 0.3, "visible": False}
    assert plan.resolve("door") == {"opacity": 0.8}
    assert section.resolve("w1") == {"opacity": 0.8}
    assert section.overlay == () and not paper._observers
    assert not faint._observers and not plan.overlay[0]._observers

    plan.overlay[0].opacity = 0.1
    faint.opacity = 0.4
    assert plan.resolve("w2")["opacity"] == 0.1
    del plan.overlay[0].opacity
    assert plan.resolve("w2")["opacity"] == 0.4

    saved = plan.overlay
    plan.overlay = ()
    plan.base = bim.Style(background="#263648", opacity=0.6)
    assert plan.resolve("w1") == {"opacity": 0.6}
    plan.overlay = saved
    assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
    plan.overlay = ()
    assert plan.resolve("w1") == {"opacity": 0.6}
    assert section.resolve("w1") == {"opacity": 0.8}


def test_resolution_is_fresh_and_preserves_zero_and_false():
    view = bim.View(base=bim.Style(opacity=1, visible=True))
    assert view.resolve() == {}
    view.overlay = (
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


def test_overlays_are_temporary_and_do_not_change_other_views():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    plan = bim.View(base=paper)
    plan.overlay = night
    section = bim.View(base=paper)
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
    assert plan.base == (paper,) and plan.overlay == ()
    assert reopened.colors == ["blue", "orange"]
    assert right.colors == ["white", "orange"]


def test_shared_occurrences_resolve_in_order_and_notify_once():
    paper = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(base=paper)
    view.overlay = (paper, night, paper)
    viewport = view.show()
    paper.background = "red"
    assert viewport.colors == ["white", "red"]
    view.overlay = (paper, night)
    assert viewport.colors == ["white", "red", "black"]
    view.overlay = (paper,)
    assert viewport.colors == ["white", "red", "black", "red"]
    view.overlay = ()
    assert viewport.colors == ["white", "red", "black", "red", "red"]
    paper.background = "blue"
    assert viewport.colors == ["white", "red", "black", "red", "red", "blue"]


def test_replacing_sequences_tracks_only_current_sources():
    old = bim.Style(background="white")
    night = bim.Style(background="black")
    view = bim.View(base=old)
    view.overlay = night
    viewport = view.show()
    tint = bim.Style(background="blue")
    view.overlay = tint
    view.base = bim.Style(background="orange")
    for invalid in (1, None, "wall"):
        with pytest.raises(TypeError):
            view.overlay = invalid
        with pytest.raises(TypeError):
            view.base = invalid
    assert view.overlay == (tint,)
    old.background = "red"
    night.background = "red"
    tint.background = "green"
    del view.overlay
    assert viewport.colors == ["black", "blue", "blue", "green", "orange"]


def test_dropping_an_occurrence_unsubscribes_only_that_view():
    paper = bim.Style(background="white")
    review = paper()
    plan, section = bim.View(), bim.View()
    plan.overlay = section.overlay = review
    left, right = plan.show(), section.show()
    plan.overlay = ()
    paper.background = "blue"
    assert left.colors == ["white", None]
    assert right.colors == ["white", "blue"]
    assert set(review._observers) == {section}
    assert set(paper._observers) == {section}


def test_view_repr_summarizes_counts_and_open_state():
    paper = bim.Style()
    view = bim.View(base=(paper, bim.ghost), overlay=bim.hidden)
    assert repr(view) == "View(base=2, overlay=1, open=False)"
    view.show()
    assert repr(view) == "View(base=2, overlay=1, open=True)"
    view.close()
    assert repr(view) == "View(base=2, overlay=1, open=False)"


def test_style_does_not_keep_observers_alive():
    style = bim.Style()
    view = bim.View(base=style)
    view.show()
    ref = weakref.ref(view)
    del view
    gc.collect()
    assert ref() is None
    assert not style._observers


def test_failure_does_not_undo_a_declaration_or_skip_other_views():
    style = bim.Style()
    bad, good = bim.View(base=style).show(), bim.View(base=style).show()

    def fail(color):
        raise RuntimeError("cannot draw")

    bad.update = fail
    with pytest.raises(RuntimeError, match="cannot draw"):
        style.background = "red"
    assert style.background == "red"
    assert good.colors == [None, "red"]
    bad.close()
    good.close()


def _model():
    positions = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
    return bim.Model(
        positions,
        np.array([[0, 1, 2]], dtype=np.uint32),
        np.array([0], dtype=np.int32),
    )


def test_view_follows_the_shared_model_registry():
    view = bim.View()
    viewport = view.show()
    assert viewport.syncs == [(0, 0)]
    model = _model()
    bim.models.add(model)
    assert viewport.syncs[-1][0] == 1
    bim.models.remove(model)
    assert viewport.syncs[-1][0] == 0
    view.close()
    assert not bim.models._observers
