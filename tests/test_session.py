"""Check the shared console workspace and its object lifetimes."""

import gc
import runpy
import weakref
from unittest.mock import Mock

import ifcopenshell
import pytest

import rebimboca.console as bim
from rebimboca import __main__


@pytest.fixture
def session():
    s = bim.session
    yield s
    s.select()
    for registry in (s.views, s.styles, s.models, s.selections):
        registry.clear()


@pytest.mark.parametrize(
    ("collection", "create"),
    [
        ("styles", bim.Style),
        ("views", bim.View),
        ("selections", lambda: bim.Selection(())),
        ("models", ifcopenshell.file),
    ],
)
def test_registries_keep_names_unique_and_validate_entries(
    session, collection, create
):
    registry = getattr(session, collection)
    original = create()
    registry["Main"] = original
    with pytest.raises(ValueError, match="Main"):
        registry["Main"] = create()
    with pytest.raises(ValueError, match="Main"):
        registry["Alias"] = original
    with pytest.raises(ValueError):
        registry[" "] = create()
    with pytest.raises(TypeError):
        registry[1] = create()
    with pytest.raises(TypeError):
        registry["Wrong"] = object()
    with pytest.raises(AttributeError):
        setattr(session, collection, {})
    assert registry.pop("Main") is original
    registry["Main"] = create()
    assert registry["Main"] is not original


def test_strong_registration_is_independent_of_live_views(session):
    session.views["West"] = bim.View()
    ref = weakref.ref(session.views["West"])
    gc.collect()
    assert ref() is not None
    del session.views["West"]
    gc.collect()
    assert ref() is None


def test_anonymous_snapshot_and_exact_restriction_users(session):
    ink = bim.Style(color="red")
    session.styles["Ink"] = ink
    walls = bim.Selection(["w"])
    rule = ink @ walls
    a = bim.View(style=ink, overlay=bim.Style(rule))
    b = bim.View(overlay=ink @ walls)
    assert a in session.anonymous
    assert session.users(rule) == {a}
    assert session.users(b.overlay) == {b}
    assert session.users(ink) == {a, b}
    assert repr(ink) == "Style(color='red')"
    assert "style=styles['Ink']," in repr(a)
    assert "styles['Ink'] @" in repr(a)
    session.views["West"] = a
    assert a not in session.anonymous
    del session.views["West"]
    assert a in session.anonymous
    ref = weakref.ref(a)
    del a
    gc.collect()
    assert ref() is None


def test_summary_and_users_follow_shared_inputs_without_queries(session):
    query = Mock(return_value=["w"])
    walls = bim.Selection(query)
    floor = bim.Selection(["w"])
    paper = bim.Style(color="gray")
    study = bim.Style(paper, opacity=0.4)
    a = bim.View(source=walls, overlay=study @ walls @ floor)
    b = bim.View(style=study)
    session.styles["Paper"] = paper
    session.views["Paper"] = a
    session.selections["Walls"] = walls
    report = repr(session)
    assert "view 'Paper' (closed" in report and "anonymous" in report
    assert "'Walls' (1)" in report
    assert session.users(paper) == {a, b}
    assert session.users(walls) == session.users(floor) == {a}
    query.assert_called_once_with()
    del session.styles["Paper"]
    session.styles["Paper"] = bim.Style(color="green")
    assert a.resolve("w")["color"] == "gray"
    assert session.users(session.styles["Paper"]) == set()
    session.update()
    assert query.call_count == 2


def test_registered_model_and_selection_have_distinct_lifetimes(session):
    model = ifcopenshell.file()
    session.models["Empty"] = model
    view = bim.View(source=bim.Selection(model))
    other = bim.View(source=(bim.presets.ghost @ "x" @ "y").selection)
    assert session.users(model) == {view}
    assert other not in session.users(model)
    del session.models["Empty"]
    assert session.users(model) == {view}


def test_public_names():
    assert set(bim.__all__) == {
        "View",
        "Style",
        "Selection",
        "ActiveSelection",
        "session",
        "update",
        "presets",
    }
    for name in (
        "styles",
        "select",
        "selection",
        "ghost",
        "hidden",
        "visible",
    ):
        assert not hasattr(bim, name)


def test_console_shortcuts_use_the_same_session(session):
    shell = runpy.run_path(__main__.__file__, run_name="__main__")
    assert shell["session"] is session
    assert shell["presets"] is bim.presets
    assert not {"ghost", "hidden", "visible"} & shell.keys()
    shell["styles"]["default"] = bim.Style()
    assert not hasattr(shell["styles"], "default")
    assert shell["styles"]["default"] is not bim.presets.default
    for key in ("models", "views", "styles", "selections"):
        assert shell[key] is getattr(session, key)
    shell["styles"]["Ink"] = shell["Style"](color="red")
    shell["views"]["A"] = shell["View"](
        source="w", style=shell["styles"]["Ink"]
    )
    assert session.views["A"].resolve("w") == {"color": "red"}
    session.select("w")
    assert shell["session"].selection is session.selection
    assert bim.session.selection() == {"w"}
    bim.session.select()
    assert not session.selection()


def test_view_title_follows_registration_and_removal(session, monkeypatch):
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
    view = bim.View()
    session.views["East"] = view
    try:
        view.show()
        assert titles[-1] == "Rebimboca - East"
        del session.views["East"]
        assert titles[-1] == "Rebimboca"
        session.views["West"] = view
        assert titles[-1] == "Rebimboca - West"
    finally:
        view.close()
    assert session.views["West"] is view
