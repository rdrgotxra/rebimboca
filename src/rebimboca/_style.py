"""Group reusable content and scene conditions."""

from ._behavior import Behavior
from ._definition import Composition, _Content, _Node, as_tuple, source_of
from ._environment import Environment
from ._material import Material


def channel(name, value):
    """Validate a channel and preserve the supplied references."""
    items = as_tuple(value)
    family = families[name]
    for item in items:
        source = source_of(item)
        if not isinstance(source, family) or (
            family is Environment and source is not item
        ):
            hint = next(
                (
                    f" Use view.{key}."
                    for key, cls in families.items()
                    if isinstance(source, cls)
                ),
                "",
            )
            raise TypeError(
                f"Expected {family.__name__} or a flat tuple of "
                f"{family.__name__} in view.{name}.{hint}"
            )
    return items


class Style(_Content, _Node):
    """Apply named channels after positional sources."""

    __slots__ = ("_channels", "_content_sources", "_scene_sources")
    composition = Composition(
        Material, Behavior, Environment, restrictions=True
    )

    def __init__(
        self,
        *sources,
        style=None,
        material=None,
        behavior=None,
        environment=None,
        name=None,
        description=None,
        **extra,
    ):
        named = channels(style, material, behavior, environment)
        additions = tuple(item for items in named.values() for item in items)
        super().__init__(sources + additions, name, description)
        if extra:
            self._unknown(next(iter(extra)))
        self._channels = {
            key: tuple(
                item
                for item in self.composition
                if isinstance(source_of(item), family)
            )
            for key, family in families.items()
        }
        self._content_sources = tuple(
            item
            for item in self.composition
            if not isinstance(item, Environment)
        )
        self._scene_sources = tuple(
            item
            for item in self.composition
            if isinstance(item, Environment)
            or isinstance(item, Style)
            and item._scene_sources
        )

    @property
    def style(self):
        """Direct style contributions in source order."""
        return self._channels["style"]

    @property
    def material(self):
        """Direct material contributions in source order."""
        return self._channels["material"]

    @property
    def behavior(self):
        """Direct behavior contributions in source order."""
        return self._channels["behavior"]

    @property
    def environment(self):
        """Direct environment contributions in source order."""
        return self._channels["environment"]

    def __matmul__(self, target):
        if self._scene_sources:
            raise TypeError(
                "Cannot restrict a Style containing Environment. "
                "Apply @ to its content instead."
            )
        return super().__matmul__(target)


families = {
    "style": Style,
    "material": Material,
    "behavior": Behavior,
    "environment": Environment,
}


def channels(style, material, behavior, environment):
    """Normalize constructor arguments in precedence order."""
    return {
        "style": channel("style", style),
        "material": channel("material", material),
        "behavior": channel("behavior", behavior),
        "environment": channel("environment", environment),
    }
