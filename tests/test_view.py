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


def test_shared_styles_notify_once_even_when_overridden_or_repeated():
    base = bim.Style(background="white")
    review = base + bim.styles.visible().on("wall")
    a, b = bim.View(style=review), bim.View(style=review + base)
    left, right = a.show(), b.show()
    base.background = "blue"
    assert left.colors == right.colors == ["white", "blue"]
    review.background = "red"
    assert left.colors == ["white", "blue", "red"]
    assert right.colors == ["white", "blue", "blue"]
    a.style = bim.styles.hidden()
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
    review += night
    assert a.style is b.style and a.style is not review
    assert left.colors == right.colors == ["white"]
    a.style += night
    assert left.colors == ["white", "black"]
    night.background = "blue"
    assert left.colors == ["white", "black", "blue"]
    assert right.colors == ["white"]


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
