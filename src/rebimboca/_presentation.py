"""Render a view on a supplied canvas without starting an event loop."""

import struct
import zlib

import numpy as np
import pygfx as gfx

from . import _runtime
from ._environment import Environment
from ._material import Palette
from ._meshes import CELL_SIZE, Layout, bounds, by_surface
from ._view import View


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


class _OrbitController(gfx.OrbitController):
    """Notify its presentation when the controller updates a camera."""

    def __init__(self, camera=None, *, on_change, **kwargs):
        self._on_change = on_change
        super().__init__(camera, **kwargs)

    def _update_cameras(self):
        state = super()._update_cameras()
        self._on_change()
        return state


class Presentation:
    """Own one canvas, its camera and the visible mesh layout."""

    def __init__(self, view, *, canvas, key=by_surface):
        self._view = view
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color("black")
        self._ambient = gfx.AmbientLight()
        self._sun = gfx.DirectionalLight()
        self._pending = False
        self._environment = None
        self._apply_environment(view)
        self._layout = Layout(key=key)
        self._palette = Palette()
        self._needs_fit = True
        self._fitted_bounds = None
        self._shadow_members = None
        self._shadow_bounds = None
        self._free_camera = gfx.OrthographicCamera()
        self._camera = self._free_camera
        self._external_camera = None
        self._proxy_camera = None
        self._syncing_camera = False
        self._scene.add(
            self._background,
            self._layout.group,
            self._layout.pick_group,
            self._ambient,
            self._sun,
        )
        self._canvas = canvas
        self._down = None
        try:
            self._renderer = gfx.WgpuRenderer(self._canvas)
            self._canvas.add_event_handler(self._release, "close")
            self._controller = None
            self._bind_camera(view.camera)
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
        if not isinstance(value, View):
            raise TypeError("Expected a View")
        if value is previous:
            return
        previous_external = self._external_camera
        camera_state = self._camera.get_state()
        needs_fit = self._needs_fit
        self._fitted_bounds = None
        self.reset_framing()
        try:
            self._bind_camera(value.camera)
            self.update(value)
        except Exception:
            self._needs_fit = needs_fit
            self._bind_camera(previous_external)
            self._camera.set_state(camera_state)
            self._apply_environment(previous)
            self.update(previous)
            raise
        previous._detach(self)
        self._view = value
        value._presentations.add(self)

    def _new_proxy_camera(self, camera):
        if camera.projection == "orthographic":
            return gfx.OrthographicCamera()
        return gfx.PerspectiveCamera()

    def _sync_external_camera(self):
        if self._external_camera is None:
            return
        state = self._external_camera._local_state(self._layout.origin)
        self._camera.set_state(state)
        self._apply_controller_target()

    def _apply_controller_target(self):
        if self._controller is None:
            return
        target = None
        if self._external_camera is not None:
            target = self._external_camera.target
            if target is not None and self._layout.origin is not None:
                origin = self._layout.origin
                target = (
                    float(target[0] - origin[0]),
                    float(target[1] - origin[1]),
                    float(target[2] - origin[2]),
                )
        self._controller.target = target

    def _bind_camera(self, camera):
        if camera is self._external_camera:
            if camera is not None:
                self._sync_external_camera()
            return
        old_wrapper = self._external_camera
        old_camera = self._camera
        if old_wrapper is not None:
            old_wrapper._detach(self)
        if camera is not None:
            self._external_camera = camera
            self._proxy_camera = self._new_proxy_camera(camera)
            self._camera = self._proxy_camera
        else:
            self._external_camera = None
            self._proxy_camera = None
            self._camera = self._free_camera
        if self._controller is not None and old_camera is not self._camera:
            self._controller.remove_camera(old_camera)
            self._controller.add_camera(self._camera)
        if self._external_camera is not None:
            self._sync_external_camera()
            camera._attach(self)
        else:
            self._apply_controller_target()
        self._canvas.request_draw()

    def _on_camera_changed(self):
        if self.view is None or self._external_camera is None:
            return
        self._sync_external_camera()
        self._canvas.request_draw()

    def _controller_changed(self):
        if self._external_camera is None:
            self._canvas.request_draw()
            return
        if self._syncing_camera:
            return
        self._syncing_camera = True
        try:
            origin = self._layout.origin
            state = self._camera.get_state()
            target = None
            if self._controller is not None:
                target = self._controller.target
            if target is not None and origin is not None:
                target = (
                    float(target[0] + origin[0]),
                    float(target[1] + origin[1]),
                    float(target[2] + origin[2]),
                )
            self._external_camera._set_local_state(state, origin, target)
        finally:
            self._syncing_camera = False
        self._external_camera._notify(exclude=self)
        self._canvas.request_draw()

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

    def _extent(self, parts, fit, shadows):
        """Reuse bounds across finish edits and changes in batching."""
        if not shadows or not parts:
            self._shadow_members = self._shadow_bounds = None
            return bounds(parts) if fit and parts else None
        # A new placement or tessellation replaces the Occurrence.
        members = frozenset(part.occurrence for part in parts.values())
        if members != self._shadow_members:
            self._shadow_bounds = bounds(parts)
            self._shadow_members = members
        return self._shadow_bounds

    def _sync(self, view):
        visible, shapes = view._representation()
        shadows = self._environment["shadows"]
        parts = self._palette.resolve(visible, shapes, shadows=shadows)
        fit = self._needs_fit and self._external_camera is None
        extent = self._extent(parts, fit, shadows)
        if fit and parts:
            low, high = extent
            if self._fitted_bounds is not None:
                previous = self._fitted_bounds
                same = np.allclose(low, previous[0]) and np.allclose(
                    high, previous[1]
                )
                fit = not same
            if fit:
                self._fitted_bounds = low.copy(), high.copy()
        self._layout.update(parts, reframe=fit, extent=extent)
        meshes = self._layout.group.children
        self._shadow_pass = (
            shadows
            and any(m.cast_shadow for m in meshes)
            and any(m.receive_shadow for m in meshes)
        )
        if self._shadow_pass:
            low, high = extent
            self._shadow_center = (low + high) / 2 - self._layout.origin
            # A sphere around the visible bounds also fits rotated sun
            # directions. Allow a margin for depth filtering at the rim.
            span = max(float(np.linalg.norm(high - low)) * 1.05, 0.01)
            self._shadow_span = span
            camera = self._sun.shadow.camera
            camera.width = camera.height = span
            camera.depth_range = (span * 0.45, span * 1.55)
        if self._external_camera is not None:
            self._sync_external_camera()
        # Pickable colors are written only by pickable batches, but
        # every batch writes depth. Draw pickable batches first so a
        # click can reach selectable geometry behind a non-selectable
        # surface.
        for mesh in self._layout.group.children:
            mesh.render_order = 0 if mesh.material.pick_write else 1
        # Weighted materials skip depth writes; proxies resolve
        # picks last.
        for proxy in self._layout.pick_group.children:
            proxy.render_order = 2
        if not parts:
            return
        if fit and self._external_camera is None:
            self._camera.show_object(
                self._layout.group, view_dir=(-1, 1, -0.8), up=(0, 0, 1)
            )
            self._needs_fit = False
        if self._controller is None:
            self._controller = _OrbitController(
                self._camera,
                on_change=self._controller_changed,
                register_events=self._renderer,
            )
            self._apply_controller_target()
            self._renderer.add_event_handler(
                self._pointer, "pointer_down", "pointer_up"
            )

    def _draw(self):
        if self._pending:
            self._sync(self._view)
            self._pending = False
        # Shift the model and camera together before GPU conversion.
        # Keep the controller and picking in the original scene frame.
        camera = self._camera
        offset = camera.local.position.copy()
        shift = max(abs(offset)) >= CELL_SIZE / 2
        self._sun.cast_shadow = self._shadow_pass and self._sun.intensity > 0
        if self._sun.cast_shadow:
            center = (
                self._shadow_center - offset if shift else self._shadow_center
            )
            self._sun.target.local.position = center
            self._sun.local.position = (
                center + self._direction * self._shadow_span
            )
        else:
            self._sun.target.local.position = (0, 0, 0)
            self._sun.local.position = self._direction
        if not shift:
            self._renderer.render(self._scene, camera)
            return
        group = self._layout.group
        pick_group = self._layout.pick_group
        try:
            group.local.position = -offset
            pick_group.local.position = -offset
            camera.local.position = (0, 0, 0)
            self._renderer.render(self._scene, camera)
        finally:
            camera.local.position = offset
            group.local.position = (0, 0, 0)
            pick_group.local.position = (0, 0, 0)

    def _apply_environment(self, view):
        """Only a shadow toggle can change how surfaces are batched."""
        props = view.resolve()
        values = {
            setting.name: props.get(setting.name, setting.default)
            for setting in (
                Environment.background,
                Environment.ambient_color,
                Environment.ambient_intensity,
                Environment.sun_color,
                Environment.sun_intensity,
                Environment.sun_direction,
                Environment.shadows,
                Environment.shadow_bias,
            )
        }
        if self._environment == values:
            return False
        if (
            self._environment
            and self._environment["shadows"] != values["shadows"]
        ):
            self._pending = True
        self._sun.shadow.bias = values["shadow_bias"]
        self._background.material.set_colors(values["background"])
        self._ambient.color = values["ambient_color"]
        self._ambient.intensity = values["ambient_intensity"]
        self._sun.color = values["sun_color"]
        self._sun.intensity = values["sun_intensity"]
        self._direction = np.asarray(values["sun_direction"])
        self._environment = values
        return True

    def update(self, view, *, view_only=False):
        """Coalesce visual edits until the next draw."""
        if view_only:
            if self._apply_environment(view):
                self._canvas.request_draw()
            return
        # Replacing a style can also replace inherited scene conditions.
        self._apply_environment(view)
        self._bind_camera(view.camera)
        if view is not self._view or _runtime.updating():
            self._sync(view)
            self._pending = False
        else:
            self._pending = True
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
        if self._external_camera is not None:
            self._external_camera._detach(self)
            self._external_camera = None
        self._view._detach(self)
        self._view = None
        self._layout.clear()
        self._shadow_members = self._shadow_bounds = None
        self._palette = None
