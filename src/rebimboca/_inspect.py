"""Describe definitions and trace individual display decisions."""

from . import presets
from ._style import _applicable
from ._view import View, _is_visible


def describe_style(item, depth=4, *, names=None, expand=False):
    """Expand anonymous sources and abbreviate named ones."""
    if item is None:
        return "None"
    if names and not expand and id(item) in names:
        return names[id(item)][0]
    if depth <= 0:
        return "..."
    values = [
        describe_style(source, depth - 1, names=names)
        for source in item.sources
    ]
    if item.name is not None:
        values.append(f"name={item.name!r}")
    values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    label = f"{type(item).__name__}({', '.join(values)})"
    if item.selection is None:
        return label
    if len(item.sources) == 1 and len(values) == 1:
        label = values[0]
    count = len(item.selection._result)
    noun = "element" if count == 1 else "elements"
    return f"{label} @ {count} {noun}"


def describe_view(view, *, names=None):
    """Summarize the definition without evaluating user queries."""
    name = f"name={view.name!r}, " if view.name is not None else ""
    return (
        f"View({name}source={len(view._source._result)}, "
        f"exclude={len(view._exclude._result)}, "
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
            files = set(item._geometry.files) | item._source._files
            models = sorted(names[id(m)][0] for m in files if id(m) in names)
            if models:
                text += f" [{', '.join(models)}]"
            count = len(item._presentations)
            noun = "presentation" if count == 1 else "presentations"
            text += (
                f" [{count} {noun}, {len(item.selection._result)} selected]"
            )
        else:
            # Show anonymous bindings in context instead of twice.
            binding = item.selection is not None and not item.declared
            if not label and not item.name and (binding or item._is_empty()):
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
            values = style._view if element is None else style._element
            for key, value in values.items():
                decisions.setdefault(key, []).append(
                    {
                        "layer": layer,
                        "style": style,
                        "path": path,
                        "value": value,
                    }
                )

    resolved = view.resolve(element)
    if (
        element is not None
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
        "content": "view" if element is None else "included",
        "resolved": resolved,
        "presented": presented,
        "decisions": decisions,
    }
