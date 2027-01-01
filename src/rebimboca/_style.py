"""Declare visual properties and compose shared styles."""

from math import hypot

from . import _validate
from ._definition import Composition, Setting, _Content, _Definition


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


class Style(_Content, _Definition):
    """Compose styles in order, then apply local declarations.

    Restrictions filter content. Background, lights and shadows apply
    to the whole view. Call a style to derive a live specialization.
    """

    __slots__ = ()
    composition = Composition(restrictions=True)

    opacity = Setting(
        _validate.unit("opacity"),
        doc="Opacity from 0 to 1. Defaults to IFC opacity, otherwise 1.",
    )
    color = Setting(
        _validate.color,
        doc="Override the IFC color with a string, tuple or pygfx Color.",
    )
    model = Setting(
        _validate.choice("model", "phong", "pbr", "unlit"),
        default="phong",
        doc="Lighting model: 'phong' (default), 'pbr' or 'unlit'.",
    )
    shading = Setting(
        _validate.choice("shading", "smooth", "flat"),
        default="smooth",
        doc="Lit normals: 'smooth' (default) or 'flat'.",
    )
    blend = Setting(
        _validate.choice(
            "blend",
            "auto",
            "solid",
            "blend",
            "weighted_blend",
            "dither",
            "bayer",
        ),
        doc="Blend mode: 'auto', 'solid', 'blend', 'weighted_blend', "
        "'dither' or 'bayer'. Defaults to 'weighted_blend' for translucent "
        "surfaces and 'auto' otherwise.",
    )
    side = Setting(
        _validate.choice("side", "front", "back", "both"),
        default="both",
        doc="Faces to draw: 'front', 'back' or 'both' (default).",
    )
    roughness = Setting(
        _validate.unit("roughness"),
        default=0.5,
        doc="PBR roughness from 0 to 1.",
    )
    metallic = Setting(
        _validate.unit("metallic"),
        default=0,
        doc="PBR metallic factor from 0 to 1.",
    )
    shininess = Setting(
        _validate.at_least("shininess"),
        default=30,
        doc="Nonnegative Phong highlight exponent (default: 30).",
    )
    specular = Setting(
        _validate.color,
        default="#494949",
        doc="Phong highlight color (default: #494949).",
    )
    emissive = Setting(
        _validate.color,
        default="black",
        doc="Lit emission color (default: black, no emission).",
    )
    emissive_intensity = Setting(
        _validate.at_least("emissive_intensity"),
        default=1,
        doc="Nonnegative emission (default: 1). Zero disables it.",
    )
    wireframe = Setting(
        bool,
        default=False,
        doc="Draw triangle edges only (bool, default False).",
    )
    wireframe_thickness = Setting(
        _validate.at_least("wireframe_thickness", 0.01),
        default=1,
        doc="Wireframe width in logical pixels (minimum: 0.01, default: 1).",
    )

    visible = Setting(
        bool,
        default=True,
        doc="Whether content is drawn (bool, default True).",
    )
    selectable = Setting(
        bool, default=True, doc="Allow pointer selection (bool, default True)."
    )
    highlightable = Setting(
        bool,
        default=True,
        doc="Apply automatic selection feedback (bool, default True). "
        "Explicit cursor rules still apply when False.",
    )
    cast_shadow = Setting(
        bool,
        doc="Override shadow casting (bool). By default only opaque "
        "surfaces cast, using opacity before selection feedback.",
    )
    receive_shadow = Setting(
        bool,
        default=True,
        doc="Receive shadows on Phong and PBR surfaces (bool, default True).",
    )

    background = Setting(
        _validate.color,
        scene=True,
        default="white",
        doc="Background color. A view inherits presets.default (#e3e9ee).",
    )
    ambient_color = Setting(
        _validate.color,
        scene=True,
        default="white",
        doc="Ambient light color (default: white).",
    )
    ambient_intensity = Setting(
        _validate.at_least("ambient_intensity"),
        scene=True,
        default=1.4,
        doc="Nonnegative ambient strength (default: 1.4). Zero disables it.",
    )
    sun_color = Setting(
        _validate.color,
        scene=True,
        default="white",
        doc="Directional light color (default: white).",
    )
    sun_intensity = Setting(
        _validate.at_least("sun_intensity"),
        scene=True,
        default=2,
        doc="Nonnegative sun strength (default: 2). Zero disables it.",
    )
    sun_direction = Setting(
        _direction,
        scene=True,
        default=_direction((3, -4, 8)),
        doc="Nonzero world vector toward the sun, normalized on assignment. "
        "Default: normalized (3, -4, 8).",
    )

    shadows = Setting(
        bool,
        scene=True,
        default=False,
        doc="Enable sun shadows (bool, default False).",
    )
    shadow_bias = Setting(
        _validate.at_least("shadow_bias"),
        scene=True,
        default=0.0001,
        doc="Nonnegative depth offset in shadow space (default 0.0001).",
    )

    def __init__(
        self,
        *styles,
        name=None,
        description=None,
        opacity=None,
        color=None,
        model=None,
        shading=None,
        blend=None,
        side=None,
        roughness=None,
        metallic=None,
        shininess=None,
        specular=None,
        emissive=None,
        emissive_intensity=None,
        wireframe=None,
        wireframe_thickness=None,
        visible=None,
        selectable=None,
        highlightable=None,
        cast_shadow=None,
        receive_shadow=None,
        background=None,
        ambient_color=None,
        ambient_intensity=None,
        sun_color=None,
        sun_intensity=None,
        sun_direction=None,
        shadows=None,
        shadow_bias=None,
        **extra,
    ):
        if "style" in extra:
            raise TypeError("Pass base styles positionally: Style(*styles).")
        if "camera" in extra:
            raise TypeError(
                "Assign the camera to view.camera instead of Style."
            )
        super().__init__(
            styles,
            name,
            description,
            opacity=opacity,
            color=color,
            model=model,
            shading=shading,
            blend=blend,
            side=side,
            roughness=roughness,
            metallic=metallic,
            shininess=shininess,
            specular=specular,
            emissive=emissive,
            emissive_intensity=emissive_intensity,
            wireframe=wireframe,
            wireframe_thickness=wireframe_thickness,
            visible=visible,
            selectable=selectable,
            highlightable=highlightable,
            cast_shadow=cast_shadow,
            receive_shadow=receive_shadow,
            background=background,
            ambient_color=ambient_color,
            ambient_intensity=ambient_intensity,
            sun_color=sun_color,
            sun_intensity=sun_intensity,
            sun_direction=sun_direction,
            shadows=shadows,
            shadow_bias=shadow_bias,
            **extra,
        )

    @property
    def pygfx(self):
        """An independent native snapshot on an opaque white base.

        Picking defaults to off outside a view. A view uses visibility
        to decide which occurrences to draw.
        """
        from ._material import _make, appearance

        effective = appearance(
            self.resolve() | {"selectable": False}, ("white", 1)
        )
        return _make(effective)
