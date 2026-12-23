"""Describe definitions and trace individual display decisions."""

from . import presets
from ._style import Restriction, _applicable
from ._view import View


def describe_style(item, depth=4, *, names=None, expand=False):
    """Expand anonymous sources and abbreviate named ones."""
    if item is None:
        return "None"
    if names and not expand and id(item) in names:
        return names[id(item)][0]
    if isinstance(item, Restriction):
        count = len(item.selection._result)
        noun = "element" if count == 1 else "elements"
        label = describe_style(item.style, depth - 1, names=names)
        return f"{label} @ {count} {noun}"
    if depth <= 0:
        return "..."
    values = [
        describe_style(source, depth - 1, names=names)
        for source in item.sources
    ]
    if item.name is not None:
        values.append(f"name={item.name!r}")
    values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    return f"{type(item).__name__}({', '.join(values)})"


def describe_view(view, *, names=None):
    """Summarize the definition without evaluating user queries."""
    name = f"name={view.name!r}, " if view.name is not None else ""
    selectable = view.selectable
    selectable_text = (
        "" if selectable is None else f"selectable={len(selectable)}, "
    )
    return (
        f"View({name}source={len(view._source._result)}, "
        f"exclude={len(view._exclude._result)}, {selectable_text}"
        f"style={describe_style(view.style, names=names)}, "
        f"overlay={describe_style(view.overlay, names=names)}, "
        f"open={bool(view._presentations)})"
    )


def listing(items, namespace):
    """Find current console aliases without inspecting frames."""
    names = {}
    if namespace:
        for key, value in tuple(namespace.items()):
            if not key.startswith("_"):
                names.setdefault(id(value), []).append(key)
    for key in presets.__all__:
        names.setdefault(id(getattr(presets, key)), [f"presets.{key}"])

    rows = []
    for item in items:
        label = " = ".join(names.get(id(item), ()))
        if isinstance(item, View):
            text = describe_view(item, names=names)
            files = item._files()
            models = sorted(names[id(m)][0] for m in files if id(m) in names)
            if models:
                text += f" [{', '.join(models)}]"
            count = len(item._presentations)
            noun = "presentation" if count == 1 else "presentations"
            text += (
                f" [{count} {noun}, {len(item.selection._result)} selected]"
            )
        else:
            # Anonymous blank layers appear in their view's summary.
            if not label and not item.name and item._is_empty():
                continue
            text = describe_style(item, names=names, expand=True)
        rows.append(f"{label} = {text}" if label else text)
    return "\n".join(rows) or "(empty)"


def explain(view, element):
    """Trace declarations by priority without invoking materials."""

    if element is not None and element not in view:
        reason = "excluded" if element in view.source else "outside"
        return {
            "content": reason,
            "resolved": {"visible": False},
            "presented": {},
            "decisions": {},
        }

    decisions = {}

    def collect(layer, root):
        if root is None:
            return
        for style, path in _applicable((root,), element):
            for key, value in style._declarations(element).items():
                decisions.setdefault(key, []).append(
                    {
                        "layer": layer,
                        "style": style,
                        "path": path,
                        "value": value,
                    }
                )

    resolved = view.resolve(element)
    feedback = view._feedback(element, resolved)
    for layer, style in reversed(feedback):
        collect(layer, style)
    for layer, style in reversed(view._named_layers()):
        collect(layer, style)
    presented = {
        key: choices[0]["value"] for key, choices in decisions.items()
    }
    return {
        "content": "view" if element is None else "included",
        "resolved": resolved,
        "presented": presented,
        "decisions": decisions,
    }
