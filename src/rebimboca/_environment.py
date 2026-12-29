"""Declare shared scene conditions independently of content."""

from math import hypot

from . import _validate
from ._definition import Composition, Setting, _Definition, resolve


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
        _validate.color, default="white", doc="Scene background."
    )
    ambient_color = Setting(
        _validate.color, default="white", doc="Ambient light color."
    )
    ambient_intensity = Setting(
        _validate.at_least("ambient_intensity"),
        default=1.4,
        doc="Ambient light strength.",
    )
    sun_color = Setting(
        _validate.color, default="white", doc="Directional light color."
    )
    sun_intensity = Setting(
        _validate.at_least("sun_intensity"),
        default=2,
        doc="Directional light strength.",
    )
    sun_direction = Setting(
        _direction,
        default=_direction((3, -4, 8)),
        doc="Unit vector from the scene toward the sun in world coordinates.",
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
            **extra,
        )

    def resolve(self):
        """Resolve local and inherited scene conditions."""
        return resolve((self,))

    def explain(self):
        """Trace the sources of scene conditions."""
        from ._inspect import explain_definition

        return explain_definition(self, None, None)
