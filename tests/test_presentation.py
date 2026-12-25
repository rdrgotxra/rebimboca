"""Exercise multi-canvas hosts without opening a native window."""

import gc
import struct
import subprocess
import sys
import weakref
import zlib
from unittest.mock import Mock

import numpy as np
import pytest
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport
from rebimboca._meshes import by_material, by_surface

from .helpers import click
from .test_ifc import _wall


def test_cursor_publishes_once_even_when_a_presentation_fails():
    changes = []

    def reflect(elements):
        changes.append(elements)
        cursor.set(elements)

    cursor = bim.Selection(on_change=reflect)
    view = bim.View(source="w", selection=cursor)
    bad, good = Mock(), Mock()
    view._presentations.update((bad, good))
    bad.update.side_effect = RuntimeError("draw failed")
    with pytest.raises(RuntimeError, match="draw failed"):
        cursor.set("w")
    assert changes == [frozenset({"w"})] and cursor() == changes[0]
    good.update.assert_called_once()
    cursor.set("w")
    assert len(changes) == 1


def test_cursor_reports_renderer_and_callback_errors_together():
    cursor = bim.Selection(on_change=Mock(side_effect=ValueError("host")))
    view = bim.View(source="w", selection=cursor)
    port = Mock()
    view._presentations.add(port)
    port.update.side_effect = RuntimeError("renderer")
    with pytest.raises(ExceptionGroup) as caught:
        cursor.set("w")
    assert {str(e) for e in caught.value.exceptions} == {"renderer", "host"}
    assert cursor() == {"w"}


def test_replacing_a_layer_after_host_collection_releases_old_selection():
    project = bim.Project()
    group = bim.Selection()
    group.set("w")
    ref = weakref.ref(group)
    view = bim.View(project=project, style=bim.presets.ghost @ group)
    port = Mock()
    view._presentations.add(port)
    del port, group
    gc.collect()
    assert not view._presentations
    assert project.users(ref()) == {view}
    del view.style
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
    project = bim.Project()
    project.selection.set("w")
    paper = bim.Style()
    view = bim.View(project=project, style=paper)
    first, second = (view.present(RenderCanvas()) for _ in range(2))
    try:
        report = repr(project.views)
        assert "2 presentations" in report
        assert "1 selected" in report
        paper.background = "red"
        for panel in (first, second):
            assert panel._background.material.color_bottom_left == "red"
        first.close()
        paper.background = "blue"
        assert second._background.material.color_bottom_left == "blue"
        assert first.view is None
        assert "1 presentation," in repr(project.views)
    finally:
        view.close()


def test_independent_cursors_and_cross_cursor_intersection():
    project = bim.Project()
    changed = Mock()
    first = bim.Selection(on_change=changed)
    second = bim.Selection()
    query = Mock(return_value=["w"])
    rule = bim.presets.ghost @ first @ second @ query
    a = bim.View(project=project, source="w", selection=first)
    b = bim.View(project=project, source="w", selection=second)
    c = bim.View(project=project, source="w", style=rule)
    first.set("w")
    first.set("w")
    changed.assert_called_once_with(frozenset({"w"}))
    assert a.explain("w")["presented"] == bim.presets.selected.resolve("w")
    assert b.explain("w")["presented"] == {}
    assert not c.resolve("w")
    second.set("w")
    assert c.resolve("w") == {"opacity": 0.3}
    first.set()
    assert not c.resolve("w") and second() == {"w"}
    assert project.users(first) == {a, c}
    assert project.users(second) == {b, c}
    query.assert_called_once_with()
    with pytest.raises(TypeError):
        bim.View(selection=(bim.presets.ghost @ "w").selection)


def test_presentations_share_geometry_but_keep_cameras_and_lifetimes():
    model, wall = _wall(0)
    cursor = bim.Selection()
    view = bim.View(source=model, selection=cursor)
    peer = bim.View(source=model, style=bim.Style(), selection=bim.Selection())
    a, b = [view.present(RenderCanvas(size=(96, 96))) for _ in range(2)]
    try:
        a.canvas.draw()
        initial = np.asarray(b.canvas.draw()).copy()
        a._camera.zoom = 1.3
        assert b._camera.zoom != 1.3
        mesh = b._layout.group.children[0]
        click(a._renderer, 48, 48)
        assert cursor() == {wall}
        assert not bim.selection()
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


def test_pointer_up_requires_primary_button(monkeypatch):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, _ = _wall(0)
    view = bim.View(source=model)
    try:
        view.show()
        port = _viewport._windows[view]
        port._canvas.draw()
        x, y = (v / 2 for v in port._canvas.get_logical_size())
        for kind, button in (("pointer_down", 1), ("pointer_up", 3)):
            port._renderer.convert_event(
                {
                    "event_type": kind,
                    "x": x,
                    "y": y,
                    "button": button,
                    "buttons": (1,) if kind == "pointer_down" else (),
                    "modifiers": (),
                    "time_stamp": 0,
                }
            )
        assert not bim.selection()
    finally:
        view.close()
        bim.selection.set()


def test_non_selectable_element_lets_click_reach_element_behind(monkeypatch):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, front = _wall(0)
    back = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=front.Representation
    )
    matrix = np.eye(4)
    matrix[:3, 3] = (0, -1.5, 1)
    geometry.edit_object_placement(model, product=back, matrix=matrix)
    view = bim.View(source=model)
    try:
        view.show()
        port = _viewport._windows[view]
        port._camera.show_object(
            port._layout.group, view_dir=(0, 1, 0), up=(0, 0, 1)
        )
        x, y = (v / 2 for v in port._canvas.get_logical_size())

        def click_at():
            port._canvas.draw()
            click(port._renderer, x, y)

        click_at()
        assert bim.selection() == {front}
        view.style = bim.Style(selectable=False) @ front
        bim.selection.set()
        click_at()
        assert bim.selection() == {back}
        view.style = bim.Style(selectable=False)
        click_at()
        assert not bim.selection()
        bim.selection.set(front)
        assert bim.selection() == {front}
    finally:
        view.close()
        bim.selection.set()


@pytest.mark.parametrize("layout", [by_material, by_surface])
def test_translucent_selectable_surfaces_pick_nearest_element(
    monkeypatch, layout
):
    monkeypatch.setattr(_viewport, "by_surface", layout)
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    model, front = _wall(0)
    back = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=front.Representation
    )
    matrix = np.eye(4)
    matrix[:3, 3] = (0, -1.5, 1)
    geometry.edit_object_placement(model, product=back, matrix=matrix)
    view = bim.View(source=model, style=bim.Style(opacity=0.4))
    try:
        view.show()
        port = _viewport._windows[view]
        assert port._layout.pick_group.children
        port._camera.show_object(
            port._layout.group, view_dir=(0, 1, 0), up=(0, 0, 1)
        )
        x, y = (v / 2 for v in port._canvas.get_logical_size())
        port._canvas.draw()
        with_proxy = np.asarray(port._canvas.draw()).copy()
        port._layout.pick_group.visible = False
        without_proxy = np.asarray(port._canvas.draw()).copy()
        port._layout.pick_group.visible = True
        np.testing.assert_array_equal(with_proxy, without_proxy)
        port._canvas.draw()

        click(port._renderer, x, y)
        assert bim.selection() == {front}
        bim.selection.set()
        view.style = (
            bim.Style(opacity=0.4, selectable=False) @ front
            | bim.Style(opacity=0.4) @ back
        )
        port._canvas.draw()
        click(port._renderer, x, y)
        assert bim.selection() == {back}
    finally:
        view.close()
        bim.selection.set()


def test_save_writes_rgba_png(tmp_path):
    view = bim.View(style=bim.Style(background="#112233"))
    path = tmp_path / "view.png"
    view.save(path, size=(8, 6))
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", data[16:24]) == (8, 6)
    chunks = []
    offset = 8
    while offset < len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        tag = data[offset + 4 : offset + 8]
        if tag == b"IDAT":
            chunks.append(data[offset + 8 : offset + 8 + length])
        offset += 12 + length
    rows = zlib.decompress(b"".join(chunks))
    assert rows[: 1 + 8 * 4] == b"\x00" + bytes([17, 34, 51, 255]) * 8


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
