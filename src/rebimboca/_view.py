"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet

from . import _runtime, _style, _validate, presets
from ._inventory import views
from ._selection import Selection, _ElementSet
from ._selection import selection as default_selection
from ._store import GeometrySource


def _is_visible(props):
    return props.get("visible", True) and props.get("opacity") != 0


def _layer(value):
    return _style.Style() if value is None else _style.check_source(value)


class _Layer:
    """Manage a style layer slot and its replacement."""

    def __init__(self, doc):
        self.__doc__ = doc

    def __set_name__(self, owner, name):
        self.storage = f"_{name}"

    def __get__(self, view, owner=None):
        if view is None:
            return self
        return getattr(view, self.storage)

    def __set__(self, view, value):
        previous = getattr(view, self.storage)
        layer = _layer(value)
        setattr(view, self.storage, layer)
        view._layer_changed(previous, layer)

    def __delete__(self, view):
        self.__set__(view, None)


class _Elements:
    """Bind an element set slot and report changes to the view."""

    def __init__(self, changed, doc):
        self.changed = changed
        self.__doc__ = doc

    def __set_name__(self, owner, name):
        self.storage = f"_{name}"

    def __get__(self, view, owner=None):
        if view is None:
            return self
        return getattr(view, self.storage)()

    def __set__(self, view, value):
        previous = getattr(view, self.storage)()
        group = _ElementSet._bind(value)
        setattr(view, self.storage, group)
        getattr(view, self.changed)(previous, group)

    def __delete__(self, view):
        self.__set__(view, None)


class View:
    """Compose a working style and a temporary overlay.

    Both layers start as distinct empty local styles. Assigning None or
    deleting a layer detaches its current object and installs a fresh
    empty local Style; the previous object is left untouched. Selection
    feedback applies last, only during presentation.
    """

    __slots__ = (
        "__weakref__",
        "_dependencies",
        "_exclude",
        "_geometry",
        "_name",
        "_overlay",
        "_panel",
        "_presentations",
        "_selection",
        "_source",
        "_style",
        "_subscriptions",
    )

    style = _Layer("The working layer, an empty local Style until assigned.")
    overlay = _Layer("The temporary layer above the working style.")
    source = _Elements(
        "_source_changed",
        "The frozen union of explicit elements and file products.",
    )
    exclude = _Elements(
        "_exclude_changed",
        "Current elements excluded before applying styles.",
    )

    def __init__(
        self,
        *,
        name=None,
        selection=default_selection,
        source=None,
        exclude=None,
        style=None,
        overlay=None,
    ):
        self._name = _validate.name(name)
        self._panel = None
        if not isinstance(selection, Selection):
            raise TypeError("Expected a Selection")
        self._selection = selection
        self._presentations = WeakSet()
        self._source = _ElementSet._bind(source)
        self._rebind()
        self._exclude = _ElementSet._bind(exclude)
        self._style = _layer(style)
        self._overlay = _layer(overlay)
        self._subscriptions = set()
        self._bind_layers()
        views._add(self)

    @property
    def name(self):
        """The optional view label, also used for desktop windows."""
        return self._name

    @property
    def selection(self):
        """The cursor shared by all presentations of this view."""
        return self._selection

    def _reset_framing(self):
        for port in tuple(self._presentations):
            port.reset_framing()

    def _layers(self):
        return presets.default, self._style, self._overlay

    def _layer_changed(self, previous, value):
        if previous is value:
            return
        self._bind_layers()
        layers = (previous, value)
        if any(not layer._is_empty() for layer in layers):
            self._refresh()

    def _source_changed(self, previous, source):
        self._subscribe()
        current = source()
        if current == previous:
            return
        self._rebind()
        if (
            self._presentations
            and self._geometry.files
            and current.isdisjoint(previous)
        ):
            self._reset_framing()
        self._refresh()

    def _exclude_changed(self, previous, exclude):
        self._subscribe()
        if previous != exclude():
            self._refresh()

    def _rebind(self):
        """Bind the current source to stores without triangulating."""
        self._geometry = GeometrySource(self.source)

    def _apply_update(self, models, changed, delta=frozenset()):
        """Decide whether to redraw and whether to reset framing."""
        if not self._presentations:
            return False

        if self._source in changed:
            self._reset_framing()
            return True

        if not models.isdisjoint(self._geometry.files):
            if self._geometry.fully_covered_by(models, self.exclude):
                self._reset_framing()
            return True

        # An appearance change alone must preserve the camera.
        return (
            self._exclude in changed
            or not changed.isdisjoint(self._dependencies.selections)
            or (
                self.selection in changed and not delta.isdisjoint(self.source)
            )
        )

    def __repr__(self):
        from ._inspect import describe_view

        return describe_view(self)

    def __contains__(self, element):
        """Return whether the element belongs to the view's content."""
        return element in self.source and element not in self.exclude

    def resolve(self, element=None):
        """Resolve the composition without cursor feedback."""
        if element is not None and element not in self:
            return {"visible": False}
        return _style.resolve(self._layers(), element)

    def explain(self, element=None):
        """Trace applicable declarations, including cursor feedback."""
        from ._inspect import explain

        return explain(self, element)

    def _visible(self):
        """Resolve visibility before requesting triangles."""
        visible = {}
        selected = self.selection()
        layers = self._layers()
        for element in self.source:
            if element in self.exclude:
                continue
            props = _style.resolve(layers, element)
            if not _is_visible(props):
                continue
            if element in selected:
                props.update(presets.selected.resolve(element))
                if not _is_visible(props):
                    continue
            visible[element] = props
        return visible

    def render(self, size=(800, 600)):
        """Return a fitted RGBA image as a NumPy array."""
        from ._presentation import render

        return render(self, size)

    def _bind_layers(self):
        """Dependencies belong to the composition, even when closed."""
        self._dependencies = _style.dependencies(self._layers())
        self._dependencies.styles.add(presets.selected)
        self._subscribe()

    def _subscribe(self):
        """Subscribe to direct inputs and the active cursor."""
        current = {
            self._source,
            self._exclude,
            self.selection,
            *self._dependencies.selections,
            *self._dependencies.styles,
        }
        for item in self._subscriptions - current:
            item._users.discard(self)
        for item in current - self._subscriptions:
            if item._users is None:
                item._users = WeakSet()
            item._users.add(self)
        self._subscriptions = current

    def _refresh(self):
        _runtime.refresh((self,))

    def show(self, *, size=(720, 540)):
        """Show a widget in Marimo or open a desktop window."""
        from ._viewport import show

        return show(self, size)

    def present(self, canvas):
        """Attach an independent presentation to a supplied canvas."""
        from ._presentation import Presentation

        return Presentation(self, canvas=canvas)

    def close(self):
        """Close every presentation and retain this definition."""
        for port in tuple(self._presentations):
            port.close()
