"""Declare shared scene conditions independently of content."""

from math import hypot
from numbers import Integral

from . import _validate
from ._definition import Composition, Setting, _Definition, resolve

_GLOBAL_ONLY = (
    "Environment applies to the entire view. Assign it to view.environment."
)


def _resolution(value):
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError("shadow_resolution expects an integer")
    if value not in (256, 512, 1024, 2048, 4096):
        raise ValueError(
            "shadow_resolution expects a power of two from 256 to 4096"
        )
    return int(value)


def _direction(value):
    if isinstance(value, (str, bytes)):
        raise TypeError("sun_direction expects three real numbers")
    try:
        x, y, z = value
    except (TypeError, ValueError) as error:
        raise ValueError("sun_direction expects a 3D vector") from error
    vector = tuple(_validate.finite(v, "sun_direction") for v in (x, y, z))
    if not any(vector):
        raise ValueError("sun_direction expects a nonzero 3D vector")
    scale = max(map(abs, vector))
    scaled = tuple(x / scale for x in vector)
    length = hypot(*scaled)
    return tuple(float(x / length) for x in scaled)


class Environment(_Definition):
    """Compose global scene conditions, with local overrides last."""

    __slots__ = ()
    composition = Composition()
    background = Setting(
        _validate.color,
        default="white",
        doc="Background color. A view inherits presets.default (#e3e9ee).",
    )
    ambient_color = Setting(
        _validate.color,
        default="white",
        doc="Ambient light color (default: white).",
    )
    ambient_intensity = Setting(
        _validate.at_least("ambient_intensity"),
        default=1.4,
        doc="Nonnegative ambient strength (default: 1.4). Zero disables it.",
    )
    sun_color = Setting(
        _validate.color,
        default="white",
        doc="Directional light color (default: white).",
    )
    sun_intensity = Setting(
        _validate.at_least("sun_intensity"),
        default=2,
        doc="Nonnegative sun strength (default: 2). Zero disables it.",
    )
    sun_direction = Setting(
        _direction,
        default=_direction((3, -4, 8)),
        doc="Nonzero world vector toward the sun, normalized on assignment. "
        "Default: normalized (3, -4, 8).",
    )

    shadows = Setting(
        bool, default=False, doc="Enable sun shadows (bool, default False)."
    )
    shadow_resolution = Setting(
        _resolution,
        default=2048,
        doc="Map size in pixels: 256, 512, 1024, 2048 (default) or 4096.",
    )
    shadow_bias = Setting(
        _validate.at_least("shadow_bias"),
        default=0.0001,
        doc="Nonnegative depth offset in shadow space (default 0.0001).",
    )

    def __init__(
        self,
        *sources,
        background=None,
        ambient_color=None,
        ambient_intensity=None,
        sun_color=None,
        sun_intensity=None,
        sun_direction=None,
        shadows=None,
        shadow_resolution=None,
        shadow_bias=None,
        name=None,
        description=None,
        **extra,
    ):
        super().__init__(
            sources,
            name,
            description,
            background=background,
            ambient_color=ambient_color,
            ambient_intensity=ambient_intensity,
            sun_color=sun_color,
            sun_intensity=sun_intensity,
            sun_direction=sun_direction,
            shadows=shadows,
            shadow_resolution=shadow_resolution,
            shadow_bias=shadow_bias,
            **extra,
        )

    def __matmul__(self, target):
        raise TypeError(_GLOBAL_ONLY)

    def resolve(self):
        """Resolve local and inherited scene conditions."""
        return resolve((self,))

    def explain(self):
        """Trace the sources of scene conditions."""
        from ._inspect import explain_definition

        return explain_definition(self, None, None)
