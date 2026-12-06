from ._specs import DirectSpec, IndexedSpec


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


class _Specs:
    background = DirectSpec("white")
    edge = DirectSpec(True)
    opacity = DirectSpec(1.0)
    color = IndexedSpec({})
    visible = IndexedSpec({})

    def __init__(self, **specs):
        self._declared = {}

        for name in specs:
            if not isinstance(
                getattr(type(self), name, None), (DirectSpec, IndexedSpec)
            ):
                raise TypeError(f"Unknown spec: {name!r}")

        for name, value in specs.items():
            setattr(self, name, value)

    def __setattr__(self, name, value):
        # Private attributes are free; public ones may only be specs or
        # properties. This turns typos into AttributeError and prevents
        # accidental method overwriting.
        if name.startswith("_"):
            return object.__setattr__(self, name, value)

        attr = getattr(type(self), name, None)

        if isinstance(attr, (DirectSpec, IndexedSpec, property)):
            return object.__setattr__(self, name, value)

        raise AttributeError(
            f"{type(self).__name__} has no writable attribute {name!r}"
        )

    def _sources(self):
        yield self


class Style(_Specs):
    pass


class Scene(_Specs):
    models = DirectSpec((), validate=_validate_models)

    def __init__(self, *models, style=None, _parent=None, **specs):
        if _parent is not None and not isinstance(_parent, Scene):
            raise TypeError("Expected a Scene or None as parent")

        if "models" in specs:
            raise TypeError("Pass models as positional arguments")

        self._parent = _parent
        self.style = style

        super().__init__(**specs)

        if models:
            self.models = models

    @property
    def style(self):
        return self._style

    @style.setter
    def style(self, value):
        if value is not None and not isinstance(value, Style):
            raise TypeError("Expected a Style or None")

        self._style = value

    def derive(self, *models, **specs):
        return Scene(*models, _parent=self, **specs)

    def _sources(self):
        scene = self

        while scene is not None:
            yield scene

            if scene._style is not None:
                yield scene._style

            scene = scene._parent
