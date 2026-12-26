"""Describe definitions and trace individual display decisions."""

from ._definition import Restriction, applicable, resolve, source_of
from ._material import Material, split


def describe_style(item, depth=4):
    """Show declarations and limit the depth of nested sources."""
    if isinstance(item, Restriction):
        label = describe_style(item.source, depth - 1)
        for group in (item.selection, *item.additional):
            count = len(group._snapshot())
            noun = "element" if count == 1 else "elements"
            label += f" @ {count} {noun}"
        return label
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


def _trace(layers, element, surface=None, *, view=False):
    """Keep competing paths in descending priority order."""
    decisions = {}
    for layer, root in layers:
        for node, path in applicable((root,), element, surface, paths=True):
            if view and element is None:
                values = node._view
            elif element is None and surface is None:
                values = node.declared
            else:
                values = node._element
            for key, value in values.items():
                decisions.setdefault(key, []).append(
                    {
                        "layer": layer,
                        "definition": node,
                        "style": node,
                        "path": path,
                        "value": value,
                    }
                )
    return decisions


def _appearance(props, element, surface):
    """Inspect declarative finishes without calling interpreters."""
    fallback, rules = split(props.get("material"))
    return {
        "resolved": resolve(rules, element, surface=surface),
        "decisions": _trace(
            (("material", rule) for rule in reversed(rules)), element, surface
        ),
        "fallback": fallback,
    }


def explain_definition(item, element, surface):
    material = isinstance(source_of(item), Material)
    layer = "material" if material else "style"
    target = surface if material else None
    props = resolve((item,), element, surface=target)
    report = {
        "resolved": props,
        "decisions": _trace(((layer, item),), element, target),
    }
    if not material:
        report["appearance"] = _appearance(props, element, surface)
    return report


def explain(view, element, surface):
    """Trace declarations by priority without invoking materials."""
    if element is not None and element not in view:
        return {
            "content": "outside",
            "resolved": {"visible": False},
            "presented": {},
            "decisions": {},
        }

    resolved, layers = view._decision_layers(element)
    presented = resolve(
        [root for _, root in reversed(layers)],
        element,
        view_only=element is None,
    )
    return {
        "content": "view" if element is None else "included",
        "resolved": resolved,
        "presented": presented,
        "decisions": _trace(layers, element, view=True),
        "appearance": _appearance(presented, element, surface),
    }
