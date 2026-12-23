"""Declare view POVs and projections independently of presentations."""

from weakref import WeakSet


def _vec3(value):
    """Validate a three-number coordinate tuple."""
    try:
        x, y, z = value
    except (TypeError, ValueError) as error:
        raise ValueError("Expected three coordinates") from error
    return float(x), float(y), float(z)


class Camera:
    """Describe a world-space point of view and projection.

    The camera owns no canvas, renderer or controller. Presentations
    translate its world POV to local render cameras and subscribe to
    changes. Memory of the underlying pygfx camera is created lazily.
    """

    def __init__(
        self,
        projection="orthographic",
        *,
        position=None,
        target=None,
        up=(0, 0, 1),
        zoom=None,
        fov=None,
        width=None,
        height=None,
        depth_range=None,
        maintain_aspect=None,
    ):
        import pygfx as gfx

        if projection not in ("orthographic", "perspective"):
            raise ValueError(
                "Expected 'orthographic' or 'perspective' projection"
            )
        self._projection = projection
        self._listeners = WeakSet()
        self._target = None
        options = {}
        if zoom is not None:
            options["zoom"] = float(zoom)
        if width is not None:
            options["width"] = float(width)
        if height is not None:
            options["height"] = float(height)
        if depth_range is not None:
            options["depth_range"] = depth_range
        if maintain_aspect is not None:
            options["maintain_aspect"] = bool(maintain_aspect)
        if projection == "orthographic":
            if fov is not None:
                raise ValueError("Orthographic camera has no fov")
            self._camera = gfx.OrthographicCamera(**options)
        else:
            options["fov"] = 50.0 if fov is None else float(fov)
            self._camera = gfx.PerspectiveCamera(**options)
        self._camera.world.reference_up = _vec3(up)
        if position is not None:
            self._camera.local.position = _vec3(position)
        if target is not None:
            self._target = _vec3(target)
            self._camera.look_at(self._target)

    @property
    def projection(self):
        """The fixed projection kind: orthographic or perspective."""
        return self._projection

    @property
    def pygfx(self):
        """The underlying pygfx camera for advanced low-level access."""
        return self._camera

    @property
    def position(self):
        """The camera position in world coordinates."""
        return tuple(float(v) for v in self._camera.local.position)

    @position.setter
    def position(self, value):
        self._camera.local.position = _vec3(value)
        if self._target is not None:
            self._camera.look_at(self._target)
        self._notify()

    @property
    def target(self):
        """The current look-at target in world coordinates, or None."""
        return self._target

    @target.setter
    def target(self, value):
        self._target = None if value is None else _vec3(value)
        if self._target is not None:
            self._camera.look_at(self._target)
            self._notify()

    @property
    def up(self):
        """The world up vector used to orient the camera."""
        return tuple(float(v) for v in self._camera.world.reference_up)

    @up.setter
    def up(self, value):
        self._camera.world.reference_up = _vec3(value)
        if self._target is not None:
            self._camera.look_at(self._target)
        self._notify()

    @property
    def pov(self):
        """The position, target and up tuple of the camera."""
        return self.position, self._target, self.up

    @pov.setter
    def pov(self, value):
        if len(value) != 3:
            raise ValueError("Expected position, target and up")
        position, target, up = value
        self.set_pov(position, target, up=up)

    def set_pov(self, position, target, *, up=None):
        """Set position, look-at target and optional up vector."""
        self._camera.local.position = _vec3(position)
        if up is not None:
            self._camera.world.reference_up = _vec3(up)
        if target is None:
            self._target = None
        else:
            self._target = _vec3(target)
            self._camera.look_at(self._target)
        self._notify()

    def look_at(self, target, *, up=None):
        """Point the camera toward target, optionally changing up."""
        if up is not None:
            self._camera.world.reference_up = _vec3(up)
        self._target = _vec3(target)
        self._camera.look_at(self._target)
        self._notify()

    @property
    def fov(self):
        """The perspective field of view in degrees, or 0 when ortho."""
        return float(self._camera.fov)

    @fov.setter
    def fov(self, value):
        if self._projection != "perspective":
            raise ValueError("Orthographic camera has no fov")
        self._camera.fov = float(value)
        self._notify()

    @property
    def zoom(self):
        """The camera zoom factor."""
        return float(self._camera.zoom)

    @zoom.setter
    def zoom(self, value):
        self._camera.zoom = float(value)
        self._notify()

    @property
    def width(self):
        """The reference width of the view volume."""
        return float(self._camera.width)

    @width.setter
    def width(self, value):
        self._camera.width = float(value)
        self._notify()

    @property
    def height(self):
        """The reference height of the view volume."""
        return float(self._camera.height)

    @height.setter
    def height(self, value):
        self._camera.height = float(value)
        self._notify()

    @property
    def aspect(self):
        """The reference aspect ratio of the camera."""
        return float(self._camera.aspect)

    @aspect.setter
    def aspect(self, value):
        self._camera.aspect = float(value)
        self._notify()

    @property
    def depth_range(self):
        """The optional near and far clip range."""
        return self._camera.depth_range

    @depth_range.setter
    def depth_range(self, value):
        self._camera.depth_range = value
        self._notify()

    @property
    def maintain_aspect(self):
        """Whether the aspect ratio is maintained on resize."""
        return bool(self._camera.maintain_aspect)

    @maintain_aspect.setter
    def maintain_aspect(self, value):
        self._camera.maintain_aspect = bool(value)
        self._notify()

    @property
    def near(self):
        """The computed near clip plane."""
        return float(self._camera.near)

    @property
    def far(self):
        """The computed far clip plane."""
        return float(self._camera.far)

    def show_object(
        self,
        target,
        view_dir=None,
        *,
        up=None,
        scale=1,
        match_aspect=False,
        depth=None,
    ):
        """Frame a pygfx WorldObject or sphere (x, y, z, radius)."""
        result = self._camera.show_object(
            target,
            view_dir=view_dir,
            up=up,
            scale=scale,
            match_aspect=match_aspect,
            depth=depth,
        )
        if hasattr(target, "local"):
            self._target = _vec3(target.local.position)
        elif hasattr(target, "__len__") and len(target) == 4:
            self._target = _vec3(target[:3])
        else:
            self._target = None
        self._notify()
        return result

    def show_pos(self, target, *, up=None, depth=None):
        """Point toward a world position and fit its extent."""
        result = self._camera.show_pos(target, up=up, depth=depth)
        self._target = _vec3(target)
        self._notify()
        return result

    def show_rect(
        self,
        left,
        right,
        top,
        bottom,
        *,
        view_dir=None,
        up=None,
        depth=None,
    ):
        """Position and fit the camera to a world-space rectangle."""
        result = self._camera.show_rect(
            left,
            right,
            top,
            bottom,
            view_dir=view_dir,
            up=up,
            depth=depth,
        )
        self._target = None
        self._notify()
        return result

    def get_state(self):
        """Return pygfx camera state plus the named target."""
        state = self._camera.get_state()
        state["target"] = self._target
        return state

    def set_state(self, state):
        """Apply pygfx camera state, preserving target when supplied."""
        state = dict(state)
        target = state.pop("target", None)
        self._camera.set_state(state)
        self._target = None if target is None else _vec3(target)
        self._notify()

    def _local_state(self, origin):
        """Return state translated to layout-local coordinates."""
        state = self._camera.get_state()
        if origin is not None:
            position = state["position"]
            state["position"] = (
                position[0] - origin[0],
                position[1] - origin[1],
                position[2] - origin[2],
            )
        return state

    def _set_local_state(self, state, origin, target=None):
        """Copy local state back to world coordinates silently."""
        local = dict(state)
        if origin is not None:
            position = local["position"]
            local["position"] = (
                position[0] + origin[0],
                position[1] + origin[1],
                position[2] + origin[2],
            )
        self._camera.set_state(local)
        self._target = target

    def _attach(self, listener):
        self._listeners.add(listener)

    def _detach(self, listener):
        self._listeners.discard(listener)

    def _notify(self, exclude=None):
        for listener in tuple(self._listeners):
            if listener is not exclude:
                listener._on_camera_changed()

    def __repr__(self):
        return (
            f"Camera(projection={self._projection!r}, "
            f"position={self.position!r}, target={self._target!r})"
        )
