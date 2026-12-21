"""Coordinate selection, updates and redraws in this interpreter."""

from weakref import WeakSet

from ._ifc import is_model
from ._selection import element_set, renew_models, renew_selection, selection
from ._store import invalidate

_MISSING = object()
views = WeakSet()
_updating = False


def select(*elements):
    """Replace the selection, or clear it with no arguments."""
    if _updating:
        raise RuntimeError("Cannot call select() during an update")
    current = element_set(elements)
    delta = selection() ^ current
    if not delta:
        return
    changed = renew_selection(current)
    _refresh_affected(tuple(views), frozenset(), changed, delta)


def update(model=_MISSING, *others):
    """Refresh all queries and invalidate all or selected IFC files."""
    global _updating
    if _updating:
        raise RuntimeError("Cannot call update() during an update")
    models = None
    if model is not _MISSING:
        files = (model, *others)
        if not all(is_model(file) for file in files):
            raise TypeError("Expected open IFC files")
        models = set(files)

    _updating = True
    try:
        current = tuple(views)
        changed = renew_models()
        invalidate(models)
        _refresh_affected(current, models, changed)
    finally:
        _updating = False


def _refresh_affected(current, models, changed, delta=frozenset()):
    """Rebind all sources before the first viewport redraws."""
    affected = []
    for view in current:
        if view._apply_update(models, changed, delta):
            affected.append(view)
    refresh_views(affected)


def style_changed(style, *, view_only):
    """Find consumers in the dependencies cached by each open view."""
    affected = (v for v in views if style in v._observed.styles)
    refresh_views(affected, view_only=view_only)


def refresh_views(observers, *, view_only=False):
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
