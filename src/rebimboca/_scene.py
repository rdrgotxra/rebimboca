from inspect import getattr_static
from weakref import WeakSet

from ._descriptors import DependencyLink, DirectSetting, IndexedSetting


def _validate_models(models):
    """Storage contract for models: a tuple of IFC files.

    The import stays inside the function so that importing rebimboca
    does not load ifcopenshell.
    """
    import ifcopenshell

    if not isinstance(models, tuple):
        raise TypeError(
            "models expects a tuple of ifcopenshell.file, "
            f"got {type(models).__name__}"
        )

    for model in models:
        if not isinstance(model, ifcopenshell.file):
            raise TypeError(
                f"models expects ifcopenshell.file, got {type(model).__name__}"
            )


class _SettingSource:
    background = DirectSetting("white")
    edge = DirectSetting(True)
    opacity = DirectSetting(1.0)
    color = IndexedSetting({})
    visible = IndexedSetting({})

    def __init__(self, **settings):
        self._declared = {}
        self._dependents = WeakSet()
        self._apply_settings(**settings)

    def _apply_settings(self, **settings):
        for name, value in settings.items():
            spec = getattr(type(self), name, None)
            if not isinstance(spec, (DirectSetting, IndexedSetting)):
                raise TypeError(f"Unknown spec: {name!r}")
            spec.__set__(self, value)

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
    models = DirectSetting((), validate=_validate_models)
    style = DependencyLink(Style)
    _parent = DependencyLink()

    def __init__(self, *models, style=None, _parent=None, **settings):
        if "models" in settings:
            raise TypeError("Pass models as positional arguments")

        super().__init__()
        self._gfx_scene = None
        self._parent = _parent
        self.style = style

        self._apply_settings(**settings)
        if models:
            self.models = models

    def derive(self, *models, **settings):
        return Scene(*models, _parent=self, **settings)

    def _sources(self):
        scene = self
        while scene is not None:
            yield scene

            style = scene.style
            if style is not None:
                yield style

            scene = scene._parent
