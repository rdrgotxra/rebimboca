"""Summarize the session and trace individual display decisions."""

from . import presets
from ._style import _MISSING, Restriction, _applicable
from ._view import _is_visible


def summary(session):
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
        f"selected: {len(session.selection._result)}",
    ]
    views = list(session.views.items())
    views.extend((None, v) for v in session.anonymous)
    for key, view in views:
        title = repr(key) if key else "anonymous"
        state = "open" if view._viewport is not None else "closed"
        lines.append(
            f"view {title} ({state}, {len(view._source._result)} source, "
            f"{len(view._exclude._result)} excluded) "
            f"style={label(view.style)} overlay={label(view.overlay)}"
        )
    return "\n".join(lines)


def explain(view, element):
    """Trace declarations by priority without invoking materials."""
    from ._session import session

    if element is not _MISSING and element not in view:
        reason = "excluded" if element in view.source else "outside"
        return {
            "content": reason,
            "resolved": {"visible": False},
            "presented": {},
            "decisions": {},
        }

    decisions = {}

    def collect(layer, root):
        trace = {}
        for style in _applicable((root,), element, trace=trace):
            values = style._view if element is _MISSING else style._element
            for key, value in values.items():
                decisions.setdefault(key, []).append(
                    {
                        "layer": layer,
                        "style": style,
                        "path": trace["path"],
                        "value": value,
                    }
                )

    resolved = view.resolve(element)
    if (
        element is not _MISSING
        and _is_visible(resolved)
        and element in session.selection
    ):
        collect("selection", presets.selected)
    collect("overlay", view.overlay)
    collect("style", view.style)
    collect("default", presets.default)
    presented = {
        key: choices[0]["value"] for key, choices in decisions.items()
    }
    return {
        "content": "view" if element is _MISSING else "included",
        "resolved": resolved,
        "presented": presented,
        "decisions": decisions,
    }
