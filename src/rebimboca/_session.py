"""Coordinate the interactive workspace of one Python interpreter."""

from collections.abc import MutableMapping
from weakref import WeakSet

from . import styles as presets
from ._ifc import is_model
from ._selection import (
    Selection,
    _ActiveSelection,
    element_set,
    inputs,
    renew_models,
    renew_selection,
)
from ._store import invalidate
from ._style import _MISSING, Restriction, Style, contributions
from ._view import View


class _Registry(MutableMapping):
    """Keep objects alive until their names are removed."""

    def __init__(self, kind, accepts):
        self._kind = kind
        self._accepts = accepts
        self._items = {}

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __getitem__(self, key):
        return self._items[key]

    def __setitem__(self, key, obj):
        if not isinstance(key, str):
            raise TypeError("Expected a string name")
        if not key.strip():
            raise ValueError("Expected a nonblank name")
        if key in self._items:
            raise ValueError(
                f"{self._kind}[{key!r}] already exists. "
                "Delete the entry before reusing its name."
            )
        if not self._accepts(obj):
            raise TypeError(
                f"Cannot register {type(obj).__name__} in {self._kind}"
            )
        previous = self._name(obj)
        if previous is not None:
            raise ValueError(
                f"Already registered as {self._kind}[{previous!r}]"
            )
        if isinstance(obj, View):
            obj._set_title(key)
        self._items[key] = obj

    def __delitem__(self, key):
        obj = self._items[key]
        if isinstance(obj, View):
            obj._set_title(None)
        del self._items[key]

    def _name(self, obj):
        return next((k for k, v in self._items.items() if v is obj), None)

    def __repr__(self):
        return f"{self._kind}: " + (", ".join(map(repr, self)) or "—")


class _Styles(_Registry):
    """Keep legacy console presets separate from user keys."""

    def __getattr__(self, key):
        if key in presets.__all__:
            return getattr(presets, key)
        raise AttributeError(key)


class _Session:
    """Keep named work alive and coordinate all live views."""

    def __init__(self):
        self._models = _Registry("models", is_model)
        self._views = _Registry("views", lambda v: isinstance(v, View))
        self._styles = _Styles("styles", lambda s: isinstance(s, Style))
        self._selections = _Registry(
            "selections", lambda s: isinstance(s, Selection)
        )
        self._selection = _ActiveSelection()
        self._live = WeakSet()
        self._updating = False

    @property
    def models(self):
        return self._models

    @property
    def views(self):
        return self._views

    @property
    def anonymous(self):
        """Return a snapshot of live views without registered names."""
        registered = set(self.views.values())
        return tuple(v for v in self._live if v not in registered)

    @property
    def styles(self):
        return self._styles

    @property
    def selections(self):
        return self._selections

    @property
    def selection(self):
        return self._selection

    def __repr__(self):
        from ._inspect import summary

        return summary(self)

    def users(self, obj):
        """Find views using this object or exact restriction."""
        if isinstance(obj, Restriction):
            return {v for v in self._live if obj in contributions(v._layers())}
        if isinstance(obj, Style):
            return {v for v in self._live if obj in v._dependencies().styles}
        if isinstance(obj, Selection):
            return {
                v
                for v in self._live
                if obj is self.selection
                or obj
                in inputs(v._source, v._exclude, *v._dependencies().selections)
            }
        if is_model(obj):
            return {
                v
                for v in self._live
                if obj in v._geometry.files
                or any(obj in group._files for group in inputs(v._source))
            }
        raise TypeError("Expected a Style, restriction, Selection or IFC file")

    def select(self, *elements):
        """Replace or clear the active selection."""
        if self._updating:
            raise RuntimeError("Cannot call select() during an update")
        current = element_set(elements)
        delta = self.selection() ^ current
        if delta:
            changed = renew_selection(self.selection, current)
            _refresh_affected(tuple(self._live), frozenset(), changed, delta)

    def update(self, model=_MISSING, *others):
        """Refresh queries and invalidate all or selected IFC files."""
        if self._updating:
            raise RuntimeError("Cannot call update() during an update")
        models = None
        if model is not _MISSING:
            files = (model, *others)
            if not all(is_model(file) for file in files):
                raise TypeError("Expected open IFC files")
            models = set(files)
        self._updating = True
        try:
            current = tuple(self._live)
            changed = renew_models()
            invalidate(models)
            _refresh_affected(current, models, changed)
        finally:
            self._updating = False

    def _style_changed(self, style, *, view_only):
        affected = (v for v in self._live if style in v._observed.styles)
        _refresh_views(affected, view_only=view_only)


def _refresh_affected(current, models, changed, delta=frozenset()):
    """Rebind all sources before the first viewport redraws."""
    affected = [v for v in current if v._apply_update(models, changed, delta)]
    _refresh_views(affected)


def _refresh_views(observers, *, view_only=False):
    """Try every view before reporting presentation errors."""
    errors = []
    for view in tuple(observers):
        try:
            view._refresh(view_only=view_only)
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise ExceptionGroup("View updates failed", errors)


session = _Session()
