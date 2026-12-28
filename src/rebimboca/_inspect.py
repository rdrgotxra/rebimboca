"""Describe definitions and trace individual display decisions."""

from . import _ifc
from ._definition import Restriction, _Definition, as_tuple, resolve, source_of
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
    values = [describe_style(source, depth - 1) for source in item._sources]
    if item.name is not None:
        values.append(f"name={item.name!r}")
    if isinstance(item, _Definition):
        values.extend(f"{k}={v!r}" for k, v in item.declared.items())
    return f"{type(item).__name__}({', '.join(values)})"


def describe_view(view):
    """Summarize the definition without evaluating user queries."""
    name = f"name={view.name!r}, " if view.name is not None else ""
    return (
        f"View({name}source={len(view._content)}, "
        f"layers={view.layers!r}, "
        f"open={bool(view._presentations)})"
    )


def _trace(
    layers, element, surface=None, *, view_only=False, material_scope=False
):
    """Resolve in application order and record paths by priority."""
    decisions = {}

    def record(index, path, node, values):
        for key, value in values.items():
            decisions.setdefault(key, []).append(
                {
                    "layer": layers[index][0],
                    "definition": node,
                    "style": node,
                    "path": path,
                    "value": value,
                }
            )

    resolved = resolve(
        [root for _, root in layers],
        element,
        surface=surface,
        material_scope=material_scope,
        view_only=view_only,
        trace=record,
    )
    return {"resolved": resolved, "decisions": decisions}


def _appearance(props, element, surface):
    rules = as_tuple(props.get("material"))
    report = _trace(
        [("material", rule) for rule in rules],
        element,
        surface,
        material_scope=True,
    )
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
    material = isinstance(source_of(item), Material)
    layer = "material" if material else "style"
    target = surface if material else None
    report = _trace(((layer, item),), element, target, material_scope=material)
    if not material:
        report["appearance"] = _appearance(
            report["resolved"], element, surface
        )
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

    resolved = view.resolve(element)
    layers = [
        ("default" if i == 0 else "style", item)
        for i, item in enumerate(view._layers())
    ]
    layers.extend(view._feedback(element, resolved))
    report = _trace(layers, element, view_only=element is None)
    presented = report["resolved"]
    return {
        "content": "view" if element is None else "included",
        "resolved": resolved,
        "presented": presented,
        "decisions": report["decisions"],
        "appearance": _appearance(presented, element, surface),
    }
