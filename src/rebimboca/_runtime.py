"""Propagate changes only through explicitly shared definitions."""

from threading import local

from ._ifc import is_model
from ._inventory import _live_views
from ._selection import (
    _derived,
    _ElementSet,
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
        _refresh_affected(changed, models=set(), delta=delta, cursor=selection)


def update(*targets):
    """Refresh explicit definitions, or all live queries by default.

    Passing IFC files limits geometry invalidation only. Queries can
    depend on several files, so this still refreshes live queries.
    """
    _update(targets, include_live=True)


def update_scoped(targets, *, views=(), styles=(), validate=None):
    """Refresh only explicit project definitions and their consumers."""
    _update(
        (*targets, *views, *styles),
        include_live=False,
        validate=validate,
    )


def _update(targets, *, include_live, validate=None):
    from ._view import View

    if getattr(_current, "updating", False):
        raise RuntimeError("Cannot call update() during an update")
    models = None
    selected = []
    for target in targets:
        if is_model(target):
            if models is None:
                models = set()
            models.add(target)
        else:
            selected.append(target)
    if include_live and (not targets or (models is not None and not selected)):
        selected = [*_live_views, *_derived]
    views, groups = set(), set()
    for target in selected:
        if isinstance(target, View):
            views.add(target)
            groups.update(target._groups())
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
        _refresh_affected(
            changed,
            views=views,
            models=models,
            validate=validate,
        )
    finally:
        _current.updating = False


def _refresh_affected(
    changed,
    *,
    views=(),
    models=None,
    delta=frozenset(),
    cursor=None,
    validate=None,
):
    """Rebind all sources before the first presentation redraws.

    Consumers include affected views beyond explicit targets. When no
    model list is supplied, invalidate files referenced by explicit
    views after rebinding; views sharing an invalidated model refresh
    together to keep the shared store consistent.
    """
    consumers = set(views)
    for group in changed:
        if group._users:
            consumers.update(group._users)
    for view in consumers:
        if view._source in changed:
            view._rebind()
    if validate is not None:
        validate()
    if models is None:
        models = (
            {file for view in consumers for file in view._geometry.files}
            if views
            else set()
        )
    else:
        models = set(models)
    if models:
        for view in tuple(_live_views):
            if not models.isdisjoint(view._geometry.files):
                consumers.add(view)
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
