"""Declare surface finishes and build shared pygfx materials."""

from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import pygfx as gfx

    from ._geometry import Occurrence

from . import _ifc, _validate
from ._definition import (
    Restriction,
    Setting,
    _Definition,
    as_tuple,
    dependencies,
    resolve,
    validate_sources,
)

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
    """Compose partial surface properties in application order."""

    _surface_scope = True

    __slots__ = ("_contextual",)

    color = Setting(
        _validate.color,
        "element",
    )
    opacity = Setting(
        _validate.opacity,
        "element",
    )
    shading = Setting(
        _shading,
        "element",
    )
    blend = Setting(
        _blend,
        "element",
    )
    side = Setting(
        _side,
        "element",
    )

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        color=None,
        opacity=None,
        shading=None,
        blend=None,
        side=None,
        **extra,
    ):
        if len(sources) == 1 and isinstance(sources[0], str):
            if shading is not None:
                raise TypeError("Duplicate shading")
            shading, sources = sources[0], ()
        validate_sources(sources, Material)
        self._contextual = any(
            isinstance(s, Restriction) or s._contextual for s in sources
        )
        super().__init__(
            sources,
            name,
            description,
            color=color,
            opacity=opacity,
            shading=shading,
            blend=blend,
            side=side,
            **extra,
        )

    def _targets(self, element, surface):
        name = _ifc.surface_name(element if surface is None else surface)
        return element, surface, name

    def resolve(self, element=None, *, surface=None):
        """Resolve a single target or an element and surface pair."""
        return resolve((self,), element, surface=surface, material_scope=True)

    @property
    def pygfx(self):
        """A native snapshot for an unconditionally defined material."""
        if self._contextual:
            raise ValueError("A contextual material needs a surface")
        effective = appearance(
            self.resolve(), {"selectable": False}, ("white", 1)
        )
        return _make(*effective)


class _Appearance(NamedTuple):
    color: str | tuple
    opacity: float
    selectable: bool
    shading: str
    blend: str
    side: str


def appearance(finish, props, original):
    """Apply material properties over IFC, then style overrides."""
    color, opacity = original
    color = props.get("color", finish.get("color", color))
    if not isinstance(color, (str, tuple)):
        color = tuple(color)
    opacity = props.get("opacity", finish.get("opacity", opacity))
    blend = "weighted_blend" if opacity < 1 else "auto"
    masked = finish.get("screen_mask", False)
    return _Appearance(
        color,
        opacity,
        props.get("selectable", DEFAULT_SELECTABLE),
        "unlit" if masked else finish.get("shading", DEFAULT_SHADING),
        "screen_bayer" if masked else finish.get("blend", blend),
        finish.get("side", "both"),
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
        finishes = _finishes(shapes.keys())
        for element, shape in shapes.items():
            if shape is None:
                continue
            props = visible[element]
            rules = as_tuple(props.get("material"))
            for surface, occurrence in shape.items():
                if surface not in originals:
                    originals[surface] = _ifc.surface_appearance(surface)
                finish = finishes(rules, element, surface)
                key = appearance(finish, props, originals[surface])
                if key not in self._materials:
                    self._materials[key] = _make(*key)
                    if len(self._materials) > _CACHE_LIMIT:
                        self._materials.pop(next(iter(self._materials)))
                parts[element, surface] = Part(
                    occurrence, self._materials[key]
                )
        return parts


def _finishes(elements):
    """Reuse answers within one draw when only the surface matters."""
    tables = {}
    snapshots = {}

    def lookup(rules, element, surface):
        if not rules:
            return {}
        if rules not in tables:
            scopes = dependencies(rules).scopes
            by_element = any(
                not elements.isdisjoint(scope._snapshot(snapshots))
                for scope in scopes
            )
            tables[rules] = None if by_element else {}
        table = tables[rules]
        if table is None:
            return resolve(
                rules,
                element,
                surface=surface,
                snapshots=snapshots,
                material_scope=True,
            )
        if surface not in table:
            table[surface] = resolve(
                rules,
                surface=surface,
                snapshots=snapshots,
                material_scope=True,
            )
        return table[surface]

    return lookup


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
