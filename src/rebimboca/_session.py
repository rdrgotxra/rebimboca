"""Coordinate the interactive workspace of one Python interpreter."""

from collections.abc import MutableMapping
from weakref import WeakSet

from . import _runtime, presets
from ._ifc import is_model
from ._selection import ActiveSelection, Selection, inputs
from ._style import Restriction, Style, contributions
from ._view import View


def _title_changed(view, name):
    """Only the default host owns a window title."""
    for port in tuple(view._presentations):
        if hasattr(port, "set_title"):
            port.set_title(name)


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
            _title_changed(obj, key)
        self._items[key] = obj

    def __delitem__(self, key):
        obj = self._items[key]
        if isinstance(obj, View):
            _title_changed(obj, None)
        del self._items[key]

    def _name(self, obj):
        return next((k for k, v in self._items.items() if v is obj), None)

    def __repr__(self):
        return f"{self._kind}: " + (", ".join(map(repr, self)) or "—")


_MISSING = object()


class _Session:
    """Keep named work alive and coordinate all live views."""

    def __init__(self):
        self._live = WeakSet()
        self._selection = ActiveSelection()
        self._models = _Registry("models", is_model)
        self._views = _Registry("views", lambda v: isinstance(v, View))
        self._styles = _Registry("styles", lambda s: isinstance(s, Style))
        self._selections = _Registry(
            "selections", lambda s: isinstance(s, Selection)
        )

    @property
    def models(self):
        return self._models

    @property
    def views(self):
        return self._views

    def _members(self):
        return set(self._live).union(self.views.values())

    @property
    def anonymous(self):
        """Return a snapshot of live views without registered names."""
        registered = set(self.views.values())
        return tuple(v for v in self._members() if v not in registered)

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
        return _summary(self)

    def users(self, obj):
        """Find views using this object or exact restriction."""
        if isinstance(obj, Restriction):
            return {
                v for v in self._members() if obj in contributions(v._layers())
            }
        if isinstance(obj, Style):
            return {
                v for v in self._members() if obj in v._dependencies.styles
            }
        if isinstance(obj, Selection):
            return {
                v
                for v in self._members()
                if obj is v.selection
                or obj
                in inputs(v._source, v._exclude, *v._dependencies.selections)
            }
        if is_model(obj):
            return {
                v
                for v in self._members()
                if obj in v._geometry.files
                or any(obj in group._files for group in inputs(v._source))
            }
        raise TypeError("Expected a Style, restriction, Selection or IFC file")

    def select(self, *elements):
        """Replace or clear the default cursor selection."""
        self.selection.select(*elements)

    def update(self, model=_MISSING, *others):
        """Update console views and registered definitions together."""
        models = None if model is _MISSING else (model, *others)
        targets = (
            *self._members(),
            *self.styles.values(),
            *self.selections.values(),
        )
        _runtime._update(targets, models)


def _summary(session):
    """Show names, layers and counts without evaluating user queries."""
    names = {value: repr(key) for key, value in session.styles.items()}
    preset_names = {getattr(presets, k): k for k in presets.__all__}

    def label(item):
        if isinstance(item, Restriction):
            group = item.selection
            key = session.selections._name(group)
            target = repr(key) if key else f"{len(group._result)} elements"
            return f"{label(item.style)} @ {target}"
        if item in names:
            return names[item]
        if item in preset_names:
            return f"presets.{preset_names[item]}"
        if item._is_empty():
            return "-"
        return "anonymous"

    groups = ", ".join(
        f"{key!r} ({len(group._result)})"
        for key, group in session.selections.items()
    )
    lines = [
        "Rebimboca",
        str(session.models),
        str(session.styles),
        f"selections: {groups or '-'}",
        f"default cursor: {len(session.selection._result)} selected",
    ]
    views = list(session.views.items())
    views.extend((None, v) for v in session.anonymous)
    anonymous_cursors = {}
    for key, view in views:
        title = repr(key) if key else "anonymous"
        count = len(view._presentations)
        state = "open" if count else "closed"
        noun = "presentation" if count == 1 else "presentations"
        cursor = view.selection
        name = session.selections._name(cursor)
        if name:
            target = repr(name)
        elif cursor is session.selection:
            target = "default"
        else:
            index = anonymous_cursors.setdefault(
                cursor, len(anonymous_cursors) + 1
            )
            target = f"anonymous #{index}"
        lines.append(
            f"view {title} ({state}, {len(view._source._result)} source, "
            f"{len(view._exclude._result)} excluded, "
            f"{count} {noun})\n"
            f"  style={label(view.style)} overlay={label(view.overlay)} "
            f"cursor={target} ({len(cursor._result)} selected)"
        )
    return "\n".join(lines)


session = _Session()
