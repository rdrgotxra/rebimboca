"""Coordinate live views and changes independently of the host."""

from weakref import WeakSet

from ._ifc import is_model
from ._selection import (
    ActiveSelection,
    element_set,
    renew_models,
    renew_selection,
)
from ._store import invalidate

_MISSING = object()
views = WeakSet()
default_selection = ActiveSelection()
_updating = False


def select(selection, elements):
    """Replace or clear the active selection."""
    if _updating:
        raise RuntimeError("Cannot call select() during an update")
    current = element_set(elements)
    delta = selection() ^ current
    if delta:
        changed = renew_selection(selection, current)
        _refresh_affected(tuple(views), frozenset(), changed, delta, selection)


def update(model=_MISSING, *others):
    """Refresh queries and invalidate all or selected IFC files."""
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


def style_changed(style, *, view_only):
    affected = (
        v
        for v in views
        if v._presentations and style in v._dependencies.styles
    )
    refresh(affected, view_only=view_only)


def _refresh_affected(
    current, models, changed, delta=frozenset(), cursor=None
):
    """Rebind all sources before the first viewport redraws."""
    affected = [v for v in current if v._apply_update(models, changed, delta)]
    refresh(affected, cursor=cursor)


def refresh(affected, *, view_only=False, cursor=None):
    """Try every presentation before reporting errors."""
    errors = []
    for view in tuple(affected):
        for port in tuple(view._presentations):
            try:
                port.update(view, view_only=view_only)
            except Exception as error:  # noqa: BLE001
                errors.append(error)
    # The cursor is already committed, even if a renderer failed.
    if cursor is not None and cursor._on_change is not None:
        try:
            cursor._on_change(cursor())
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise ExceptionGroup("Updates failed", errors)
