import pygfx as gfx
from rendercanvas.auto import RenderCanvas


class Viewport:
    def __init__(self, background, *, camera=None):
        self.camera = gfx.PerspectiveCamera() if camera is None else camera
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color(background)
        self._scene.add(self._background)

        self._canvas = RenderCanvas(size=(800, 600), title="Rebimboca")
        try:
            self._renderer = gfx.WgpuRenderer(self._canvas)
        except Exception:
            self._canvas.close()
            raise

    @property
    def closed(self):
        return self._canvas.get_closed()

    def show(self):
        self._canvas.request_draw(self._draw)

    def close(self):
        if not self.closed:
            self._canvas.close()

    def set_background(self, color):
        self._background.material.set_colors(color)
        self._canvas.request_draw()

    def _draw(self):
        self._renderer.render(self._scene, self.camera)
