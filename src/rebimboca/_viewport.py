"""Present IFC surfaces with an internal orthographic camera."""

import asyncio

import pygfx as gfx
from rendercanvas.auto import RenderCanvas, loop

from ._materials import Palette
from ._meshes import CELL_SIZE, Layout, by_surface
from ._session import session

_DEFAULT_BACKGROUND = "white"

# Keep the presentation alive for View().show().
_open_viewports = set()


def _title(name):
    return f"Rebimboca - {name}" if name else "Rebimboca"


def render(view, size):
    """Draw a temporary viewport without opening a desktop window."""
    import numpy as np
    from rendercanvas.offscreen import RenderCanvas as Offscreen

    viewport = Viewport(
        view, on_close=None, canvas=Offscreen(size=size, pixel_ratio=1)
    )
    try:
        viewport._canvas.request_draw(viewport._draw)
        return np.asarray(viewport._canvas.draw()).copy()
    finally:
        viewport.close()


class Viewport:
    """Own one canvas, its camera and the visible mesh layout."""

    def __init__(self, view, *, on_close, canvas=None):
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color(
            view.resolve().get("background", _DEFAULT_BACKGROUND)
        )
        self._layout = Layout(key=by_surface)
        self._palette = Palette()
        self._needs_fit = True
        self._camera = gfx.OrthographicCamera()
        sun = gfx.DirectionalLight(intensity=2)
        sun.local.position = (3, -4, 8)
        self._scene.add(
            self._background,
            self._layout.group,
            gfx.AmbientLight(intensity=1.4),
            sun,
        )
        self._canvas = (
            canvas
            if canvas is not None
            else RenderCanvas(
                size=(720, 540), title=_title(session.views._name(view))
            )
        )
        self._on_close = on_close
        self._down = None
        try:
            self._renderer = gfx.WgpuRenderer(self._canvas)
            self._canvas.add_event_handler(self._release, "close")
            self._controller = None
            self._sync(view)
        except Exception:
            self.close()
            raise
        _open_viewports.add(self)

    def _pointer(self, event):
        if event.type == "pointer_down":
            self._down = (event.x, event.y) if event.button == 1 else None
            return
        start, self._down = self._down, None
        if (
            not start
            or (start[0] - event.x) ** 2 + (start[1] - event.y) ** 2 > 16
        ):
            return
        info = event.pick_info
        part = self._layout.pick(
            info.get("world_object"),
            info.get("face_index", -1),
            info.get("instance_index"),
        )
        element = part[0] if part is not None else None
        if element is None:
            session.select()
        elif "Shift" in event.modifiers:
            session.select(session.selection() ^ {element})
        else:
            session.select(element)

    def set_title(self, name):
        self._canvas.set_title(_title(name))

    def reset_framing(self):
        """Fit again when the entire scene has been invalidated."""
        self._needs_fit = True

    def _sync(self, view):
        visible = view._visible()
        shapes = view._geometry.shapes(visible.keys())
        parts = self._palette.resolve(visible, shapes)
        self._layout.update(parts, reframe=self._needs_fit)
        if not parts or not self._needs_fit:
            return
        self._camera.show_object(
            self._layout.group, view_dir=(-1, 1, -0.8), up=(0, 0, 1)
        )
        self._needs_fit = False
        if self._controller is None:
            self._controller = gfx.OrbitController(
                self._camera, register_events=self._renderer
            )
            self._renderer.add_event_handler(
                self._pointer, "pointer_down", "pointer_up"
            )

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
        # Shift site and camera together before GPU conversion.
        # Keep the controller and picking in the original scene frame.
        camera = self._camera
        offset = camera.local.position.copy()
        if max(abs(offset)) < CELL_SIZE / 2:
            self._renderer.render(self._scene, camera)
            return
        group = self._layout.group
        try:
            group.local.position = -offset
            camera.local.position = (0, 0, 0)
            self._renderer.render(self._scene, camera)
        finally:
            camera.local.position = offset
            group.local.position = (0, 0, 0)

    def update(self, view, *, view_only=False):
        """Reconcile meshes and schedule a redraw."""
        color = view.resolve().get("background", _DEFAULT_BACKGROUND)
        material = self._background.material
        changed = gfx.Color(color) != material.color_bottom_left
        if changed:
            material.set_colors(color)
        if view_only:
            if changed:
                self._canvas.request_draw()
            return
        had_shapes = bool(self._layout.group.children)
        self._sync(view)
        if changed or had_shapes or self._layout.group.children:
            self._canvas.request_draw()

    def close(self):
        """Close through the same cleanup path as native events."""
        try:
            self._canvas.close()
        finally:
            self._release()

    def _release(self, event=None):
        _open_viewports.discard(self)
        self._layout.clear()
        self._palette = None
        callback, self._on_close = self._on_close, None
        if callback is not None:
            callback(self)
