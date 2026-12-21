"""Check host isolation and explicit sharing in one process."""

import gc
import subprocess
import sys
import weakref
from unittest.mock import Mock

import pytest

import rebimboca as core
import rebimboca.marimo as notebook
from rebimboca import console

from .test_ifc import _wall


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
view = bim.View(source=lambda: ["w"], style=bim.Style(color="red"))
assert not hasattr(view, "show")
assert not hasattr(bim, "session")
assert "red" in repr(view) and "red" in repr(view.style)
panel = view.present(RenderCanvas(size=(32, 32)))
bim.update(view)
assert view.explain("w")["resolved"] == {"color": "red"}
assert panel.canvas.draw().shape == (32, 32, 4)
view.close()
""",
        ],
        check=True,
        timeout=30,
    )


def test_common_language_and_host_defaults():
    for host in (console, notebook):
        for name in (
            "Style",
            "Selection",
            "ActiveSelection",
            "presets",
            "update",
        ):
            assert getattr(host, name) is getattr(core, name)
        assert issubclass(host.View, core.View)
    assert console.View().selection is console.session.selection
    for host in (core, notebook):
        a, b = host.View(), host.View()
        a.selection.select("w")
        assert not b.selection() and not console.session.selection()
        assert a not in console.session.anonymous


def test_broken_notebook_query_cannot_interrupt_console_or_another_view():
    query = Mock(return_value=["w"])
    broken = notebook.View(source=query)
    query.side_effect = ValueError("unavailable")
    active = console.View(source=lambda: ["door"])
    other = notebook.View(source=lambda: ["column"])
    console.session.update()
    notebook.update(other)
    assert active.source == {"door"} and other.source == {"column"}
    query.assert_called_once_with()
    with pytest.raises(ValueError, match="unavailable"):
        notebook.update(broken)
    assert broken.source == {"w"}


def test_unregistered_study_only_runs_when_requested_or_attached():
    query = Mock(return_value=["w"])
    study = console.presets.hidden @ query
    query.return_value = ["door"]
    console.session.update()
    assert study.selection() == {"w"}
    console.update(study)
    assert study.selection() == {"door"}
    view = console.View(overlay=study)
    query.return_value = ["column"]
    console.session.update()
    assert view.overlay.selection() == {"column"}
    assert query.call_count == 3


def test_update_uses_the_file_returned_by_the_new_query():
    first, wall = _wall(0)
    second, column = _wall(4)
    source = Mock(return_value=first)
    changing = core.View(source=source)
    a = core.View(source=first)
    b = core.View(source=second)
    before = a._geometry.shapes()[wall]
    old = b._geometry.shapes()[column]
    source.return_value = second
    core.update(changing)
    assert a._geometry.shapes()[wall] is before
    assert changing._geometry.shapes()[column] is not old
    assert changing._geometry.shapes()[column] is b._geometry.shapes()[column]


def test_shared_inputs_propagate_without_running_unrelated_queries():
    query = Mock(return_value=["wall"])
    shared = core.Selection(query)
    independent = Mock(return_value=["floor"])
    combined = core.Selection((shared, independent))
    paper = core.Style()
    a = console.View(source=shared, style=paper)
    b = notebook.View(source=combined, style=paper)
    other = core.View(source="door")
    ports = [Mock(), Mock(), Mock()]
    for view, port in zip((a, b, other), ports, strict=True):
        view._presentations.add(port)
    query.return_value = ["door"]
    independent.side_effect = ValueError("outside scope")
    console.session.update()
    assert a.source == {"door"} and b.source == {"door", "floor"}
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
    a = console.View(source=model)
    b = notebook.View(source=unrelated)
    original = a._geometry.shapes()[wall]
    untouched = b._geometry.shapes()[column]
    console.session.update()
    assert a._geometry.shapes()[wall] is not original
    assert b._geometry.shapes()[column] is untouched


def test_marimo_show_reuses_and_releases_widget():
    from rendercanvas.anywidget import AnywidgetRenderCanvas

    view = notebook.View()
    try:
        canvas = view.show(size=(100, 80))
        assert isinstance(canvas, AnywidgetRenderCanvas)
        assert view.show() is canvas
        view.style.background = "red"
        first = next(iter(view._presentations))
        assert first._background.material.color_bottom_left == "red"
        canvas.close()
        assert first.view is None
        second = view.show()
        assert second is not canvas
    finally:
        view.close()
    assert second.get_closed()
