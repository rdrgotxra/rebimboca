"""Check the live inventory and its object lifetimes."""

import gc
import weakref
from unittest.mock import Mock

import ifcopenshell
import pytest

import rebimboca as bim
from rebimboca import __main__


def test_view_title_uses_name(monkeypatch):
    from rendercanvas.offscreen import RenderCanvas

    from rebimboca import _presentation, _viewport

    titles = []

    class Canvas(RenderCanvas):
        def __init__(self, *, size, title):
            super().__init__(size=size, title=title)

        def set_title(self, title):
            titles.append(title)

    monkeypatch.setattr(_viewport, "RenderCanvas", Canvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    monkeypatch.setattr(_presentation.gfx, "WgpuRenderer", lambda canvas: None)
    view = bim.View(name="East")
    try:
        view.show()
        assert titles[-1] == "Rebimboca - East"
    finally:
        view.close()


@pytest.mark.parametrize(
    ("items", "create"), [(bim.views, bim.View), (bim.styles, bim.Style)]
)
def test_names_are_descriptive_and_weak(items, create):
    first = create(name="West")
    assert items["West"] is first
    second = create(name="West")
    assert first in items and second in items
    with pytest.raises(ValueError, match="Ambiguous"):
        items["West"]
    with pytest.raises(TypeError):
        items["West"] = first
    ref = weakref.ref(first)
    del first
    gc.collect()
    assert ref() is None
    assert items["West"] is second
    del second
    gc.collect()
    with pytest.raises(KeyError):
        items["West"]
    with pytest.raises(TypeError):
        create(name=True)
    with pytest.raises(ValueError):
        create(name=" ")


def test_views_keep_styles_alive_and_users_observe_exact_bindings():
    ink = bim.Style(name="Ink", color="red")
    walls = bim.Selection()
    walls.set("w")
    rule = ink @ walls
    a = bim.View(style=ink, overlay=bim.Style(rule))
    b = bim.View(overlay=ink @ walls)
    assert bim.users(rule) == {a}
    assert bim.users(b.overlay) == {b}
    assert bim.users(ink) == bim.users(walls) == {a, b}
    assert a.overlay.name is None
    assert "name='Ink'" in repr(a)
    del ink
    assert bim.styles["Ink"] is a.style
    ref = weakref.ref(a)
    del a
    gc.collect()
    assert ref() is None


def test_discovery_does_not_rerun_queries():
    query = Mock(return_value=["w"])
    walls = query
    floor = bim.Selection()
    floor.set("w")
    paper = bim.Style(name="Paper", color="gray")
    a = bim.View(name="Plan", overlay=paper @ walls @ floor)
    assert "Plan" in repr(bim.views)
    assert "Paper" in repr(bim.styles)
    assert bim.users(paper) == bim.users(walls) == bim.users(floor) == {a}
    query.assert_called_once_with()
    bim.update()
    assert query.call_count == 2


def test_empty_model_is_discoverable_via_its_source():
    model = ifcopenshell.file()
    view = bim.View(source=model)
    assert bim.users(model) == {view}
    source = (bim.Style() @ model).selection
    linked = bim.View(source=source)
    assert linked._files() == {model}
    assert bim.users(model) == {view, linked}


def test_console_reads_live_aliases_without_registering_them():
    shell = {"__name__": "__main__", "__spec__": None}
    with open(__main__.__file__) as startup:
        exec(startup.read(), shell)  # noqa: S102
    shell["paper"] = shell["base"] = shell["Style"](opacity=0.4)
    shell["arch"] = ifcopenshell.file()
    shell["plan"] = shell["View"](style=shell["paper"], source=shell["arch"])
    assert "[arch]" in repr(shell["views"])
    assert "paper = base = Style" in repr(shell["styles"])
    assert "plan = View" in repr(shell["views"])
    assert "style=paper" in repr(shell["views"])
    del shell["paper"]
    assert "style=base" in repr(shell["views"])
    assert not hasattr(bim, "session")


def test_name_is_local_metadata_and_cannot_be_reassigned():
    paper = bim.Style(name="Paper", opacity=0.5)
    derived = bim.Style(paper)
    view = bim.View(style=derived, source="wall")
    assert derived.name is None
    assert paper.declared == view.resolve("wall") == {"opacity": 0.5}
    assert view.resolve() == {"background": bim.presets.default.background}
    for obj in (paper, view):
        with pytest.raises(AttributeError):
            obj.name = "Other"


def test_description_is_optional_free_form_text():
    text = "Forros em vermelho.\nDemais elementos em branco, 20%."
    paper = bim.Style(description=text)
    view = bim.View(description="")
    assert paper.description == text
    assert view.description == ""
    assert text not in repr(paper)
    assert paper.declared == {} and paper.resolve() == {}
    assert view.resolve() == bim.presets.default.resolve()
    paper.description = "Outra descrição."
    view.description = None
    assert paper.description == "Outra descrição."
    assert view.description is None
    for create in (bim.Style, bim.View):
        with pytest.raises(TypeError, match="description"):
            create(description=True)


def test_deleted_query_leaves_the_global_update_cycle():
    query = Mock(return_value=["wall"])
    study = bim.Style(name="Study") @ query
    ref = weakref.ref(study.selection)
    del study
    gc.collect()
    assert ref() is None
    bim.update()
    query.assert_called_once_with()
