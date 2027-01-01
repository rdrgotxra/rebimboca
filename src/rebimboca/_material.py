"""Build shared pygfx materials."""

from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import pygfx as gfx

    from ._geometry import Occurrence

from . import _ifc
from ._style import Style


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
    roughness: float | None
    metallic: float | None
    shininess: float | None
    specular: str | tuple | None
    emissive: str | tuple | None
    emissive_intensity: float | None


def _color_key(color):
    return color if isinstance(color, (str, tuple)) else tuple(color)


def _emission(props):
    """Share one variant for black emission and zero strength."""
    color = props.get("emissive", Style.emissive.default)
    strength = props.get(
        "emissive_intensity", Style.emissive_intensity.default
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
    model = props.get("model", Style.model.default)
    lit = model != "unlit"
    wire = props.get("wireframe", Style.wireframe.default)
    emissive, emission = _emission(props) if lit else (None, None)
    return _Appearance(
        color,
        opacity,
        props.get("selectable", Style.selectable.default),
        model,
        "screen_bayer" if masked else props.get("blend", blend),
        props.get("side", Style.side.default),
        wire,
        props.get("wireframe_thickness", Style.wireframe_thickness.default)
        if wire
        else None,
        props.get("shading", Style.shading.default) if lit else None,
        props.get("roughness", Style.roughness.default)
        if model == "pbr"
        else None,
        props.get("metallic", Style.metallic.default)
        if model == "pbr"
        else None,
        props.get("shininess", Style.shininess.default)
        if model == "phong"
        else None,
        _color_key(props.get("specular", Style.specular.default))
        if model == "phong"
        else None,
        emissive,
        emission,
    )


def _casts(props, original):
    """Use IFC opacity unless overridden, before automatic feedback."""
    if "cast_shadow" in props:
        return props["cast_shadow"]
    if props.get("opacity", original[1]) < 1:
        return False
    if "color" not in props:
        return True
    from pygfx import Color

    return Color(props["color"]).a >= 1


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
        variants = {}
        active = set()
        parts = {}
        for element, shape in shapes.items():
            if shape is None:
                continue
            group = visible.get(element)
            if group is None:
                continue
            for surface, occurrence in shape.items():
                pair = group, surface
                if pair not in variants:
                    base, presented = group.for_surface(surface)
                    if presented is None:
                        variants[pair] = None
                    else:
                        if surface not in originals:
                            originals[surface] = _ifc.surface_appearance(
                                surface
                            )
                        variants[pair] = self._variant(
                            base,
                            presented,
                            originals[surface],
                            shadows,
                            active,
                        )
                variant = variants[pair]
                if variant is not None:
                    parts[element, surface] = Part(occurrence, *variant)
        excess = len(self._materials) - len(active) - _CACHE_LIMIT
        if excess > 0:
            # Keep active finishes even when a scale spans many colors.
            for key in tuple(self._materials):
                if key not in active:
                    del self._materials[key]
                    excess -= 1
                    if not excess:
                        break
        return parts

    def _variant(self, base, presented, original, shadows, active):
        key = appearance(presented, original)
        active.add(key)
        if key not in self._materials:
            self._materials[key] = _make(key)
        return (
            self._materials[key],
            shadows and _casts(base, original),
            shadows
            and key.model != "unlit"
            and base.get("receive_shadow", Style.receive_shadow.default),
        )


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
    options.update(
        flat_shading=key.shading == "flat",
        emissive=key.emissive
        if key.emissive is not None
        else Style.emissive.default,
    )
    if key.model == "pbr":
        return gfx.MeshStandardMaterial(
            **options,
            metalness=key.metallic,
            roughness=key.roughness,
            emissive_intensity=key.emissive_intensity,
        )
    material = gfx.MeshPhongMaterial(
        **options,
        shininess=key.shininess,
        specular=key.specular,
    )
    material.emissive_intensity = key.emissive_intensity
    return material
