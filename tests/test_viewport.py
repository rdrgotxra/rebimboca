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
        bim.View(overlay=bim.Style(background="red"))
        assert "rendercanvas.auto" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=10)


def test_desktop_loop_and_native_close(monkeypatch):
    from rendercanvas.offscreen import RenderCanvas

    from rebimboca import _viewport

    runs = []
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.gfx, "WgpuRenderer", lambda canvas: None)
    monkeypatch.setattr(
        _viewport, "loop", SimpleNamespace(run=lambda: runs.append(1))
    )
    paper = bim.Style()
    view = bim.View(overlay=paper)
    view.show()
    viewport = view._viewport
    assert runs == [1]
    assert viewport in _viewport._open_viewports
    material = viewport._background.material

    def unexpected_sync(view):
        pytest.fail("Background changes must not reconcile geometry")

    monkeypatch.setattr(viewport, "_sync", unexpected_sync)
    assert material.color_bottom_left == bim.styles.default.background
    paper.background = "blue"
    assert material.color_bottom_left == "blue"
    del paper.background
    assert material.color_bottom_left == bim.styles.default.background

    async def reuse():
        view.show()
        assert view._viewport is viewport
        assert runs == [1]

    asyncio.run(reuse())
    viewport._canvas.close()
    assert view._viewport is None
    assert viewport not in _viewport._open_viewports
    assert not paper._observers


def test_failed_first_draw_releases_viewport_and_allows_retry(monkeypatch):
    from rendercanvas.offscreen import RenderCanvas

    from rebimboca import _viewport

    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.gfx, "WgpuRenderer", lambda canvas: None)
    monkeypatch.setattr(_viewport, "loop", SimpleNamespace(run=lambda: None))
    paper = bim.Style(background="blue")
    review = bim.Style(paper)
    overlay = bim.Style(background="red")
    view = bim.View(overlay=bim.Style(review, overlay))
    failed = []

    def fail(canvas, draw):
        failed.append(canvas)
        raise RuntimeError("cannot schedule draw")

    with monkeypatch.context() as patch:
        patch.setattr(RenderCanvas, "request_draw", fail)
        with pytest.raises(RuntimeError, match="cannot schedule draw"):
            view.show()

    assert failed[0].get_closed()
    assert not _viewport._open_viewports
    assert view._viewport is None
    assert not paper._observers and not review._observers
    assert not overlay._observers
    assert view.overlay.sources == (review, overlay)
    view.show()
    assert view._viewport._background.material.color_bottom_left == "red"
    view.overlay = review
    assert view._viewport._background.material.color_bottom_left == "blue"
    view.close()


def test_notebook_returns_widget_without_running_another_loop():
    script = dedent("""\
        import asyncio
        import rebimboca as bim
        from rebimboca import _viewport
        from rendercanvas.anywidget import AnywidgetRenderCanvas

        def unexpected_run():
            raise AssertionError("Notebook owns its loop")

        _viewport.loop.run = unexpected_run
        _viewport.gfx.WgpuRenderer = lambda canvas: None

        async def main():
            paper = bim.Style()
            view = bim.View(overlay=paper)
            canvas = view.show()
            assert isinstance(canvas, AnywidgetRenderCanvas)
            assert view.show() is canvas
            paper.background = "red"
            view.close()
            assert canvas.get_closed()
            assert not _viewport._open_viewports

        asyncio.run(main())
    """)
    env = dict(os.environ, RENDERCANVAS_BACKEND="anywidget")
    env.pop("RENDERCANVAS_FORCE_OFFSCREEN", None)
    subprocess.run(
        [sys.executable, "-c", script], env=env, check=True, timeout=15
    )
