"""Declare surface finishes independently of their realization."""

from . import _validate
from ._definition import (
    Restriction,
    Setting,
    _Definition,
    as_tuple,
    resolve,
    source_of,
)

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
        for item in sources:
            if not isinstance(source_of(item), Material):
                raise TypeError("Expected a Material or material restriction")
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

    def resolve(self, element=None, *, surface=None):
        """Resolve a single target or an element and surface pair."""
        return resolve((self,), element, surface=surface)

    def _narrow(self, rule, target):
        # A window and its glass finish can satisfy different scopes.
        return Restriction(self, rule.selection, (*rule.additional, target))

    @property
    def pygfx(self):
        """A native snapshot for an unconditionally defined material."""
        if self._contextual:
            raise ValueError("A contextual material needs a surface")
        from ._materials import native

        return native(self.resolve())


def split(value):
    """Separate an optional native fallback from declarative rules."""
    items = as_tuple(value)
    if items and not isinstance(items[0], (Material, Restriction)):
        return items[0], items[1:]
    return None, items
