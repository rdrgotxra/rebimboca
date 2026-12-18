"""Present IFC surfaces with an internal orthographic camera."""

import asyncio

import pygfx as gfx
from rendercanvas.auto import RenderCanvas, loop

from ._ifc import is_entity, triangulate
from ._meshes import Batched
from ._view import select, selection

_DEFAULT_BACKGROUND = "white"
_DEFAULT_COLOR = "#c1c9d2"
_SELECTED = tuple(gfx.Color("#ff9d00"))

# Keep the presentation alive for View().show() and share CPU arrays
# only while a presentation still needs the corresponding elements.
_open_viewports = set()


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
        self._layout = Batched()
        self._shapes = {}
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
            else RenderCanvas(size=(720, 540), title="Rebimboca")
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
        element = self._layout.pick(
            info.get("world_object"), info.get("face_index", -1)
        )
        if element is None:
            select()
        elif "Shift" in event.modifiers:
            select(selection() ^ {element})
        else:
            select(element)

    def invalidate(self, model):
        """Drop stale triangles before any view reuses them."""
        self._shapes = {
            e: s for e, s in self._shapes.items() if e.file != model
        }

    def _sync(self, view):
        previous = self._shapes.keys()
        wanted = {e for e in view.source - view.exclude if is_entity(e)}
        shapes = {e: self._shapes[e] for e in wanted & previous}
        missing = wanted - shapes.keys()
        for other in _open_viewports:
            if not missing:
                break
            common = missing.intersection(other._shapes)
            shapes.update((e, other._shapes[e]) for e in common)
            missing -= common
        if missing:
            new = triangulate(missing)
            shapes.update((e, new.get(e)) for e in missing)
        self._shapes = shapes
        active = selection()
        appearances = {}
        for e, shape in shapes.items():
            if shape is None:
                continue
            props = view.resolve(e)
            opacity = props.get("opacity", 1)
            if not props.get("visible", True) or opacity == 0:
                continue
            color = tuple(gfx.Color(props.get("color", _DEFAULT_COLOR)))
            appearances[e] = (
                (_SELECTED, 1) if e in active else (color, opacity)
            )
        self._layout.update(shapes, appearances)
        if appearances and (not previous or self._controller is None):
            self._camera.show_object(
                self._layout.group, view_dir=(-1, 1, -0.8), up=(0, 0, 1)
            )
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
        self._renderer.render(self._scene, self._camera)

    def update(self, view):
        """Reconcile meshes and schedule a redraw."""
        color = view.resolve().get("background", _DEFAULT_BACKGROUND)
        material = self._background.material
        changed = gfx.Color(color) != material.color_bottom_left
        if changed:
            material.set_colors(color)
        had_shapes = bool(self._layout.group.children)
        self._sync(view)
        if changed or had_shapes or self._shapes:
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
        self._shapes.clear()
        callback, self._on_close = self._on_close, None
        if callback is not None:
            callback(self)
