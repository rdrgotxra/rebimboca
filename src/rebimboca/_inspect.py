"""Describe definitions and trace individual display decisions."""

from ._definition import Restriction
from ._style import _applicable


def describe_style(item, depth=4):
    """Show declarations and limit the depth of nested sources."""
    if isinstance(item, Restriction):
        count = len(item.selection._snapshot())
        noun = "element" if count == 1 else "elements"
        label = describe_style(item.source, depth - 1)
        return f"{label} @ {count} {noun}"
    if depth <= 0:
        return "..."
    values = [describe_style(source, depth - 1) for source in item.sources]
    if item.name is not None:
        values.append(f"name={item.name!r}")
    values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    return f"{type(item).__name__}({', '.join(values)})"


def describe_view(view):
    """Summarize the definition without evaluating user queries."""
    name = f"name={view.name!r}, " if view.name is not None else ""
    return (
        f"View({name}source={len(view._source._snapshot())}, "
        f"style={view.style!r}, "
        f"open={bool(view._presentations)})"
    )


def explain(view, element):
    """Trace declarations by priority without invoking materials."""

    if element is not None and element not in view:
        return {
            "content": "outside",
            "resolved": {"visible": False},
            "presented": {},
            "decisions": {},
        }

    decisions = {}

    def collect(layer, root):
        if root is None:
            return
        for style, path in _applicable((root,), element, paths=True):
            for key, value in style._declarations(element).items():
                decisions.setdefault(key, []).append(
                    {
                        "layer": layer,
                        "style": style,
                        "path": path,
                        "value": value,
                    }
                )

    resolved, layers = view._decision_layers(element)
    for layer, root in layers:
        collect(layer, root)
    presented = {
        key: choices[0]["value"] for key, choices in decisions.items()
    }
    return {
        "content": "view" if element is None else "included",
        "resolved": resolved,
        "presented": presented,
        "decisions": decisions,
    }
