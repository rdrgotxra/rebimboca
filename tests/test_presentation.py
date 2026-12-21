"""Exercise multi-canvas hosts without opening a native window."""

import gc
import subprocess
import sys
import weakref
from unittest.mock import Mock

import numpy as np
import pytest
from rendercanvas.offscreen import RenderCanvas

import rebimboca.console as bim

from .test_ifc import _wall


def test_cursor_publishes_once_even_when_a_presentation_fails():
    changes = []

    def reflect(elements):
        changes.append(elements)
        cursor.select(elements)

    cursor = bim.ActiveSelection(on_change=reflect)
    view = bim.View(source="w", selection=cursor)
    bad, good = Mock(), Mock()
    view._presentations.update((bad, good))
    bad.update.side_effect = RuntimeError("draw failed")
    with pytest.raises(RuntimeError, match="draw failed"):
        cursor.select("w")
    assert changes == [frozenset({"w"})] and cursor() == changes[0]
    good.update.assert_called_once()
    cursor.select("w")
    assert len(changes) == 1


def test_cursor_reports_renderer_and_callback_errors_together():
    cursor = bim.ActiveSelection(
        on_change=Mock(side_effect=ValueError("host"))
    )
    view = bim.View(source="w", selection=cursor)
    port = Mock()
    view._presentations.add(port)
    port.update.side_effect = RuntimeError("renderer")
    with pytest.raises(ExceptionGroup) as caught:
        cursor.select("w")
    assert {str(e) for e in caught.value.exceptions} == {"renderer", "host"}
    assert cursor() == {"w"}


def test_replacing_a_layer_after_host_collection_releases_old_selection():
    group = bim.Selection("w")
    ref = weakref.ref(group)
    view = bim.View(overlay=bim.presets.ghost @ group)
    port = Mock()
    view._presentations.add(port)
    del port, group
    gc.collect()
    assert not view._presentations
    assert bim.session.users(ref()) == {view}
    del view.overlay
    gc.collect()
    assert ref() is None


def test_failed_canvas_attachment_closes_only_that_canvas(monkeypatch):
    view = bim.View()
    first = view.present(RenderCanvas())
    other = RenderCanvas()
    try:

        def fail(*args):
            raise RuntimeError("cannot draw")

        monkeypatch.setattr(other, "request_draw", fail)
        with pytest.raises(RuntimeError, match="cannot draw"):
            view.present(other)
        assert other.get_closed()
        assert set(view._presentations) == {first}
        assert not first.canvas.get_closed()
    finally:
        view.close()


def test_two_panels_follow_style_and_summary_until_individually_closed():
    cursor = bim.ActiveSelection()
    cursor.select("w")
    paper = bim.Style()
    view = bim.View(style=paper, selection=cursor)
    first, second = (view.present(RenderCanvas()) for _ in range(2))
    try:
        bim.session.selections["Review"] = cursor
        report = repr(bim.session)
        assert "2 presentations" in report
        assert "cursor='Review' (1 selected)" in report
        paper.background = "red"
        for panel in (first, second):
            assert panel._background.material.color_bottom_left == "red"
        first.close()
        paper.background = "blue"
        assert second._background.material.color_bottom_left == "blue"
        assert first.view is None
        assert "1 presentation)" in repr(bim.session)
    finally:
        view.close()
        del bim.session.selections["Review"]


def test_independent_cursors_and_cross_cursor_intersection():
    changed = Mock()
    first = bim.ActiveSelection(on_change=changed)
    second = bim.ActiveSelection()
    query = Mock(return_value=["w"])
    rule = bim.presets.ghost @ first @ second @ query
    a = bim.View(source="w", selection=first)
    b = bim.View(source="w", selection=second)
    c = bim.View(source="w", overlay=rule)
    first.select("w")
    first.select("w")
    changed.assert_called_once_with(frozenset({"w"}))
    assert a.explain("w")["presented"] == bim.presets.selected.resolve("w")
    assert b.explain("w")["presented"] == {}
    assert not c.resolve("w")
    second.select("w")
    assert c.resolve("w") == {"opacity": 0.3}
    first.select()
    assert not c.resolve("w") and second() == {"w"}
    assert bim.session.users(first) == {a, c}
    assert bim.session.users(second) == {b, c}
    query.assert_called_once_with()
    with pytest.raises(TypeError):
        bim.View(selection=bim.Selection(()))


def test_presentations_share_geometry_but_keep_cameras_and_lifetimes():
    model, wall = _wall(0)
    cursor = bim.ActiveSelection()
    view = bim.View(source=model, selection=cursor)
    peer = bim.View(source=model, selection=bim.ActiveSelection())
    a, b = [view.present(RenderCanvas(size=(96, 96))) for _ in range(2)]
    try:
        a.canvas.draw()
        initial = np.asarray(b.canvas.draw()).copy()
        a._camera.zoom = 1.3
        assert b._camera.zoom != 1.3
        mesh = b._layout.group.children[0]
        for kind in ("pointer_down", "pointer_up"):
            a._renderer.convert_event(
                {
                    "event_type": kind,
                    "x": 48,
                    "y": 48,
                    "button": 1,
                    "buttons": (),
                    "modifiers": (),
                    "time_stamp": 0,
                }
            )
        assert cursor() == {wall}
        assert not bim.session.selection()
        assert not np.array_equal(initial, b.canvas.draw())
        assert b._layout.group.children[0] is mesh
        assert a._camera.zoom == 1.3
        b.view = peer
        assert b.view is peer
        np.testing.assert_array_equal(initial, b.canvas.draw())
        view.close()
        assert a.view is None and not b.canvas.get_closed()
        peer.style.background = "red"
        assert b._background.material.color_bottom_left == "red"
        b.close()
        assert not peer._presentations
        with pytest.raises(RuntimeError):
            b.view = view
    finally:
        view.close()
        peer.close()


def test_offscreen_does_not_select_a_window_backend():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
import rebimboca as bim
assert bim.View().render((32, 32)).shape == (32, 32, 4)
assert "rendercanvas.auto" not in sys.modules
assert "rebimboca._viewport" not in sys.modules
""",
        ],
        check=True,
        timeout=30,
    )
