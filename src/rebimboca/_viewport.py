"""Connect scene presentation to pygfx and RenderCanvas."""

import pygfx as gfx
from rendercanvas.auto import RenderCanvas

from ._graphics import Graphics

# The host can hold canvases weakly; keep open presentations alive.
_open_viewports = set()


class Viewport:
    """Own one canvas and renderer without running the host event loop.

    The camera can outlive this viewport and be reused in a new one.
    """

    def __init__(self, background, *, title, on_close, camera=None):
        self.camera = gfx.PerspectiveCamera() if camera is None else camera
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color(background)
        self._graphics = Graphics()
        key_light = gfx.DirectionalLight(intensity=2)
        key_light.local.position = (2, -3, 4)
        self._scene.add(
            self._background,
            self._graphics.group,
            gfx.AmbientLight(intensity=0.6),
            key_light,
        )

        self._canvas = RenderCanvas(size=(400, 400), title=title)
        self._title = title
        try:
            self._renderer = gfx.WgpuRenderer(self._canvas)
            self._controller = gfx.OrbitController(
                self.camera, damping=0, register_events=self._renderer
            )
            self._on_close = on_close
            self._canvas.add_event_handler(self._release, "close")
        except Exception:
            self._canvas.close()
            raise
        _open_viewports.add(self)

    @property
    def closed(self):
        return self._canvas.get_closed()

    @property
    def output(self):
        """Return a notebook-displayable canvas, or `None`."""
        if callable(getattr(self._canvas, "_repr_mimebundle_", None)):
            return self._canvas
        return None

    def show(self):
        self._canvas.request_draw(self._draw)
        return self.output

    def close(self):
        if not self.closed:
            self._canvas.close()

    def _release(self, event):
        _open_viewports.discard(self)
        callback, self._on_close = self._on_close, None
        if callback is not None:
            callback(self)

    def sync_meshes(
        self, sources, layers, visible, *, redraw=False, request_draw=True
    ):
        changed = self._graphics.sync(sources, layers, visible)
        has_meshes = bool(self._graphics.meshes)
        if request_draw and (changed or (redraw and has_meshes)):
            self._canvas.request_draw()
        return has_meshes

    def pick(self, position):
        return self._graphics.pick_info(self._renderer.get_pick_info(position))

    def fit(self):
        bounds = self._graphics.bounding_sphere()
        if bounds is not None:
            self.camera.show_object(bounds, view_dir=(-1, 1, -1), up=(0, 0, 1))

    def set_title(self, title):
        if title != self._title:
            self._canvas.set_title(title)
            self._title = title

    def set_background(self, color):
        color = gfx.Color(color)
        material = self._background.material
        if color == material.color_bottom_left:
            return
        material.set_colors(color)
        self._canvas.request_draw()

    def _draw(self):
        self._renderer.render(self._scene, self.camera)
