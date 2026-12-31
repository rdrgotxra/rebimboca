"""Render a view on a supplied canvas without starting an event loop."""

import struct
import zlib

import numpy as np
import pygfx as gfx

from . import _runtime
from ._camera import Camera
from ._environment import Environment
from ._material import Palette
from ._meshes import CELL_SIZE, Layout, bounds, by_surface
from ._selection import _Expression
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
        self._parts = {}
        self._camera_pending = False
        self._environment = None
        self._apply_environment(view)
        self._layout = Layout(key=key)
        self._palette = Palette()
        self._needs_fit = True
        self._fitted_bounds = None
        self._extent_members = None
        self._bounds = None
        self._free_camera = gfx.OrthographicCamera()
        self._camera = self._free_camera
        self._framing = self._last_target = None
        self._pivot = self._free_pivot = None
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
        previous_external = self._camera
        camera_state = self._camera.get_state()
        needs_fit = self._needs_fit
        self._fitted_bounds = None
        self.reset_framing()
        try:
            self._framing = self._last_target = None
            self.update(value)
        except Exception:
            self._needs_fit = needs_fit
            self._use_camera(previous_external, self._pivot)
            self._camera.set_state(camera_state)
            self._apply_environment(previous)
            self.update(previous)
            raise
        previous._detach(self)
        self._view = value
        value._presentations.add(self)

    def _use_camera(self, camera, pivot):
        if self._controller is not None:
            if camera is not self._camera:
                self._controller.remove_camera(self._camera)
                self._controller.add_camera(camera)
            self._controller.target = pivot
        self._camera = camera
        self._pivot = pivot

    def _frame_camera(self, view, parts, extent, settings):
        if not settings and not view.camera:
            if self._camera is not self._free_camera:
                self._use_camera(self._free_camera, self._free_pivot)
            self._framing = self._last_target = None
            return
        if not parts:
            return
        origin = self._layout.origin
        if settings.get("projection") != "perspective":
            settings.pop("fov", None)
        low, high = extent
        center = (low + high) / 2
        target = settings.get("target")
        if isinstance(target, tuple):
            center = np.asarray(target)
        elif target is not None:
            members = target() if isinstance(target, _Expression) else {target}
            subset = {k: v for k, v in parts.items() if k[0] in members}
            if subset:
                a, b = bounds(subset)
                center = (a + b) / 2
                self._last_target = target, center
            elif (
                self._last_target is not None
                and self._last_target[0] is target
            ):
                center = self._last_target[1]
        pivot = center - origin
        radius = max(float(np.linalg.norm(high - low)) / 2, 0.001)
        framing = settings, tuple(pivot), tuple(origin), radius
        if framing == self._framing:
            return
        if settings.get("projection") == "perspective":
            camera = gfx.PerspectiveCamera(
                fov=settings.get("fov", Camera.fov.default)
            )
        else:
            camera = gfx.OrthographicCamera()
        direction = settings.get("direction", Camera.direction.default)
        up = settings.get("up", Camera.up.default)
        if "position" in settings and (
            target is not None or "direction" not in settings
        ):
            vector = center - np.asarray(settings["position"])
            if np.linalg.norm(vector) > 1e-10:
                direction = vector
        # A vertical view needs a reference axis in the image plane.
        unit = np.asarray(direction) / np.linalg.norm(direction)
        if np.linalg.norm(np.cross(unit, up)) < 1e-9:
            up = (0, 1, 0) if abs(unit[1]) < 0.99 else (1, 0, 0)
        camera.show_object((*pivot, radius), view_dir=direction, up=up)
        if "position" in settings:
            camera.local.position = np.asarray(settings["position"]) - origin
            if target is None and "direction" in settings:
                pivot = camera.local.position + unit * max(
                    np.linalg.norm(pivot - camera.local.position), radius
                )
        if np.linalg.norm(camera.local.position - pivot) < 1e-10:
            # Orthographic fitting can put the eye on the pivot.
            camera.local.position = pivot - camera.world.forward * radius
        camera.look_at(pivot)
        for key in (
            "zoom",
            "width",
            "height",
            "depth_range",
            "maintain_aspect",
        ):
            if key in settings:
                setattr(camera, key, settings[key])
        self._use_camera(camera, pivot)
        self._framing = framing

    def _controller_changed(self):
        self._canvas.request_draw()
        # Only a directly shared camera synchronizes navigation.
        if self.view is None or not self.view.camera:
            return
        for view in _runtime.camera_peers(self.view):
            for port in tuple(view._presentations):
                if port is self or getattr(port, "_framing", None) is None:
                    continue
                offset = self._layout.origin - port._layout.origin
                state = self._camera.get_state()
                state["position"] = state["position"] + offset
                port._camera.set_state(state)
                pivot = self._controller.target
                port._use_camera(
                    port._camera, None if pivot is None else pivot + offset
                )
                port._canvas.request_draw()

    def _pointer(self, event):
        if self.view is None or _runtime.updating():
            self._down = None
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

    def _extent(self, parts, needed=True):
        """Reuse bounds across finish edits and changes in batching."""
        if not needed or not parts:
            self._extent_members = self._bounds = None
            return None
        # A new placement or tessellation replaces the Occurrence.
        members = frozenset(part.occurrence for part in parts.values())
        if members != self._extent_members:
            self._bounds = bounds(parts)
            self._extent_members = members
        return self._bounds

    def _sync(self, view):
        visible, shapes = view._representation()
        if self._view is None:
            # A desktop close event can arrive during tessellation.
            return
        shadows = self._environment["shadows"]
        parts = self._palette.resolve(visible, shapes, shadows=shadows)
        self._parts = parts
        self._camera_pending = False
        settings = view._camera_settings()
        external = bool(view.camera or settings)
        fit = self._needs_fit and not external
        extent = self._extent(parts, fit or external or shadows)
        fit = self._update_layout(parts, fit, extent)
        self._update_shadows(shadows, extent)
        self._frame_camera(view, parts, extent, settings)
        self._order_picking()
        if parts:
            self._update_navigation(fit)

    def _update_layout(self, parts, fit, extent):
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
        return fit

    def _update_shadows(self, shadows, extent):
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

    def _order_picking(self):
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

    def _update_navigation(self, fit):
        if fit:
            self._camera.show_object(
                self._layout.group, view_dir=(-1, 1, -0.8), up=(0, 0, 1)
            )
            self._free_pivot = self._camera.local.position.copy()
            self._camera.local.position = (
                self._free_pivot
                - self._camera.world.forward * self._camera.depth / 2
            )
            self._use_camera(self._camera, self._free_pivot)
            self._needs_fit = False
        if self._controller is None:
            self._controller = _OrbitController(
                self._camera,
                on_change=self._controller_changed,
                register_events=self._renderer,
            )
            self._controller.target = self._pivot
            self._renderer.add_event_handler(
                self._pointer, "pointer_down", "pointer_up"
            )

    def _draw(self):
        if self._pending and not _runtime.updating():
            self._sync(self._view)
            self._pending = False
        elif self._camera_pending and not _runtime.updating():
            self._frame_camera(
                self._view,
                self._parts,
                self._extent(self._parts),
                self._view._camera_settings(),
            )
            self._camera_pending = False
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
        if self._view is None:
            return
        if view_only:
            if not self._apply_environment(view):
                self._camera_pending = True
                if self._needs_fit and not (
                    view.camera or view._camera_settings()
                ):
                    self._pending = True
            self._canvas.request_draw()
            return
        # Replacing a style can also replace inherited scene conditions.
        self._apply_environment(view)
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
        self._view._detach(self)
        self._view = None
        self._layout.clear()
        self._parts.clear()
        self._extent_members = self._bounds = None
        self._palette = None
