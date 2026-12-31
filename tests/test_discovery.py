"""Check view descriptions and definition lifetimes."""

import gc
import inspect
import pydoc
import weakref
from unittest.mock import Mock

import ifcopenshell
import pytest

import rebimboca as bim
from rebimboca import __main__


@pytest.mark.parametrize(
    "family", [bim.Material, bim.Behavior, bim.Environment, bim.Camera]
)
def test_native_settings_are_explicit_and_documented(family):
    params = inspect.signature(family).parameters
    settings = {
        name: value
        for name, value in vars(family).items()
        if isinstance(value, bim.Setting)
    }
    keywords = {
        name
        for name, param in params.items()
        if param.kind is inspect.Parameter.KEYWORD_ONLY
    }
    assert keywords - {"name", "description"} == settings.keys()
    help_text = pydoc.plain(pydoc.render_doc(family))
    for name, setting in settings.items():
        assert params[name].default is None
        assert setting.doc and setting.doc in help_text


def test_environment_errors_point_to_the_correct_view_property():
    scene = bim.Environment()
    view = bim.View(environment=scene)
    with pytest.raises(TypeError, match=r"entire view.*view\.environment"):
        scene @ "wall"
    with pytest.raises(TypeError, match=r"view\.environment"):
        view.style = scene
    with pytest.raises(TypeError, match="Environment"):
        bim.Style(material=bim.Material(), environment=scene) @ "wall"
    for item in (bim.Material(), bim.Style(), bim.Behavior() @ "wall"):
        with pytest.raises(TypeError, match=r"Environment.*view\.environment"):
            view.environment = item
    assert view.environment == (scene,) and view.style == ()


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
        view.name = "West"
        assert titles[-1] == "Rebimboca - West"
    finally:
        view.close()


def test_names_are_descriptive_and_weak():
    first = bim.View(name="West")
    second = bim.View(name="West")
    assert first.name == second.name
    ref = weakref.ref(first)
    del first
    gc.collect()
    assert ref() is None
    with pytest.raises(TypeError):
        bim.View(name=True)
    with pytest.raises(ValueError):
        bim.View(name=" ")


def test_views_keep_styles_alive():
    ink = bim.Material(name="Ink", color="red")
    walls = bim.Selection()
    walls.set("w")
    rule = ink @ walls
    a = bim.View(
        style=bim.Style(bim.Style(material=ink), bim.Style(material=rule))
    )
    assert a.style[0].name is None
    assert a.style[0].composition[0].material[0].name == "Ink"
    assert "name='Ink'" in repr(a)
    del ink
    assert a.style[0].composition[0].material[0].name == "Ink"
    ref = weakref.ref(a)
    del a
    gc.collect()
    assert ref() is None


def test_discovery_does_not_rerun_queries():
    query = Mock(return_value=["w"])
    walls = query
    floor = bim.Selection()
    floor.set("w")
    paper = bim.Material(name="Paper", color="gray")
    a = bim.View(name="Plan", material=paper @ walls @ floor)
    assert "Plan" in repr(a)
    query.assert_called_once_with()
    a.update()
    assert query.call_count == 2


def test_console_exposes_libraries_without_importing_classes():
    shell = {"__name__": "__main__", "__spec__": None}
    with open(__main__.__file__) as startup:
        exec(startup.read(), shell)  # noqa: S102
    assert "bim" in shell
    for name in ("style", "material", "behavior", "environment", "camera"):
        assert shell[name] is getattr(bim, name)
    for name in (
        "Project",
        "Selection",
        "Setting",
        "Style",
        "View",
        "presets",
        "update",
        "project",
        "views",
        "styles",
        "selection",
    ):
        assert name not in shell
    plan = shell["bim"].View(name="Plan", source=ifcopenshell.file())
    assert plan.selection is bim.selection
    assert not hasattr(bim, "Project")
    assert not hasattr(plan, "project")
    assert not hasattr(bim, "session")
    assert not hasattr(bim, "views")
    assert not hasattr(bim, "styles")
    assert not hasattr(bim, "users")


def test_name_is_local_metadata_and_can_be_reassigned():
    paper = bim.Material(name="Paper", opacity=0.5)
    derived = bim.Style(material=paper)
    view = bim.View(style=derived, source="wall")
    assert derived.name is None
    assert paper.declared == view.resolve("wall") == {"opacity": 0.5}
    assert view.resolve() == {
        "background": bim.presets.default.environment[0].background
    }
    for obj in (paper, view):
        obj.name = "Other"
        assert obj.name == "Other"


def test_description_is_optional_free_form_text():
    text = "Forros em vermelho.\nDemais elementos em branco, 20%."
    paper = bim.Style(description=text)
    view = bim.View(description="")
    assert paper.description == text
    assert view.description == ""
    assert text not in repr(paper)
    assert not hasattr(paper, "declared")
    assert paper.resolve() == {}
    assert view.resolve() == bim.presets.default.environment[0].resolve()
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
