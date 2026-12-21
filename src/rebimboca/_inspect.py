"""Summarize the session and trace individual display decisions."""

from . import presets
from ._style import _MISSING, Restriction, _applicable
from ._view import _is_visible


def describe_style(item, depth=4, *, root=False):
    """Expand anonymous sources and abbreviate named ones."""
    from ._session import session

    if isinstance(item, Restriction):
        count = len(item.selection._result)
        noun = "element" if count == 1 else "elements"
        return f"{describe_style(item.style, depth)} @ {count} {noun}"
    key = session.styles._name(item)
    if key is not None and not root:
        return f"styles[{key!r}]"
    if not depth:
        return "..."
    values = [describe_style(source, depth - 1) for source in item.sources]
    values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    prefix = f"styles[{key!r}] = " if key is not None else ""
    return f"{prefix}{type(item).__name__}({', '.join(values)})"


def describe_view(view):
    """Summarize the definition without evaluating user queries."""
    from ._session import session

    key = session.views._name(view)
    prefix = f"views[{key!r}] = " if key else ""
    return (
        f"{prefix}View(source={len(view._source._result)}, "
        f"exclude={len(view._exclude._result)}, "
        f"style={describe_style(view.style)}, "
        f"overlay={describe_style(view.overlay)}, "
        f"open={bool(view._presentations)})"
    )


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
        f"default cursor: {len(session.selection._result)} selected",
    ]
    views = list(session.views.items())
    views.extend((None, v) for v in session.anonymous)
    anonymous_cursors = {}
    for key, view in views:
        title = repr(key) if key else "anonymous"
        count = len(view._presentations)
        state = "open" if count else "closed"
        noun = "presentation" if count == 1 else "presentations"
        cursor = view.selection
        name = session.selections._name(cursor)
        if name:
            target = repr(name)
        elif cursor is session.selection:
            target = "default"
        else:
            index = anonymous_cursors.setdefault(
                cursor, len(anonymous_cursors) + 1
            )
            target = f"anonymous #{index}"
        lines.append(
            f"view {title} ({state}, {len(view._source._result)} source, "
            f"{len(view._exclude._result)} excluded, "
            f"{count} {noun})\n"
            f"  style={label(view.style)} overlay={label(view.overlay)} "
            f"cursor={target} ({len(cursor._result)} selected)"
        )
    return "\n".join(lines)


def explain(view, element):
    """Trace declarations by priority without invoking materials."""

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
        and element in view.selection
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
