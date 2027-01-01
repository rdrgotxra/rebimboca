"""Check host isolation and explicit sharing in one process."""

import gc
import subprocess
import sys
import weakref
from unittest.mock import Mock

import pytest

import rebimboca as core

from .models import _wall


def test_core_works_without_either_adapter():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
for name in ("rebimboca._session", "rebimboca.console", "rebimboca.marimo",
             "rebimboca._viewport", "rendercanvas.auto", "marimo"):
    sys.modules[name] = None
import rebimboca as bim
from rendercanvas.offscreen import RenderCanvas
ink = bim.Material(color="red")
view = bim.View(source=lambda: ["w"], style=bim.Style(material=ink))
assert hasattr(view, "show")
assert not hasattr(bim, "session")
assert "red" in repr(view) and "red" in repr(view.style[-1].material)
panel = view.present(RenderCanvas(size=(32, 32)))
view.update()
assert view.explain("w")["resolved"] == {"color": "red"}
assert panel.canvas.draw().shape == (32, 32, 4)
view.close()
""",
        ],
        check=True,
        timeout=30,
    )


def test_default_cursor_is_shared_and_can_be_replaced():
    a, b = core.View(), core.View()
    isolated = core.View(selection=core.Selection())
    try:
        a.selection.set("w")
        assert b.selection is core.selection
        assert b.selection() == {"w"}
        assert not isolated.selection()
    finally:
        core.selection.set()


def test_broken_notebook_query_cannot_interrupt_console_or_another_view():
    query = Mock(return_value=["w"])
    broken = core.View(source=query)
    query.side_effect = ValueError("unavailable")
    active = core.View(source=lambda: ["door"])
    other = core.View(source=lambda: ["column"])
    active.update()
    other.update()
    assert active.source() == {"door"} and other.source() == {"column"}
    query.assert_called_once_with()
    with pytest.raises(ValueError, match="unavailable"):
        broken.update()
    with pytest.raises(ValueError, match="unavailable"):
        core.update()
    assert broken.source() == {"w"}
    query.side_effect = None


def test_detached_study_participates_in_general_update_only():
    query = Mock(return_value=["w"])
    study = core.presets.hidden.behavior[0] @ query
    view = core.View(style=core.Style(behavior=study))
    del view.style
    query.return_value = ["door"]
    view.update()
    assert study.selection() == {"w"}
    core.update()
    view.style = core.Style(behavior=study)
    assert view.style[-1].behavior[0].selection() == {"door"}
    assert query.call_count == 2


def test_update_uses_the_file_returned_by_the_new_query():
    first, wall = _wall(0)
    second, column = _wall(4)
    source = Mock(return_value=first)
    changing = core.View(source=source)
    a = core.View(source=first)
    b = core.View(source=second)
    before = a._geometry.shapes()[wall]
    old = b._geometry.shapes()[column]
    column.Name = "Updated"
    source.return_value = second
    changing.update()
    assert a._geometry.shapes()[wall] is before
    assert changing._geometry.shapes()[column] is not old
    assert changing._geometry.shapes()[column] is b._geometry.shapes()[column]


def test_shared_inputs_propagate_without_running_unrelated_queries():
    query = Mock(return_value=["wall"])
    shared = (core.presets.ghost @ query).selection
    independent = Mock(return_value=["floor"])
    combined = (shared, independent)
    paper = core.Environment()
    a = core.View(source=shared, style=core.Style(environment=paper))
    b = core.View(source=combined, style=core.Style(environment=paper))
    other = core.View(source="door")
    ports = [Mock() for _ in range(3)]
    for view, port in zip((a, b, other), ports, strict=True):
        view._presentations.add(port)
    query.return_value = ["door"]
    independent.side_effect = ValueError("outside scope")
    a.update()
    assert a.source() == {"door"} and b.source() == {"door", "floor"}
    assert query.call_count == 2
    independent.assert_called_once_with()
    paper.background = "ivory"
    for port in ports[:2]:
        assert port.update.call_count == 2
    ports[2].update.assert_not_called()
    ref = weakref.ref(b)
    ports[1].reset_mock()
    del b
    gc.collect()
    assert ref() is None


def test_update_only_invalidates_requested_model_stores():
    model, wall = _wall(0)
    unrelated, column = _wall(4)
    a = core.View(source=model)
    b = core.View(source=unrelated)
    original = a._geometry.shapes()[wall]
    untouched = b._geometry.shapes()[column]
    wall.Name = column.Name = "Updated"
    a.update()
    assert a._geometry.shapes()[wall] is not original
    assert b._geometry.shapes()[column] is untouched


def test_marimo_show_reuses_and_releases_widget(monkeypatch):
    from rendercanvas.anywidget import AnywidgetRenderCanvas

    from rebimboca import _viewport

    monkeypatch.setattr(_viewport, "RenderCanvas", AnywidgetRenderCanvas)
    view = core.View(style=core.Style(environment=core.Environment()))
    try:
        canvas = view.show(size=(100, 80))
        assert isinstance(canvas, AnywidgetRenderCanvas)
        assert view.show() is canvas
        view.style[-1].environment[0].background = "red"
        first = next(iter(view._presentations))
        assert first._background.material.color_bottom_left == "red"
        canvas.close()
        assert first.view is None
        second = view.show()
        assert second is not canvas
    finally:
        view.close()
    assert second.get_closed()
