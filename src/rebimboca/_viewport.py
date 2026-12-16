"""Present resolved effects using pygfx and RenderCanvas."""

import asyncio

import pygfx as gfx
from rendercanvas.auto import RenderCanvas, loop

from ._graphics import Graphics

_DEFAULT_BACKGROUND = "white"

# A window must survive even when opened with View().show().
_open_viewports = set()


class Viewport:
    """Own the graphics resources of one open presentation."""

    def __init__(self, effects, *, on_close):
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color(
            effects.get("background", _DEFAULT_BACKGROUND)
        )
        self._graphics = Graphics()
        self._fitted = set()
        key_light = gfx.DirectionalLight(intensity=2)
        key_light.local.position = (2, -3, 4)
        self._scene.add(
            self._background,
            self._graphics.group,
            gfx.AmbientLight(intensity=0.6),
            key_light,
        )
        self._camera = gfx.PerspectiveCamera()
        self._canvas = RenderCanvas(size=(400, 400), title="Rebimboca")
        try:
            self._renderer = gfx.WgpuRenderer(self._canvas)
            self._controller = gfx.OrbitController(
                self._camera, damping=0, register_events=self._renderer
            )
            self._on_close = on_close
            self._canvas.add_event_handler(self._release, "close")
        except Exception:
            self._canvas.close()
            raise
        _open_viewports.add(self)

    def show(self):
        """Return a notebook widget or run a standalone desktop loop."""
        self._canvas.request_draw(self._draw)
        if hasattr(self._canvas, "_repr_mimebundle_"):
            return self._canvas
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            loop.run()

    def _draw(self):
        self._renderer.render(self._scene, self._camera)

    def update(self, effects):
        """Redraw only when the uniform color changes."""
        color = effects.get("background", _DEFAULT_BACKGROUND)
        material = self._background.material
        if gfx.Color(color) != material.color_bottom_left:
            material.set_colors(color)
            self._canvas.request_draw()

    def sync(self, models, rules):
        """Reconcile meshes and fit the camera to new models."""
        models = tuple(models)
        changed = self._graphics.sync(models, rules)
        ids = {id(model) for model in models}
        if ids != self._fitted:
            self._fitted = ids
            self._fit()
        if changed:
            self._canvas.request_draw()

    def _fit(self):
        bounds = self._graphics.bounding_sphere()
        if bounds is not None:
            self._camera.show_object(
                bounds, view_dir=(-1, 1, -1), up=(0, 0, 1)
            )

    def close(self):
        """Close through the same cleanup path as native events."""
        try:
            self._canvas.close()
        finally:
            # A failed backend may not deliver its close event.
            self._release()

    def _release(self, event=None):
        _open_viewports.discard(self)
        callback, self._on_close = self._on_close, None
        if callback is not None:
            callback(self)
