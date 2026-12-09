"""Viewport lifecycle and widget output without a window or GPU."""

import os
import subprocess
import sys
from textwrap import dedent
from types import SimpleNamespace

import pytest

import rebimboca as bim


def test_scene_construction_does_not_load_graphics():
    script = dedent("""\
        import sys
        import rebimboca as bim

        bim.Scene().close()
        assert "pygfx" not in sys.modules
        assert "rendercanvas.auto" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=5)


def test_anywidget_backend_returns_a_displayable_canvas():
    script = dedent("""\
        import asyncio
        from types import SimpleNamespace

        import rebimboca as bim
        from rebimboca import _viewport
        from rendercanvas.anywidget import AnywidgetRenderCanvas

        _viewport.gfx.WgpuRenderer = lambda canvas: SimpleNamespace(
            render=lambda *args: None
        )

        async def main():
            scene = bim.Scene()
            canvas = scene.show()
            assert isinstance(canvas, AnywidgetRenderCanvas)
            assert scene.show() is canvas
            scene.close()

        asyncio.run(main())
    """)
    env = {**os.environ, "RENDERCANVAS_BACKEND": "anywidget"}
    subprocess.run(
        [sys.executable, "-c", script],
        check=True,
        env=env,
        timeout=10,
    )


def test_show_returns_displayable_canvases(monkeypatch):
    from rebimboca import _viewport

    canvases = []

    class WidgetCanvas:
        def __init__(self, **kwargs):
            canvases.append(self)

        def _repr_mimebundle_(self, **kwargs):
            return {}

        def get_closed(self):
            return False

        def request_draw(self, callback=None):
            pass

    monkeypatch.setattr(_viewport, "RenderCanvas", WidgetCanvas)
    monkeypatch.setattr(
        _viewport.gfx,
        "WgpuRenderer",
        lambda canvas: SimpleNamespace(render=lambda *args: None),
    )

    building, detail = bim.Scene(), bim.Scene()
    assert building.show() is canvases[0]
    assert building.show() is canvases[0]
    assert detail.show() is canvases[1]
    assert len(canvases) == 2


@pytest.mark.parametrize("close_method", ["native", "scene"])
def test_show_reuses_open_window_and_keeps_camera_on_reopen(
    monkeypatch, close_method
):
    from rendercanvas.auto import loop

    from rebimboca import _viewport

    canvases = []
    frames = []

    class Canvas:
        def __init__(self, **kwargs):
            self.closed = False
            self.close_count = 0
            self.draw_requests = 0
            canvases.append(self)

        def get_closed(self):
            return self.closed

        def close(self):
            self.close_count += 1
            self.closed = True

        def request_draw(self, callback=None):
            self.draw_requests += 1
            if callback is not None:
                self.draw = callback

    def render(scene, camera):
        color = scene.children[0].material.color_bottom_left.hex
        frames.append((color, camera))

    monkeypatch.setattr(_viewport, "RenderCanvas", Canvas)
    monkeypatch.setattr(
        _viewport.gfx,
        "WgpuRenderer",
        lambda canvas: SimpleNamespace(render=render),
    )

    def unexpected_run():
        pytest.fail("The host owns the event loop")

    monkeypatch.setattr(loop, "run", unexpected_run)

    parent = bim.Scene(background="#dce4e8")
    child = parent.derive()
    child.show()
    first = canvases[0]
    first.draw()

    parent.background = "#a0b0c0"
    assert first.draw_requests == 2
    first.draw()

    assert child.show() is None
    assert canvases == [first]
    assert first.draw_requests == 3

    if close_method == "native":
        first.close()
    else:
        child.close()
        child.close()
        assert child._viewport is None
    assert first.closed
    assert first.close_count == 1

    child.background = "#ada9a3"
    child.show()
    assert len(canvases) == 2
    canvases[-1].draw()

    assert [color for color, _ in frames] == ["#dce4e8", "#a0b0c0", "#ada9a3"]
    assert all(camera is frames[0][1] for _, camera in frames)
    assert child.parent is parent
