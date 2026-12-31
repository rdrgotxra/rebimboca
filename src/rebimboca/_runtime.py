"""Propagate changes only through explicitly shared definitions."""

from threading import local
from time import monotonic
from weakref import WeakSet

from ._camera import Camera
from ._environment import Environment
from ._ifc import invalidate, is_model
from ._selection import _external, element_set, refresh_inputs

_current = local()
_live_views = WeakSet()


def camera_peers(source):
    """Find views sharing a direct camera and its resolved settings."""
    settings = source._camera_settings()
    for view in tuple(_live_views):
        if view is source or (
            view.camera == source.camera
            and view._camera_settings() == settings
        ):
            yield view


def notify(definition):
    """Find consumers from the dependencies each view already holds."""
    affected = [
        view
        for view in _live_views
        if definition in view._dependencies.definitions
    ]
    if isinstance(definition, Camera):
        for view in affected:
            view._bind_target()
    if affected:
        refresh(
            affected, view_only=isinstance(definition, (Camera, Environment))
        )


def updating():
    """Keep explicit source updates synchronous for error reporting."""
    return getattr(_current, "updating", False)


def progress_callback():
    """Keep the desktop responsive during an explicit IFC rebuild."""
    windows = getattr(_current, "windows", ())
    if not windows:
        return None
    next_frame = monotonic() + 0.1

    def progress(done, total):
        nonlocal next_frame
        now = monotonic()
        if now >= next_frame:
            next_frame = now + 1 / 20
            for window in windows:
                window._progress(done, total)

    return progress


def select(selection, elements):
    """Replace or clear one cursor and notify its consumers."""
    if updating():
        raise RuntimeError("Cannot change selection during an update")
    current = element_set(elements)
    previous = selection()
    delta = previous ^ current
    if not delta:
        return

    # Only changed members can enter or leave a scope. Share both
    # projections across views for the duration of this edit.
    before = {selection: previous.intersection(delta)}
    after = {selection: current.intersection(delta)}

    def scope_changed(scope):
        old = scope._read(before, targets=delta)
        new = scope._read(after, targets=delta)
        return old != new

    selection._local = current
    affected = _affected_views(
        {selection}, delta=delta, scope_changed=scope_changed
    )
    refresh(affected, cursor=selection)


def update(*models):
    """Refresh queries and invalidate all or selected IFC files."""
    if not all(map(is_model, models)):
        raise TypeError(
            "Expected an IFC file. Use view.update() for one view."
        )
    # A query may read several files, even when only one was edited.
    _update(set(_live_views), set(_external), set(models) or None)


def update_view(view):
    """Refresh the view's bindings and consumers of shared inputs."""
    _update({view}, set(view._groups()), None)


def _update(views, groups, models):
    """Publish inputs together before redrawing affected views."""
    if updating():
        raise RuntimeError("Cannot call update() during an update")
    _current.updating = True
    try:
        changed = refresh_inputs(groups)
        affected = _affected_views(changed, views=views, models=models)
        _current.windows = [
            port
            for view in _live_views
            for port in view._presentations
            if hasattr(type(port), "_progress")
        ]
        try:
            refresh(affected)
        finally:
            windows = _current.windows
            del _current.windows
            for window in windows:
                window._progress(None, None)
    finally:
        _current.updating = False


def _affected_views(
    changed,
    *,
    views=(),
    models=None,
    delta=frozenset(),
    scope_changed=None,
):
    """Rebind all sources before the first presentation redraws.

    Consumers include affected views beyond explicit targets. When no
    model list is supplied, invalidate files referenced by explicit
    views and rebound sources. All consumers of these files refresh
    together to keep the shared store consistent.
    """
    consumers = set(views)
    if changed:
        consumers.update(
            view
            for view in _live_views
            if not changed.isdisjoint(view._groups())
        )
    snapshots = {}
    rebound = set()
    for view in consumers:
        if not changed.isdisjoint(view._source_inputs):
            current = view._source._snapshot(snapshots)
            if view._rebind(current, external=True):
                rebound.add(view)
    if models is None:
        # A shared style input can require a redraw without changing
        # the model or the elements bound to a consumer.
        targets = views | rebound if views else ()
        models = {file for view in targets for file in view._geometry.files}
    else:
        models = set(models)
    if models:
        for view in tuple(_live_views):
            if not models.isdisjoint(view._geometry.files):
                consumers.add(view)
        invalidate(models)
    return [
        v
        for v in consumers
        if v in rebound
        or v._apply_update(models, changed, delta, scope_changed)
    ]


def refresh(affected, *, view_only=False, cursor=None):
    """Try every presentation before reporting errors."""
    errors = []
    views = tuple(affected)
    for view in views:
        view._invalidate(view_only)
    for view in views:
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
