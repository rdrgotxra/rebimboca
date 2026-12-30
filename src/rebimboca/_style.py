"""Group reusable content and scene conditions."""

from ._behavior import Behavior
from ._camera import Camera
from ._definition import Composition, _Content, _Node, channels
from ._environment import Environment
from ._material import Material


class Style(_Content, _Node):
    """Inherit styles in order, then apply the local channels."""

    __slots__ = (
        "_camera_sources",
        "_channels",
        "_content_sources",
        "_scene_sources",
    )
    composition = Composition(restrictions=True)
    material = Composition(Material, restrictions=True)
    behavior = Composition(Behavior, restrictions=True)
    environment = Composition(Environment)
    camera = Composition(Camera)

    def __init__(
        self,
        *styles,
        material=None,
        behavior=None,
        environment=None,
        camera=None,
        name=None,
        description=None,
        **extra,
    ):
        super().__init__(styles, name, description)
        if "style" in extra:
            raise TypeError("Pass base styles positionally: Style(*styles).")
        if extra:
            self._unknown(next(iter(extra)))
        self._channels = channels(
            type(self),
            material=material,
            behavior=behavior,
            environment=environment,
            camera=camera,
        )
        self._content_sources = styles + self.material + self.behavior
        self._scene_sources = (
            tuple(
                item
                for item in styles
                if isinstance(item, Style) and item._scene_sources
            )
            + self.environment
        )

        self._camera_sources = (
            tuple(
                item
                for item in styles
                if isinstance(item, Style) and item._camera_sources
            )
            + self.camera
        )

    def _is_empty(self):
        return (
            not self._content_sources
            and not self.environment
            and not self.camera
        )

    def __matmul__(self, target):
        if self._scene_sources or self._camera_sources:
            raise TypeError(
                "Cannot restrict a Style containing Environment or Camera. "
                "Apply @ to its content instead."
            )
        return super().__matmul__(target)
