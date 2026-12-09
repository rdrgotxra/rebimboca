from inspect import getattr_static
from weakref import WeakSet

from ._descriptors import (
    DependencyLink,
    DirectSetting,
    IndexedSetting,
    Setting,
)


def _validate_models(models):
    """Validate the IFC files in a nonempty models tuple."""
    if not models:
        return

    import ifcopenshell

    for model in models:
        if not isinstance(model, ifcopenshell.file):
            raise TypeError(
                f"models expects ifcopenshell.file, got {type(model).__name__}"
            )


class _SettingSource:
    background = DirectSetting(object, default="white")
    edge = DirectSetting(bool, default=True)
    opacity = DirectSetting((int, float), default=1.0)
    color = IndexedSetting(object)
    visible = IndexedSetting(object)

    def __init__(self, **settings):
        self._declared = {}
        self._dependencies = {}
        self._dependents = WeakSet()
        self._apply_settings(**settings)

    def _apply_settings(self, **settings):
        for name, value in settings.items():
            setting = getattr(type(self), name, None)
            if not isinstance(setting, Setting):
                raise TypeError(f"Unknown setting: {name!r}")
            setting.__set__(self, value)

    def _on_change(self, name):
        pending = [self]
        visited = set()

        while pending:
            source = pending.pop()
            if source in visited:
                continue

            visited.add(source)
            source._refresh(name)
            pending.extend(source._dependents)

    def _refresh(self, name):
        """React locally to a change without propagating it."""

    def __setattr__(self, name, value):
        if name.startswith("_"):
            return object.__setattr__(self, name, value)

        attr = getattr_static(type(self), name, None)
        if hasattr(type(attr), "__set__"):
            return object.__setattr__(self, name, value)

        raise AttributeError(
            f"{type(self).__name__} has no writable attribute {name!r}"
        )


class Style(_SettingSource):
    def _sources(self):
        yield self


class Scene(_SettingSource):
    """Models and settings for a visualization.

    Set `parent` to choose the scene to inherit from, or set it to
    `None` to remove the link. Local settings and style stay unchanged.
    """

    models = DirectSetting(tuple, default=(), validate=_validate_models)
    style = DependencyLink(Style)
    parent = DependencyLink()

    def __init__(self, *models, style=None, parent=None, **settings):
        if "models" in settings:
            raise TypeError("Pass models as positional arguments")

        super().__init__()
        self._viewport = None
        self._free_camera = None
        self.parent = parent
        self.style = style

        self._apply_settings(**settings)
        if models:
            self.models = models

    def derive(self, *models, **settings):
        return Scene(*models, parent=self, **settings)

    def show(self):
        """Show the scene using the host environment's event loop."""
        from ._viewport import Viewport

        viewport = self._viewport
        if viewport is not None and not viewport.closed:
            viewport.set_background(self.background)
            return viewport.output

        viewport = Viewport(self.background, camera=self._free_camera)
        self._viewport = viewport
        self._free_camera = viewport.camera
        return viewport.show()

    def _refresh(self, name):
        viewport = self._viewport
        if viewport is None or viewport.closed:
            return

        if name in ("background", "style", "parent"):
            viewport.set_background(self.background)

    def close(self):
        """Close the viewport and keep the scene and camera intact."""
        if self._viewport is not None:
            self._viewport.close()
            self._viewport = None

    def _sources(self):
        scene = self
        while scene is not None:
            yield scene

            style = scene.style
            if style is not None:
                yield style

            scene = scene.parent
