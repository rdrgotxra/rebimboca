"""Describe definitions and trace individual display decisions."""

from . import presets
from ._style import _MISSING, Restriction, _applicable
from ._view import _is_visible


def describe_style(item, depth=4, *, names=None):
    """Expand anonymous sources and abbreviate named ones."""
    if isinstance(item, Restriction):
        count = len(item.selection._result)
        noun = "element" if count == 1 else "elements"
        label = describe_style(item.style, depth, names=names)
        return f"{label} @ {count} {noun}"
    key = names._name(item) if names else None
    if key is not None:
        return f"styles[{key!r}]"
    if not depth:
        return "..."
    values = [
        describe_style(source, depth - 1, names=names)
        for source in item.sources
    ]
    values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    return f"{type(item).__name__}({', '.join(values)})"


def describe_view(view, *, names=None):
    """Summarize the definition without evaluating user queries."""
    return (
        f"View(source={len(view._source._result)}, "
        f"exclude={len(view._exclude._result)}, "
        f"style={describe_style(view.style, names=names)}, "
        f"overlay={describe_style(view.overlay, names=names)}, "
        f"open={bool(view._presentations)})"
    )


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
