"""Describe definitions and trace individual display decisions."""

from . import _ifc
from ._definition import Restriction, resolve_style, resolve_surface, source_of
from ._material import Material, appearance


def describe_style(item, depth=4):
    """Show declarations and limit the depth of nested sources."""
    if isinstance(item, Restriction):
        label = describe_style(item.source, depth - 1)
        for group in item.selections:
            count = len(group._snapshot())
            noun = "element" if count == 1 else "elements"
            label += f" @ {count} {noun}"
        return label
    if depth <= 0:
        return "..."
    values = [describe_style(source, depth - 1) for source in item.composition]
    if item.name is not None:
        values.append(f"name={item.name!r}")
    values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    return f"{type(item).__name__}({', '.join(values)})"


def describe_view(view):
    """Summarize the definition without evaluating user queries."""
    name = f"name={view.name!r}, " if view.name is not None else ""
    return (
        f"View({name}source={len(view._content)}, "
        f"style={view.style!r}, "
        f"open={bool(view._presentations)})"
    )


class _Trace:
    """Record every path, including shadowed declarations."""

    def __init__(self, layers):
        self.layers = layers
        self.decisions = {}
        self.applications = []

    def __call__(self, index, path, node, values):
        layer = self.layers[index][0]
        if values is None:
            self.applications.append(
                {"layer": layer, "path": path, "value": path[-1]}
            )
            return
        for key, value in values.items():
            self.decisions.setdefault(key, []).append(
                {
                    "layer": layer,
                    "definition": node,
                    "style": node,
                    "path": path,
                    "value": value,
                }
            )


def _trace(layers, element, surface, *, view_only=False):
    trace = _Trace(layers)
    settings, rules = resolve_style(
        [root for _, root in layers],
        element,
        view_only=view_only,
        trace=trace,
    )
    return {
        "resolved": settings,
        "decisions": trace.decisions,
        "materials": rules,
        "applications": trace.applications,
        "appearance": _appearance(rules, settings, element, surface),
    }


def _appearance(rules, props, element, surface):
    trace = _Trace([("material", rule) for rule in rules])
    resolved = resolve_surface(rules, element, surface, trace=trace)
    report = {"resolved": resolved, "decisions": trace.decisions}
    if _ifc.is_entity(surface) and surface.is_a("IfcSurfaceStyle"):
        original = _ifc.surface_appearance(surface)
        report["original"] = dict(
            zip(("color", "opacity"), original, strict=True)
        )
        report["effective"] = appearance(
            report["resolved"], props, original
        )._asdict()
    return report


def explain_definition(item, element, surface):
    if isinstance(source_of(item), Material):
        return _appearance((item,), {}, element, surface)
    return _trace((("style", item),), element, surface)


def explain(view, element, surface):
    """Trace declarations by priority without invoking materials."""
    if element is not None and element not in view:
        return {
            "content": "outside",
            "resolved": {"visible": False},
            "presented": {},
            "decisions": {},
        }

    resolved = view.resolve(element)
    layers = [
        ("default" if i == 0 else "style", item)
        for i, item in enumerate(view._layers())
    ]
    layers.extend(view._feedback(element, resolved))
    report = _trace(layers, element, surface, view_only=element is None)
    return {
        "content": "view" if element is None else "included",
        "resolved": resolved,
        "presented": report.pop("resolved"),
        **report,
    }
