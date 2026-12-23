"""Own the models, views, styles and cursor of one investigation."""

from . import _ifc, _runtime, _validate
from ._inventory import _Inventory, users
from ._selection import Selection, _ElementSet
from ._style import Style
from ._view import View

_INHERIT = object()


def _models(value):
    """Normalize and validate the project's open IFC files."""
    if value is None:
        return ()
    if _ifc.is_model(value):
        items = (value,)
    else:
        try:
            items = tuple(value)
        except TypeError as error:
            raise TypeError("Expected open IFC files") from error
    result = []
    seen = set()
    for item in items:
        if not _ifc.is_model(item):
            raise TypeError("Expected open IFC files")
        key = id(item)
        if key not in seen:
            seen.add(key)
            result.append(item)
    return tuple(result)


class Project:
    """Register the live definitions of one investigation.

    Models and the default selection are owned strongly. Views and
    styles are exposed through weak inventories so a local variable or
    an open presentation keeps a definition alive.
    """

    def __init__(self, models=(), *, name=None, description=None):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._models = _models(models)
        self._source = None
        self._selection = Selection()
        self._views = _Inventory()
        self._styles = _Inventory()

    @property
    def name(self):
        """The optional project label."""
        return self._name

    @property
    def description(self):
        """The optional free-form project description."""
        return self._description

    @description.setter
    def description(self, value):
        self._description = _validate.description(value)

    @property
    def models(self):
        """The registered IFC files in opening order."""
        return self._models

    def add_model(self, model):
        """Register an IFC file and refresh inherited sources."""
        if not _ifc.is_model(model):
            raise TypeError("Expected an open IFC file")
        if any(item is model for item in self._models):
            return model
        previous_source = self._source
        self._models = (*self._models, model)
        if previous_source is None:
            return model
        self._source = _ElementSet._bind(self._models)
        inherited = []
        for view in tuple(self._views):
            if view._source is previous_source:
                inherited.append(view)
                view._source = self._source
                view._source_seen = self._source()
                view._rebind()
        if inherited:
            _runtime.update(*inherited)
        return model

    def _default_source(self):
        if self._source is None:
            self._source = _ElementSet._bind(self._models)
        return self._source

    def _validate_files(self, view):
        registered = set(self._models)
        if not view._files() <= registered:
            raise ValueError("View source uses models outside the Project")

    def _validate_views(self):
        for view in tuple(self._views):
            self._validate_files(view)

    @property
    def selection(self):
        """The cursor shared by views created in this project."""
        return self._selection

    @property
    def views(self):
        """Weak inventory of views registered in this project."""
        return self._views

    @property
    def styles(self):
        """Weak inventory of styles registered in this project."""
        return self._styles

    def register(self, obj):
        """Register an existing View or Style in this project."""
        if isinstance(obj, View):
            self._validate_files(obj)
            self._views._add(obj)
        elif isinstance(obj, Style):
            self._styles._add(obj)
        else:
            raise TypeError("Expected a View or Style")
        return obj

    def view(
        self,
        *,
        name=None,
        description=None,
        source=_INHERIT,
        style=None,
        overlay=None,
        selection=None,
    ):
        """Create and register a view, inheriting models by default."""
        if source is _INHERIT:
            source = self._default_source()
        view = View(
            name=name,
            description=description,
            selection=self._selection if selection is None else selection,
            source=source,
            style=style,
            overlay=overlay,
        )
        self._validate_files(view)
        self._views._add(view)
        return view

    def style(self, *sources, **settings):
        """Create and register a Style in this project."""
        style = Style(*sources, **settings)
        self._styles._add(style)
        return style

    def users(self, obj):
        """Find views in this project using an input without queries."""
        return users(self._views, obj)

    def update(self, *targets):
        """Refresh explicit targets or all registered project items."""
        explicit = False
        for target in targets:
            if _ifc.is_model(target):
                if not any(target is model for model in self._models):
                    raise ValueError("Model is not registered in this Project")
            else:
                explicit = True
                if isinstance(target, View) and not any(
                    target is view for view in self._views
                ):
                    raise ValueError("View is not registered in this Project")
        if explicit:
            _runtime.update_scoped(targets, validate=self._validate_views)
        else:
            _runtime.update_scoped(
                targets,
                views=tuple(self._views),
                styles=tuple(self._styles),
                validate=self._validate_views,
            )

    def __repr__(self):
        name = f"name={self.name!r}, " if self.name is not None else ""
        return (
            f"Project({name}models={len(self._models)}, "
            f"views={len(self._views)}, styles={len(self._styles)})"
        )
