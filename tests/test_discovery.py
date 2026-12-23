"""Check project inventories and definition lifetimes."""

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
    ("attribute", "create"),
    [("views", "view"), ("styles", "style")],
)
def test_names_are_descriptive_and_weak(attribute, create):
    project = bim.Project()
    items = getattr(project, attribute)
    factory = getattr(project, create)
    first = factory(name="West")
    assert items["West"] is first
    second = factory(name="West")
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
        factory(name=True)
    with pytest.raises(ValueError):
        factory(name=" ")


def test_views_keep_styles_alive_and_users_observe_exact_bindings():
    project = bim.Project()
    ink = project.style(name="Ink", color="red")
    walls = bim.Selection()
    walls.set("w")
    rule = ink @ walls
    a = project.view(style=ink, overlay=bim.Style(rule))
    b = project.view(overlay=ink @ walls)
    assert project.users(rule) == {a}
    assert project.users(b.overlay) == {b}
    assert project.users(ink) == project.users(walls) == {a, b}
    assert a.overlay.name is None
    assert "name='Ink'" in repr(a)
    del ink
    assert project.styles["Ink"] is a.style
    ref = weakref.ref(a)
    del a
    gc.collect()
    assert ref() is None


def test_discovery_does_not_rerun_queries():
    project = bim.Project()
    query = Mock(return_value=["w"])
    walls = query
    floor = bim.Selection()
    floor.set("w")
    paper = project.style(name="Paper", color="gray")
    a = project.view(name="Plan", overlay=paper @ walls @ floor)
    assert "Plan" in repr(project.views)
    assert "Paper" in repr(project.styles)
    assert project.users(paper) == project.users(walls) == {a}
    assert project.users(floor) == {a}
    query.assert_called_once_with()
    project.update()
    assert query.call_count == 2


def test_empty_model_is_discoverable_via_its_source():
    model = ifcopenshell.file()
    project = bim.Project(models=[model])
    view = project.view(source=model)
    assert project.users(model) == {view}
    source = (bim.Style() @ model).selection
    linked = project.view(source=source)
    assert linked._files() == {model}
    assert project.users(model) == {view, linked}


def test_console_reads_live_aliases_without_registering_them():
    shell = {"__name__": "__main__", "__spec__": None}
    with open(__main__.__file__) as startup:
        exec(startup.read(), shell)  # noqa: S102
    shell["paper"] = shell["base"] = shell["project"].style(opacity=0.4)
    shell["arch"] = ifcopenshell.file()
    shell["project"].add_model(shell["arch"])
    shell["plan"] = shell["project"].view(
        style=shell["paper"], source=shell["arch"]
    )
    assert "[arch]" in repr(shell["views"])
    assert "paper = base = Style" in repr(shell["styles"])
    assert "plan = View" in repr(shell["views"])
    assert "style=paper" in repr(shell["views"])
    del shell["paper"]
    assert "style=base" in repr(shell["views"])
    assert not hasattr(bim, "session")
    assert not hasattr(bim, "views")
    assert not hasattr(bim, "styles")
    assert not hasattr(bim, "users")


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
