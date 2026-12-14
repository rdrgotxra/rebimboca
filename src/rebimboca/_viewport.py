"""Present resolved effects on a supplied or standalone canvas."""

import asyncio

import pygfx as gfx

# A window must survive even when opened with View().show().
_open_viewports = set()


class Surface:
    """Draw on a canvas owned by the host application."""

    def __init__(self, canvas, effects):
        self._canvas = canvas
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color(
            effects.get("background", "white")
        )
        self._scene.add(self._background)
        self._camera = gfx.PerspectiveCamera()
        self._renderer = gfx.WgpuRenderer(canvas)

    def show(self):
        """Schedule a frame on the host canvas."""
        self._canvas.request_draw(self._draw)

    def _draw(self):
        self._renderer.render(self._scene, self._camera)

    def update(self, effects):
        """Redraw only when the uniform color changes."""
        color = effects.get("background", "white")
        material = self._background.material
        if gfx.Color(color) != material.color_bottom_left:
            material.set_colors(color)
            self._canvas.request_draw()


class Viewport(Surface):
    """Own a standalone window or a notebook canvas for one view."""

    def __init__(self, effects, *, on_close):
        from rendercanvas.auto import RenderCanvas

        canvas = RenderCanvas(size=(400, 400), title="Rebimboca")
        try:
            super().__init__(canvas, effects)
            self._on_close = on_close
            canvas.add_event_handler(self._release, "close")
        except Exception:
            canvas.close()
            raise
        _open_viewports.add(self)

    def show(self):
        """Return a notebook widget or run a standalone desktop loop."""
        super().show()
        if hasattr(self._canvas, "_repr_mimebundle_"):
            return self._canvas
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            from rendercanvas.auto import loop

            loop.run()

    def close(self):
        """Close through the same cleanup path as native events."""
        try:
            self._canvas.close()
        finally:
            self._release()

    def _release(self, event=None):
        _open_viewports.discard(self)
        callback, self._on_close = self._on_close, None
        if callback is not None:
            callback(self)
