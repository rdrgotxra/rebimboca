"""Declare content presentation and build shared pygfx materials."""

from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import pygfx as gfx

    from ._geometry import Occurrence

from . import _ifc, _validate
from ._behavior import Behavior
from ._definition import Composition, Setting, _Content, _Definition


def _model(value):
    if value not in ("phong", "unlit"):
        raise ValueError("Expected 'phong' or 'unlit' model")
    return value


def _shading(value):
    if value not in ("smooth", "flat"):
        raise ValueError("Expected 'smooth' or 'flat' shading")
    return value


def _blend(value):
    if value not in (
        "auto",
        "solid",
        "blend",
        "weighted_blend",
        "dither",
        "bayer",
    ):
        raise ValueError(f"Unsupported blend mode: {value!r}")
    return value


def _side(value):
    if value not in ("front", "back", "both"):
        raise ValueError("Expected 'front', 'back' or 'both'")
    return value


class Material(_Content, _Definition):
    """Define the appearance of graphical content.

    Specialize unrestricted materials with local overrides. Apply the
    result to a target with @ or distribute it in a Style.
    """

    __slots__ = ()
    composition = Composition()

    opacity = Setting(
        _validate.opacity,
        doc="Opacity from 0 to 1. Defaults to IFC opacity, otherwise 1.",
    )
    color = Setting(
        _validate.color,
        doc="Override the IFC color with a string, tuple or pygfx Color.",
    )
    model = Setting(
        _model,
        default="phong",
        doc="Lighting model: 'phong' (default) or 'unlit'.",
    )
    shading = Setting(
        _shading,
        default="smooth",
        doc="Phong normals: 'smooth' (default) or 'flat'.",
    )
    blend = Setting(
        _blend,
        doc="Blend mode: 'auto', 'solid', 'blend', 'weighted_blend', "
        "'dither' or 'bayer'. Defaults to 'weighted_blend' for translucent "
        "surfaces and 'auto' otherwise.",
    )
    side = Setting(
        _side,
        default="both",
        doc="Faces to draw: 'front', 'back' or 'both' (default).",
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
        doc="Phong emission color (default: black, no emission).",
    )
    emissive_intensity = Setting(
        _validate.at_least("emissive_intensity"),
        default=1,
        doc="Nonnegative Phong emission (default: 1). Zero disables it.",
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

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        color=None,
        opacity=None,
        model=None,
        shading=None,
        blend=None,
        side=None,
        shininess=None,
        specular=None,
        emissive=None,
        emissive_intensity=None,
        wireframe=None,
        wireframe_thickness=None,
        **extra,
    ):
        super().__init__(
            sources,
            name,
            description,
            color=color,
            opacity=opacity,
            model=model,
            shading=shading,
            blend=blend,
            side=side,
            shininess=shininess,
            specular=specular,
            emissive=emissive,
            emissive_intensity=emissive_intensity,
            wireframe=wireframe,
            wireframe_thickness=wireframe_thickness,
            **extra,
        )

    @property
    def pygfx(self):
        """An independent native snapshot on an opaque white base.

        Picking defaults to off outside a view. A view uses visibility
        to decide which occurrences to draw.
        """
        effective = appearance(
            self.resolve() | {"selectable": False}, ("white", 1)
        )
        return _make(effective)


class _Appearance(NamedTuple):
    color: str | tuple
    opacity: float
    selectable: bool
    model: str
    blend: str
    side: str
    wireframe: bool
    wireframe_thickness: float | None
    shading: str | None
    shininess: float | None
    specular: str | tuple | None
    emissive: str | tuple | None
    emissive_intensity: float | None


def _color_key(color):
    return color if isinstance(color, (str, tuple)) else tuple(color)


def _emission(props):
    """Share one inactive Phong variant for black and zero strength."""
    color = props.get("emissive", Material.emissive.default)
    strength = props.get(
        "emissive_intensity", Material.emissive_intensity.default
    )
    if not strength or color == "black":
        return None, 0
    from pygfx import Color

    if not any(Color(color).rgb):
        return None, 0
    return _color_key(color), strength


def appearance(props, original):
    """Fill undeclared properties from IFC and renderer defaults."""
    color, opacity = original
    color = _color_key(props.get("color", color))
    opacity = props.get("opacity", opacity)
    blend = "weighted_blend" if opacity < 1 else "auto"
    masked = props.get("screen_mask", False)
    model = props.get("model", Material.model.default)
    lit = model == "phong"
    wire = props.get("wireframe", Material.wireframe.default)
    emissive, emission = _emission(props) if lit else (None, None)
    return _Appearance(
        color,
        opacity,
        props.get("selectable", Behavior.selectable.default),
        model,
        "screen_bayer" if masked else props.get("blend", blend),
        props.get("side", Material.side.default),
        wire,
        props.get("wireframe_thickness", Material.wireframe_thickness.default)
        if wire
        else None,
        props.get("shading", Material.shading.default) if lit else None,
        props.get("shininess", Material.shininess.default) if lit else None,
        _color_key(props.get("specular", Material.specular.default))
        if lit
        else None,
        emissive,
        emission,
    )


class Part(NamedTuple):
    """One visible occurrence with its resolved graphical material."""

    occurrence: Occurrence
    material: gfx.MeshAbstractMaterial
    cast_shadow: bool = False
    receive_shadow: bool = False


_CACHE_LIMIT = 1024


class Palette:
    """Cache material variants for one presentation."""

    def __init__(self):
        self._materials = {}

    def resolve(self, visible, shapes, *, shadows=False):
        """Reuse matching appearances within a presentation."""
        originals = {}
        parts = {}
        for element, shape in shapes.items():
            if shape is None:
                continue
            group = visible.get(element)
            if group is None:
                continue
            for surface, occurrence in shape.items():
                props = group.for_surface(surface)
                if props is None:
                    continue
                if surface not in originals:
                    originals[surface] = _ifc.surface_appearance(surface)
                key = appearance(props, originals[surface])
                if key not in self._materials:
                    self._materials[key] = _make(key)
                    if len(self._materials) > _CACHE_LIMIT:
                        self._materials.pop(next(iter(self._materials)))
                parts[element, surface] = Part(
                    occurrence,
                    self._materials[key],
                    shadows
                    and props.get("cast_shadow", Behavior.cast_shadow.default),
                    shadows
                    and key.model == "phong"
                    and props.get(
                        "receive_shadow", Behavior.receive_shadow.default
                    ),
                )
        return parts


def _make(key):
    import pygfx as gfx

    options = {
        "color": key.color,
        "opacity": key.opacity,
        "side": key.side,
        "pick_write": key.selectable,
        "wireframe": key.wireframe,
    }
    if key.wireframe:
        options["wireframe_thickness"] = key.wireframe_thickness
    if key.blend == "screen_bayer":
        # Shared screen samples keep overlapping context layers light.
        options.update(
            alpha_config={
                "method": "stochastic",
                "pattern": "bayer",
                "seed": "screen",
            },
            render_queue=2700,
            depth_write=False,
        )
    else:
        options["alpha_mode"] = key.blend
    if key.model == "unlit":
        return gfx.MeshBasicMaterial(**options)
    material = gfx.MeshPhongMaterial(
        **options,
        flat_shading=key.shading == "flat",
        shininess=key.shininess,
        specular=key.specular,
        emissive=key.emissive
        if key.emissive is not None
        else Material.emissive.default,
    )
    material.emissive_intensity = key.emissive_intensity
    return material
