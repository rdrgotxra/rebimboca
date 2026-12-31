"""Describe definitions and trace individual display decisions."""

from . import _ifc
from ._definition import (
    _Definition,
    _Restriction,
    depends_on_cursor,
    resolve,
    source_of,
)
from ._material import appearance
from ._query import _Query
from ._representation import _can_highlight, _feedback_values


def describe_style(item, depth=4):
    """Show declarations and limit the depth of nested sources."""
    if isinstance(item, _Restriction):
        label = describe_style(item.source, depth - 1)
        for group in item.selections:
            if isinstance(group, _Query):
                label += f" @ {group!r}"
                continue
            count = len(group._snapshot())
            noun = "element" if count == 1 else "elements"
            label += f" @ {count} {noun}"
        return label
    if depth <= 0:
        return "..."
    values = [describe_style(source, depth - 1) for source in item.composition]
    if not isinstance(item, _Definition):
        for key, items in item._channels.items():
            if items:
                parts = [describe_style(x, depth - 1) for x in items]
                text = parts[0] if len(parts) == 1 else f"({', '.join(parts)})"
                values.append(f"{key}={text}")
    if item.name is not None:
        values.append(f"name={item.name!r}")
    if isinstance(item, _Definition):
        values.extend(f"{k}={v!r}" for k, v in item._declared.items())
    return f"{type(item).__name__}({', '.join(values)})"


def describe_view(view):
    """Summarize the definition without evaluating user queries."""
    name = f"name={view.name!r}, " if view.name is not None else ""
    channels = "".join(
        f"{key}={items!r}, " for key, items in view._channels.items() if items
    )
    return (
        f"View({name}source={len(view._content)}, "
        f"{channels}open={bool(view._presentations)})"
    )


class _Trace:
    """Record every path, including shadowed declarations."""

    def __init__(self, layers):
        self.layers = layers
        self.decisions = {}

    def skipped(self, index, path, node, key, pending):
        """Record skipped declarations without reading queries."""
        value = node._declared[key]
        if isinstance(value, _Query):
            self(index, path, node, key, None, "unevaluated")
        else:
            status = "waiting" if pending else "overridden"
            self(index, path, node, key, value, status)

    def __call__(self, index, path, node, key, value, status):
        decision = {
            "layer": self.layers[index][0],
            "definition": node,
            "path": path,
            "value": value,
            "status": status,
        }
        if isinstance(node._declared[key], _Query):
            decision["query"] = node._declared[key]
        self.decisions.setdefault(key, []).append(decision)


def _trace(layers, element, surface, *, domain="content", feedback=None):
    trace = _Trace(layers)
    settings = resolve(
        [root for _, root in layers],
        element,
        surface,
        trace=trace,
        feedback=feedback,
        domain=domain,
    )
    report = {"resolved": settings, "decisions": trace.decisions}
    details = report.copy()
    if _ifc.is_entity(surface) and surface.is_a("IfcSurfaceStyle"):
        original = _ifc.surface_appearance(surface)
        details["original"] = dict(
            zip(("color", "opacity"), original, strict=True)
        )
        details["effective"] = appearance(settings, original)._asdict()
    report["appearance"] = details
    return report


def explain_definition(item, element, surface):
    family = type(source_of(item)).composition.family
    layer = family.__name__.lower()
    return _trace(((layer, item),), element, surface)


def explain(view, element, surface):
    """Trace declarations by priority without invoking materials."""
    if element is not None and element not in view:
        return {
            "content": "outside",
            "resolved": {"visible": False},
            "presented": {},
            "decisions": {},
        }

    global_view = element is None and surface is None
    names = ("style", "environment") if global_view else view._content_channels
    layers = [(key, item) for key in names for item in getattr(view, key)]
    if global_view:
        from . import presets

        layers.insert(0, ("default", presets.default))

    protected = set()
    selected = not global_view and element in view.selection()
    report = _trace(
        layers,
        element,
        surface,
        domain="scene" if global_view else "content",
        feedback=(view.selection, protected) if selected else None,
    )
    resolved = report["resolved"]
    if global_view:
        cameras = [("style", item) for item in view.style]
        cameras.extend(("camera", item) for item in view.camera)
        camera_trace = _Trace(cameras)
        settings = resolve(
            [root for _, root in cameras], domain="camera", trace=camera_trace
        )
        report["camera"] = {
            "resolved": settings,
            "decisions": camera_trace.decisions,
        }
    if selected and _can_highlight(resolved):
        feedback = _trace(
            (("selection", view._selection_rule),), element, surface
        )
        overlay = _feedback_values(feedback["resolved"], protected)
        presented = resolved | overlay
        for key in overlay:
            entries = report["decisions"].setdefault(key, [])
            waiting = _feedback_pending(
                report["decisions"], key, view.selection
            )
            if waiting:
                presented.pop(key)
                feedback["decisions"][key][0]["status"] = "waiting"
            for entry in entries:
                if entry["status"] == "winner":
                    entry["status"] = "waiting" if waiting else "overridden"
            entries[:0] = feedback["decisions"][key]
        report["resolved"] = presented
        details = report["appearance"]
        details["resolved"] = presented
        if "original" in details:
            details["effective"] = appearance(
                presented, _ifc.surface_appearance(surface)
            )._asdict()
    return {
        "content": "view" if global_view else "included",
        "resolved": resolved,
        "presented": report.pop("resolved"),
        **report,
    }


def _feedback_pending(decisions, key, cursor):
    """Defer feedback if eligibility or protection may change."""
    for gate in ("visible", "opacity", "highlightable"):
        if any(d["status"] == "pending" for d in decisions.get(gate, ())):
            return True
    entries = decisions[key]
    return any(d["status"] == "pending" for d in entries) and any(
        depends_on_cursor(d["path"], cursor)
        for d in entries
        if d["status"] != "missing"
    )
