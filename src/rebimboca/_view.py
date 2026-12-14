"""Keep an architectural view independent of its presentation."""

from collections.abc import Mapping

from ._style import _MISSING, Style


def _check_priority(priority):
    if not isinstance(priority, int) or isinstance(priority, bool):
        raise TypeError("priority expects int, excluding bool")


class _Overlays(Mapping):
    """Keep live styles in ascending priority order for one view."""

    __slots__ = ("_enabled", "_entries", "_view")

    def __init__(self, view):
        self._view = view
        self._entries = {}
        self._enabled = True

    @property
    def enabled(self):
        """Whether the view includes these entries in its resolution."""
        return self._enabled

    @enabled.setter
    def enabled(self, enabled):
        if not isinstance(enabled, bool):
            raise TypeError("enabled expects bool")
        if self._enabled != enabled:
            self._enabled = enabled
            self._view._recompose()

    def __iter__(self):
        return iter(sorted(self._entries))

    def __len__(self):
        return len(self._entries)

    def __getitem__(self, priority):
        _check_priority(priority)
        return self._entries[priority]

    def __setitem__(self, priority, style):
        _check_priority(priority)
        if not isinstance(style, Style):
            raise TypeError("overlay expects Style")
        if self._entries.get(priority) is style:
            return
        self._entries[priority] = style
        if self._enabled:
            self._view._recompose()

    def __delitem__(self, priority):
        self.pop(priority)

    def pop(self, priority):
        """Remove and return the style at this priority."""
        _check_priority(priority)
        style = self._entries.pop(priority)
        if self._enabled:
            self._view._recompose()
        return style

    def clear(self):
        """Remove all entries without changing the enabled flag."""
        if self._entries:
            self._entries.clear()
            if self._enabled:
                self._view._recompose()


class View:
    """Compose a base style and numbered overlays across openings."""

    __slots__ = (
        "__weakref__",
        "_observed",
        "_overlays",
        "_style",
        "_viewport",
    )

    def __init__(self, *, style=None):
        self._viewport = None
        self._observed = set()
        self._overlays = _Overlays(self)
        self.style = Style() if style is None else style

    @property
    def style(self):
        """The base representation, independent of the overlays."""
        return self._style

    @style.setter
    def style(self, style):
        if not isinstance(style, Style):
            raise TypeError("style expects Style")
        self._style = style
        self._recompose()

    @property
    def overlays(self):
        """Styles applied after the base, keyed by integer priority."""
        return self._overlays

    def _styles(self):
        yield self._style
        if self._overlays.enabled:
            yield from self._overlays.values()

    def resolve(self, element=_MISSING):
        """Resolve each property in priority order, even when closed."""
        result = {}
        for style in self._styles():
            result.update(style.resolve(element))
        return result

    def _dependencies(self):
        # Repeated styles affect precedence but need one subscription.
        return {node for style in self._styles() for node in style._lineage()}

    def _observe(self, dependencies):
        for node in self._observed - dependencies:
            node._observers.discard(self)
        for node in dependencies - self._observed:
            node._observers.add(self)
        self._observed = dependencies

    def _recompose(self):
        if self._viewport is not None:
            self._observe(self._dependencies())
            self._refresh()

    def _refresh(self):
        if self._viewport is not None:
            self._viewport.update(self.resolve())

    def show(self):
        """Open or reuse a viewport. Return its canvas in notebooks."""
        if self._viewport is not None:
            return self._viewport.show()

        from ._viewport import Viewport

        viewport = Viewport(self.resolve(), on_close=self._closed)
        self._viewport = viewport
        try:
            self._observe(self._dependencies())
            return viewport.show()
        except Exception:
            viewport.close()
            raise

    def close(self):
        """Close the presentation without discarding the view."""
        if self._viewport is not None:
            self._viewport.close()

    def _closed(self, viewport):
        if self._viewport is viewport:
            self._observe(set())
            self._viewport = None
