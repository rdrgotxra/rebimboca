"""Exercise native canvas events without a window or GPU."""

import asyncio
import os
import subprocess
import sys
from textwrap import dedent
from types import SimpleNamespace

import pytest

import rebimboca as bim


def test_view_construction_does_not_choose_a_backend():
    script = dedent("""\
        import sys
        import rebimboca as bim

        bim.View().close()
        assert "pygfx" not in sys.modules
        bim.View(environment=bim.Environment(background="red"))
        assert "rendercanvas.auto" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=10)


def test_desktop_loop_and_native_close(monkeypatch):
    from rendercanvas.offscreen import RenderCanvas

    from rebimboca import _presentation, _viewport

    runs = []
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_presentation.gfx, "WgpuRenderer", lambda canvas: None)
    monkeypatch.setattr(
        _viewport, "loop", SimpleNamespace(run=lambda: runs.append(1))
    )
    paper = bim.Environment()
    view = bim.View(environment=paper)
    view.show()
    viewport = _viewport._windows[view]
    assert runs == [1]
    assert view in _viewport._windows
    material = viewport._background.material

    def unexpected_sync(view):
        pytest.fail("Background changes must not reconcile geometry")

    monkeypatch.setattr(viewport, "_sync", unexpected_sync)
    assert (
        material.color_bottom_left
        == bim.presets.default.environment[0].background
    )
    paper.background = "blue"
    assert material.color_bottom_left == "blue"
    del paper.background
    assert (
        material.color_bottom_left
        == bim.presets.default.environment[0].background
    )

    async def reuse():
        view.show()
        assert _viewport._windows[view] is viewport
        assert runs == [1]

    asyncio.run(reuse())
    viewport._canvas.close()
    assert not view._presentations
    assert view not in _viewport._windows
    assert paper in view._dependencies.definitions


def test_failed_first_draw_releases_viewport_and_allows_retry(monkeypatch):
    from rendercanvas.offscreen import RenderCanvas

    from rebimboca import _presentation, _viewport

    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_presentation.gfx, "WgpuRenderer", lambda canvas: None)
    monkeypatch.setattr(_viewport, "loop", SimpleNamespace(run=lambda: None))
    paper = bim.Environment(background="blue")
    review = bim.Environment(paper)
    top = bim.Environment(background="red")
    view = bim.View(environment=bim.Environment(review, top))
    failed = []

    def fail(canvas, draw):
        failed.append(canvas)
        raise RuntimeError("cannot schedule draw")

    with monkeypatch.context() as patch:
        patch.setattr(RenderCanvas, "request_draw", fail)
        with pytest.raises(RuntimeError, match="cannot schedule draw"):
            view.show()

    assert failed[0].get_closed()
    assert not _viewport._windows
    assert not view._presentations
    assert paper in view._dependencies.definitions
    assert view.environment[0].composition == (review, top)
    view.show()
    assert (
        _viewport._windows[view]._background.material.color_bottom_left
        == "red"
    )
    view.environment = review
    assert (
        _viewport._windows[view]._background.material.color_bottom_left
        == "blue"
    )
    view.close()


def test_failed_redraw_request_closes_reused_viewport_and_allows_retry(
    monkeypatch,
):
    from rendercanvas.offscreen import RenderCanvas

    from rebimboca import _presentation, _viewport

    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_presentation.gfx, "WgpuRenderer", lambda canvas: None)
    monkeypatch.setattr(_viewport, "loop", SimpleNamespace(run=lambda: None))
    view = bim.View()
    try:
        view.show()
        first = _viewport._windows[view]

        def fail(*args):
            raise RuntimeError("cannot request draw")

        with monkeypatch.context() as patch:
            patch.setattr(first.canvas, "request_draw", fail)
            with pytest.raises(RuntimeError, match="cannot request draw"):
                view.show()
        assert first.canvas.get_closed()
        assert not _viewport._windows
        assert not view._presentations
        view.show()
        assert _viewport._windows[view] is not first
    finally:
        view.close()


def test_notebook_returns_widget_without_running_another_loop():
    script = dedent("""\
        import asyncio
        import rebimboca as bim
        from rebimboca import _presentation, _viewport
        from rendercanvas.anywidget import AnywidgetRenderCanvas

        def unexpected_run():
            raise AssertionError("Notebook owns its loop")

        _viewport.loop.run = unexpected_run
        _presentation.gfx.WgpuRenderer = lambda canvas: None

        async def main():
            paper = bim.Environment()
            view = bim.View(environment=paper)
            canvas = view.show()
            assert isinstance(canvas, AnywidgetRenderCanvas)
            assert view.show() is canvas
            paper.background = "red"
            view.close()
            assert canvas.get_closed()
            assert not _viewport._windows

        asyncio.run(main())
    """)
    env = dict(os.environ, RENDERCANVAS_BACKEND="anywidget")
    env.pop("RENDERCANVAS_FORCE_OFFSCREEN", None)
    subprocess.run(
        [sys.executable, "-c", script], env=env, check=True, timeout=15
    )
