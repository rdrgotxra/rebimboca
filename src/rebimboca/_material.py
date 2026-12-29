"""Declare content presentation and build shared pygfx materials."""

from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import pygfx as gfx

    from ._geometry import Occurrence

from . import _ifc, _validate
from ._definition import Composition, Setting, _Definition

DEFAULT_VISIBLE = True
DEFAULT_SELECTABLE = True
DEFAULT_SHADING = "smooth"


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


class Material(_Definition):
    """Define content appearance, visibility and picking.

    Specialize unrestricted materials with local overrides. Apply the
    result to a target with @ or distribute it in a Style.
    """

    __slots__ = ()
    _domain = "content"
    composition = Composition()

    visible = Setting(
        bool,
        default=DEFAULT_VISIBLE,
        doc="Whether the targeted content is drawn.",
    )
    selectable = Setting(
        bool,
        default=DEFAULT_SELECTABLE,
        doc="Whether the pointer may select the element.",
    )
    opacity = Setting(
        _validate.opacity,
        doc="Opacity of the targeted content.",
    )
    color = Setting(
        _validate.color,
        doc="Uniform color replacing the IFC appearance.",
    )
    shading = Setting(_shading)
    blend = Setting(_blend)
    side = Setting(_side)

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        visible=None,
        selectable=None,
        color=None,
        opacity=None,
        shading=None,
        blend=None,
        side=None,
        **extra,
    ):
        super().__init__(
            sources,
            name,
            description,
            visible=visible,
            selectable=selectable,
            color=color,
            opacity=opacity,
            shading=shading,
            blend=blend,
            side=side,
            **extra,
        )

    @property
    def pygfx(self):
        """An independent native snapshot on an opaque white base.

        Picking defaults to off outside a view. A view uses visibility
        to decide which occurrences to draw.
        """
        effective = appearance(
            {"selectable": False} | self.resolve(), ("white", 1)
        )
        return _make(*effective)


class _Appearance(NamedTuple):
    color: str | tuple
    opacity: float
    selectable: bool
    shading: str
    blend: str
    side: str


def appearance(props, original):
    """Fill undeclared properties from IFC and renderer defaults."""
    color, opacity = original
    color = props.get("color", color)
    if not isinstance(color, (str, tuple)):
        color = tuple(color)
    opacity = props.get("opacity", opacity)
    blend = "weighted_blend" if opacity < 1 else "auto"
    masked = props.get("screen_mask", False)
    return _Appearance(
        color,
        opacity,
        props.get("selectable", DEFAULT_SELECTABLE),
        "unlit" if masked else props.get("shading", DEFAULT_SHADING),
        "screen_bayer" if masked else props.get("blend", blend),
        props.get("side", "both"),
    )


class Part(NamedTuple):
    """One visible occurrence with its resolved graphical material."""

    occurrence: Occurrence
    material: gfx.MeshAbstractMaterial


_CACHE_LIMIT = 1024


class Palette:
    """Cache material variants for one presentation."""

    def __init__(self):
        self._materials = {}

    def resolve(self, visible, shapes):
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
                    self._materials[key] = _make(*key)
                    if len(self._materials) > _CACHE_LIMIT:
                        self._materials.pop(next(iter(self._materials)))
                parts[element, surface] = Part(
                    occurrence, self._materials[key]
                )
        return parts


def _make(color, opacity, selectable, shading, blend, side):
    import pygfx as gfx

    if blend == "screen_bayer":
        # Shared screen samples keep overlapping context layers light.
        return gfx.MeshBasicMaterial(
            color=color,
            opacity=opacity,
            side=side,
            alpha_config={
                "method": "stochastic",
                "pattern": "bayer",
                "seed": "screen",
            },
            render_queue=2700,
            depth_write=False,
            pick_write=selectable,
        )
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        alpha_mode=blend,
        flat_shading=shading == "flat",
        side=side,
        pick_write=selectable,
    )
