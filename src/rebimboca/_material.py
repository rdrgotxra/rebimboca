"""Declare surface finishes independently of their realization."""

from . import _validate
from ._definition import Restriction, Setting, _Context, _Definition

DEFAULT_SHADING = "smooth"
BLEND_MODES = (
    "auto",
    "solid",
    "blend",
    "weighted_blend",
    "dither",
    "bayer",
)
SIDES = ("front", "back", "both")


def _shading(value):
    """Validate the normal interpolation mode."""
    if value not in ("smooth", "flat"):
        raise ValueError("Expected 'smooth' or 'flat' shading")
    return value


def _blend(value):
    """Validate the pygfx alpha mode used for the material."""
    if value not in BLEND_MODES:
        raise ValueError(f"Unsupported blend mode: {value!r}")
    return value


def _side(value):
    """Validate the rendered face set."""
    if value not in SIDES:
        raise ValueError("Expected 'front', 'back' or 'both'")
    return value


def _is_surface_target(target):
    """Recognize an IFC surface style without importing IfcOpenShell."""
    is_a = getattr(target, "is_a", None)
    if not callable(is_a):
        return False
    try:
        return bool(is_a("IfcSurfaceStyle"))
    except Exception:  # noqa: BLE001
        return False


class _ShadingSetting(Setting):
    """Expose the default shading when an entire Material is empty."""

    def __get__(self, instance, owner=None):
        value = super().__get__(instance, owner)
        if instance is None or value is not None:
            return value
        if (
            not instance._sources
            and not instance._element
            and not instance._view
        ):
            return self.default
        return None


class Material(_Definition):
    """Compose partial surface properties in application order."""

    __slots__ = ("_contextual",)

    _layer_name = "material"

    color = Setting(
        _validate.color,
        "element",
        doc="Intrinsic surface color.",
    )
    opacity = Setting(
        _validate.opacity,
        "element",
        doc="Intrinsic surface opacity.",
    )
    shading = _ShadingSetting(
        _shading,
        "element",
        default=DEFAULT_SHADING,
        doc="Normal interpolation mode.",
    )
    blend = Setting(
        _blend,
        "element",
        doc="Alpha composition strategy.",
    )
    side = Setting(
        _side,
        "element",
        default="both",
        doc="Rendered faces of the surface.",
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
        super().__init__(
            *sources,
            name=name,
            description=description,
            color=color,
            opacity=opacity,
            shading=shading,
            blend=blend,
            side=side,
            **extra,
        )
        self._contextual = any(
            isinstance(source, Restriction)
            or getattr(source, "_contextual", False)
            for source in self._sources
        )

    def __repr__(self):
        if (
            not self._sources
            and not self._element
            and not self._view
            and self._name is None
            and self._description is None
        ):
            return f"Material(shading={DEFAULT_SHADING!r})"
        return super().__repr__()

    def _declarations(self, context):
        return self._element

    def _context_for(self, element=None, surface=None):
        if isinstance(element, _Context):
            return element
        if surface is not None:
            return _Context(element, surface)
        if element is None:
            return _Context()
        if _is_surface_target(element):
            return _Context(None, element)
        return _Context(element)

    def _matches_constraint(self, selection, element, surface):
        """Material scopes may refer to an element or a surface."""
        return (element is not None and element in selection) or (
            surface is not None and surface in selection
        )

    @property
    def pygfx(self):
        """Return a pygfx material for a non-contextual definition.

        A definition with restrictions or contextual sources can only be
        realized for a concrete element and surface through a view.
        """
        if self._contextual:
            raise ValueError("Cannot access pygfx for a contextual Material")
        import pygfx as gfx

        properties = self.resolve()
        color = properties.get("color", "white")
        opacity = properties.get("opacity", 1)
        shading = properties.get("shading", DEFAULT_SHADING)
        blend = properties.get("blend")
        if blend is None:
            blend = "weighted_blend" if opacity < 1 else "auto"
        return gfx.MeshPhongMaterial(
            color=tuple(gfx.Color(color)),
            opacity=opacity,
            alpha_mode=blend,
            flat_shading=shading == "flat",
            side=properties.get("side", "both"),
        )


Material._source_type = Material
