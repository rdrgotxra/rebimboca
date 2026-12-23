"""Render a view on a supplied canvas without starting an event loop."""

import struct
import zlib

import numpy as np
import pygfx as gfx

from . import _validate
from ._materials import Palette
from ._meshes import CELL_SIZE, Layout, bounds, by_surface
from ._style import _FALLBACK_BACKGROUND


def _background_color(view):
    return view.resolve().get("background", _FALLBACK_BACKGROUND)


def render(view, size):
    """Draw a temporary presentation without a desktop window."""
    from rendercanvas.offscreen import RenderCanvas as Offscreen

    presentation = Presentation(
        view, canvas=Offscreen(size=size, pixel_ratio=1)
    )
    try:
        return np.asarray(presentation.canvas.draw()).copy()
    finally:
        presentation.close()


def save(view, path, size):
    """Render a view and write it as an RGBA PNG using the stdlib."""
    rgba = render(view, size)
    height, width, _ = rgba.shape
    rows = b"".join(b"\x00" + row.tobytes() for row in rgba)

    def chunk(tag, data):
        checksum = zlib.crc32(tag + data) & 0xFFFFFFFF
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", checksum)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", header)
    png += chunk(b"IDAT", zlib.compress(rows, 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as file:
        file.write(png)


class Presentation:
    """Own one canvas, its camera and the visible mesh layout."""

    def __init__(self, view, *, canvas, key=by_surface):
        self._view = view
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color(_background_color(view))
        self._layout = Layout(key=key)
        self._palette = Palette()
        self._needs_fit = True
        self._fitted_bounds = None
        self._camera = gfx.OrthographicCamera()
        sun = gfx.DirectionalLight(intensity=2)
        sun.local.position = (3, -4, 8)
        self._scene.add(
            self._background,
            self._layout.group,
            gfx.AmbientLight(intensity=1.4),
            sun,
        )
        self._canvas = canvas
        self._down = None
        try:
            self._renderer = gfx.WgpuRenderer(self._canvas)
            self._canvas.add_event_handler(self._release, "close")
            self._controller = None
            self._sync(view)
            view._presentations.add(self)
            canvas.request_draw(self._draw)
        except Exception:
            self.close()
            raise

    @property
    def canvas(self):
        """The canvas supplied by the host."""
        return self._canvas

    @property
    def view(self):
        """The current definition, or None after closing."""
        return self._view

    @view.setter
    def view(self, value):
        previous = self._view
        if previous is None:
            raise RuntimeError("Presentation is closed")
        value = _validate.view(value)
        if value is previous:
            return
        camera_state = self._camera.get_state()
        needs_fit = self._needs_fit
        self._fitted_bounds = None
        self.reset_framing()
        try:
            self.update(value)
        except Exception:
            self._needs_fit = needs_fit
            self.update(previous)
            self._camera.set_state(camera_state)
            raise
        previous._presentations.discard(self)
        self._view = value
        value._presentations.add(self)

    def _pointer(self, event):
        if self.view is None:
            return
        if event.type == "pointer_down":
            self._down = (event.x, event.y) if event.button == 1 else None
            return
        start, self._down = self._down, None
        if (
            event.button != 1
            or not start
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
            self.view.selection.set()
        elif "Shift" in event.modifiers:
            self.view.selection.set(self.view.selection() ^ {element})
        else:
            self.view.selection.set(element)

    def reset_framing(self):
        """Fit again when the entire scene has been invalidated."""
        self._needs_fit = True

    def _sync(self, view):
        visible = view._visible()
        shapes = view._geometry.shapes(visible.keys())
        parts = self._palette.resolve(visible, shapes)
        fit = self._needs_fit
        if fit and parts:
            low, high = bounds(parts)
            if self._fitted_bounds is not None:
                previous = self._fitted_bounds
                same = np.allclose(low, previous[0]) and np.allclose(
                    high, previous[1]
                )
                fit = not same
            if fit:
                self._fitted_bounds = low.copy(), high.copy()
        self._layout.update(parts, reframe=fit)
        # Pickable colors are written only by pickable batches, but
        # every batch writes depth. Draw pickable batches first so a
        # click can reach selectable geometry behind a non-selectable
        # surface.
        for mesh in self._layout.group.children:
            mesh.render_order = 0 if mesh.material.pick_write else 1
        if not parts:
            return
        if fit:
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

    def _draw(self):
        # Shift the model and camera together before GPU conversion.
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
        """Reconcile meshes and schedule a redraw.

        ``view_only`` refreshes only the background and defers
        mesh work.
        """
        color = _background_color(view)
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
        if self._view is None:
            return
        try:
            self._canvas.close()
        finally:
            self._release()

    def _release(self, event=None):
        if self._view is None:
            return
        self._view._presentations.discard(self)
        self._view = None
        self._layout.clear()
        self._palette = None
