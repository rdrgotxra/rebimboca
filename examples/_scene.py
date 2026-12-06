from collections.abc import Mapping

from ifcopenshell import file as IfcFile

from ._style import Style


def scene():
    return Scene()

def _unique_by_identity(values):
    return tuple({id(value): value for value in values}.values())


class Scene(Style):
    def __init__(self, *models, style=None, _parent=None, **settings):
        if "models" in settings:
            raise TypeError("Pass models as positional arguments.")

        self._models = ()
        self._style = None
        self._parent = _parent
        self._viewport = None

        super().__init__(**settings)

        self.style = style
        self.add(*models)

        if self._parent is not None:
            self._parent._dependents.add(self)

    def scene(self, *models, **kwargs):
        return Scene(*models, _parent=self, **kwargs)

    @property
    def parent(self):
        return self._parent

    @property
    def models(self):
        inherited = (
            self._parent.models
            if self._parent is not None
            else ()
        )

        return _unique_by_identity((*inherited, *self._models))

    @models.setter
    def models(self, value):
        if not isinstance(value, (tuple, list)) or not all(
            isinstance(model, IfcFile) for model in value
        ):
            raise TypeError("Expected a tuple or list of IFC models.")

        self._models = _unique_by_identity(value)
        self._on_change()

    @models.deleter
    def models(self):
        if self._models:
            self.models = ()

    def add(self, *models):
        if any(
            not any(model is existing for existing in self._models)
            for model in models
        ):
            self.models = (*self._models, *models)

    @property
    def style(self):
        return self._style

    @style.setter
    def style(self, value):
        if isinstance(value, Mapping):
            self._validate_settings(value)
            value = Style(**value)

        if value is not None and (
            not isinstance(value, Style) or isinstance(value, Scene)
        ):
            raise TypeError("Expected a Style, mapping or None.")

        if value is self._style:
            return

        if self._style is not None:
            self._style._dependents.discard(self)

        self._style = value

        if self._style is not None:
            self._style._dependents.add(self)

        self._on_change()

    @style.deleter
    def style(self):
        self.style = None

    def _layers(self):
        yield from super()._layers()

        if self._style is not None:
            yield from self._style._layers()

        if self._parent is not None:
            yield from self._parent._layers()

    def _on_change(self, visited=None):
        if visited is not None and self in visited:
            return

        if self._viewport is not None:
            self._refresh()

        super()._on_change(visited)

    def show(self):
        if self._viewport is None:
            self._viewport = {}

        self._refresh()

    def _refresh(self):
        self._viewport.update(
            models=self.models,
            color=self.color,
            light=self.light,
            background=self.background,
            hidden=self.hidden,
            colors=self.colors,
        )
