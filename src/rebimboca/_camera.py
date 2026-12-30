"""Declare world-space framing independently of navigation."""

from numbers import Real

from . import _ifc, _validate
from ._definition import Composition, Setting, _Definition, resolve
from ._selection import _Expression, bind


def _vec3(value):
    try:
        x, y, z = value
    except (TypeError, ValueError) as error:
        raise ValueError("Expected three coordinates") from error
    return tuple(float(_validate.finite(v, "coordinate")) for v in (x, y, z))


def _direction(value):
    vector = _vec3(value)
    if not any(vector):
        raise ValueError("Expected a nonzero direction")
    return vector


def _target(value):
    if isinstance(value, _Expression) or _ifc.is_entity(value):
        return value
    if (
        not isinstance(value, (str, bytes, set, frozenset))
        and not callable(value)
        and not _ifc.is_model(value)
    ):
        value = tuple(value)
        if all(isinstance(v, Real) for v in value):
            return _vec3(value)
    return bind(value)


def _projection(value):
    if value not in ("orthographic", "perspective"):
        raise ValueError("Expected orthographic or perspective projection")
    return value


def _positive(value):
    if _validate.finite(value, "extent") <= 0:
        raise ValueError("Expected a positive value")
    return float(value)


def _fov(value):
    if not 1 <= _validate.finite(value, "fov") <= 179:
        raise ValueError("Expected fov between 1 and 179 degrees")
    return float(value)


def _depth_range(value):
    near, far = value
    if _validate.finite(near, "near") >= _validate.finite(far, "far"):
        raise ValueError("Expected near < far")
    return near, far


class Camera(_Definition):
    """Compose a projection, orientation and framing constraints."""

    __slots__ = ()
    composition = Composition()
    projection = Setting(
        _projection,
        default="orthographic",
        doc="Orthographic or perspective projection.",
    )
    position = Setting(_vec3, doc="World position of the eye.")
    direction = Setting(
        _direction,
        default=(-1, 1, -0.8),
        doc="Viewing direction for automatic framing.",
    )
    target = Setting(_target, doc="World point or visible elements to orbit.")
    up = Setting(_direction, default=(0, 0, 1), doc="World up vector.")
    zoom = Setting(_positive, default=1, doc="Projection zoom factor.")
    fov = Setting(
        _fov, default=50, doc="Perspective field of view in degrees."
    )
    width = Setting(_positive, doc="Reference projection width.")
    height = Setting(_positive, doc="Reference projection height.")
    depth_range = Setting(_depth_range, doc="Near and far clipping planes.")
    maintain_aspect = Setting(
        bool, default=True, doc="Preserve aspect on resize."
    )

    def __init__(
        self,
        *sources,
        projection=None,
        position=None,
        direction=None,
        target=None,
        up=None,
        zoom=None,
        fov=None,
        width=None,
        height=None,
        depth_range=None,
        maintain_aspect=None,
        name=None,
        description=None,
        **extra,
    ):
        if sources and isinstance(sources[0], str):
            if projection is not None:
                raise TypeError("Duplicate projection")
            projection, *sources = sources
        super().__init__(
            tuple(sources),
            name,
            description,
            projection=projection,
            position=position,
            direction=direction,
            target=target,
            up=up,
            zoom=zoom,
            fov=fov,
            width=width,
            height=height,
            depth_range=depth_range,
            maintain_aspect=maintain_aspect,
            **extra,
        )

    def resolve(self):
        """Resolve local and inherited camera declarations."""
        return resolve((self,))

    def explain(self):
        """Trace the sources of camera declarations."""
        from ._inspect import explain_definition

        return explain_definition(self, None, None)
