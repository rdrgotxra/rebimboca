"""Describe definitions and trace individual display decisions."""

from . import _ifc, style
from ._definition import (
    _Restriction,
    depends_on_cursor,
    resolve,
    source_of,
)
from ._material import appearance
from ._query import _Query
from ._representation import selection_feedback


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
        if not item.source._has_content:
            label += " [no content settings]"
        return label
    if item._preset:
        return item._preset
    if depth <= 0:
        return "..."
    constructor = type(item).__name__
    sources = item.composition
    if sources and type(sources[0]) is type(item) and sources[0]._preset:
        constructor = sources[0]._preset
        sources = sources[1:]
    values = [describe_style(source, depth - 1) for source in sources]
    if item.name is not None:
        values.append(f"name={item.name!r}")
    values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    return f"{constructor}({', '.join(values)})"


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

    def __init__(self, layer, *, default=False):
        self.layer = layer
        self.default = default
        self.decisions = {}

    def skipped(self, index, path, node, key, pending):
        """Record skipped declarations without reading queries."""
        value = getattr(node, key)
        if isinstance(value, _Query):
            self(index, path, node, key, None, "unevaluated")
        else:
            status = "waiting" if pending else "overridden"
            self(index, path, node, key, value, status)

    def __call__(self, index, path, node, key, value, status):
        decision = {
            "layer": "default" if self.default and index == 0 else self.layer,
            "definition": node,
            "path": path,
            "value": value,
            "status": status,
        }
        declaration = getattr(node, key)
        if isinstance(declaration, _Query):
            decision["query"] = declaration
        self.decisions.setdefault(key, []).append(decision)


def _appearance(settings, decisions, surface):
    details = {"resolved": settings, "decisions": decisions}
    if _ifc.is_entity(surface) and surface.is_a("IfcSurfaceStyle"):
        original = _ifc.surface_appearance(surface)
        details["original"] = dict(
            zip(("color", "opacity"), original, strict=True)
        )
        details["effective"] = appearance(settings, original)._asdict()
    return details


def explain_definition(item, element, surface):
    family = type(source_of(item)).composition.family
    trace = _Trace(family.__name__.lower())
    settings = resolve((item,), element, surface, trace=trace, domain="all")
    return {
        "resolved": settings,
        "decisions": trace.decisions,
        "appearance": _appearance(settings, trace.decisions, surface),
    }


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
    trace = _Trace("style", default=global_view)
    protected = set()
    selected = not global_view and element in view.selection()
    resolved = view._resolve(
        element,
        surface,
        trace=trace,
        feedback=(view.selection, protected) if selected else None,
    )
    presented = resolved
    report = {}
    if global_view:
        camera_trace = _Trace("camera")
        report["camera"] = {
            "resolved": resolve(view.camera, trace=camera_trace),
            "decisions": camera_trace.decisions,
        }
    if selected and (overlay := selection_feedback(resolved, protected)):
        rule = style.selected @ view.selection
        feedback = _Trace("selection")
        presented = resolved | overlay
        for key, value in overlay.items():
            entries = trace.decisions.setdefault(key, [])
            waiting = _feedback_pending(trace.decisions, key, view.selection)
            if waiting:
                presented.pop(key)
            feedback(
                0,
                (rule,),
                style.selected,
                key,
                value,
                "waiting" if waiting else "winner",
            )
            for entry in entries:
                if entry["status"] == "winner":
                    entry["status"] = "waiting" if waiting else "overridden"
            entries[:0] = feedback.decisions[key]
    return {
        "content": "view" if global_view else "included",
        "resolved": resolved,
        "presented": presented,
        "decisions": trace.decisions,
        "appearance": _appearance(presented, trace.decisions, surface),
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
