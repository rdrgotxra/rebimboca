"""Group reusable content and scene conditions."""

from ._behavior import Behavior
from ._definition import Composition, _Content, _Node, channels, source_of
from ._environment import Environment
from ._material import Material


class Style(_Content, _Node):
    """Compose styles in order, then apply the local channels.

    A restriction filters material and behavior. Environments always
    contribute to the entire view, even through restricted bases.
    """

    __slots__ = (
        "_channels",
        "_content_sources",
        "_scene_sources",
    )
    composition = Composition(restrictions=True)
    material = Composition(Material, restrictions=True)
    behavior = Composition(Behavior, restrictions=True)
    environment = Composition(Environment)

    def __init__(
        self,
        *styles,
        material=None,
        behavior=None,
        environment=None,
        name=None,
        description=None,
        **extra,
    ):
        super().__init__(styles, name, description)
        if "style" in extra:
            raise TypeError("Pass base styles positionally: Style(*styles).")
        if "camera" in extra:
            raise TypeError(
                "Assign the camera to view.camera instead of Style."
            )
        if extra:
            self._unknown(next(iter(extra)))
        self._channels = channels(
            type(self),
            material=material,
            behavior=behavior,
            environment=environment,
        )
        self._content_sources = (
            tuple(item for item in styles if source_of(item)._content_sources)
            + self.material
            + self.behavior
        )
        self._scene_sources = (
            tuple(item for item in styles if source_of(item)._scene_sources)
            + self.environment
        )

    def _is_empty(self):
        return not self._content_sources and not self.environment
