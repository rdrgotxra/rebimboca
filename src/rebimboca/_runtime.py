"""Propagate changes only through explicitly shared definitions."""

from threading import local

from ._ifc import is_model
from ._inventory import views as live_views
from ._selection import (
    _ElementSet,
    _linked,
    element_set,
    query_groups,
    renew_models,
    renew_selection,
)
from ._store import invalidate
from ._style import Contribution, dependencies

_current = local()


def select(selection, elements):
    """Replace or clear one cursor and notify its consumers."""
    if getattr(_current, "updating", False):
        raise RuntimeError("Cannot change selection during an update")
    current = element_set(elements)
    delta = selection() ^ current
    if delta:
        changed = renew_selection(selection, current)
        _refresh_affected(set(), (), changed, delta, selection)


def update(*targets):
    """Refresh explicit definitions, or all live queries by default.

    Passing IFC files limits geometry invalidation only. Queries can
    depend on several files, so this still refreshes all live queries.
    """
    from ._view import View

    if getattr(_current, "updating", False):
        raise RuntimeError("Cannot call update() during an update")
    models = None
    if not targets or is_model(targets[0]):
        if targets:
            if not all(is_model(file) for file in targets):
                raise TypeError("Expected open IFC files")
            models = targets
        targets = (*live_views, *_linked)
    views, groups = set(), set()
    for target in targets:
        if isinstance(target, View):
            views.add(target)
            groups.update((target._source, target._exclude))
            groups.update(target._dependencies.selections)
        elif isinstance(target, _ElementSet):
            groups.add(target)
        elif isinstance(target, Contribution):
            groups.update(dependencies((target,)).selections)
        elif callable(target):
            groups.update(query_groups(target))
        else:
            raise TypeError(
                "Expected a View, Selection, query, Style or restriction"
            )

    _current.updating = True
    try:
        changed = renew_models(groups)
        _refresh_affected(views, models, changed)
    finally:
        _current.updating = False


def _refresh_affected(views, models, changed, delta=frozenset(), cursor=None):
    """Rebind all sources before the first presentation redraws."""
    consumers = views.copy()
    for group in changed:
        if group._users:
            consumers.update(group._users)
    for view in consumers:
        if view._source in changed:
            view._rebind()
    # Queries may have moved a view to a different IFC file.
    if models is None:
        models = {file for view in views for file in view._geometry.files}
    else:
        models = set(models)
    if models:
        invalidate(models)
    affected = [
        v for v in consumers if v._apply_update(models, changed, delta)
    ]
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
