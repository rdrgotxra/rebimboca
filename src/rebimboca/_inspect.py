"""Describe definitions and trace individual display decisions."""

from . import _ifc
from ._definition import Restriction, resolve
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

    def __call__(self, index, path, node, values):
        layer = self.layers[index][0]
        for key, value in values.items():
            self.decisions.setdefault(key, []).append(
                {
                    "layer": layer,
                    "definition": node,
                    "path": path,
                    "value": value,
                }
            )


def _trace(layers, element, surface, *, view_only=False):
    trace = _Trace(layers)
    settings = resolve(
        [root for _, root in layers],
        element,
        surface,
        view_only=view_only,
        trace=trace,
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
    source = item.source if isinstance(item, Restriction) else item
    layer = "material" if isinstance(source, Material) else "style"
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

    resolved = view.resolve(element, surface=surface)
    layers = [
        ("default" if i == 0 else "style", item)
        for i, item in enumerate(view._layers())
    ]
    layers.extend(view._feedback(element, resolved))
    global_view = element is None and surface is None
    report = _trace(layers, element, surface, view_only=global_view)
    return {
        "content": "view" if global_view else "included",
        "resolved": resolved,
        "presented": report.pop("resolved"),
        **report,
    }
