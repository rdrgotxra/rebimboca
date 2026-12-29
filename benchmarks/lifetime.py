"""Measure shared tessellation across offscreen presentations."""

import argparse
import hashlib
import json
from time import perf_counter
from unittest.mock import patch

import ifcopenshell as ifc
import numpy as np
from ifcopenshell.api import context, geometry, root, unit
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _ifc, _viewport
from rebimboca._meshes import by_material


def building(count):
    """Place copies of one IFC wall body on a regular grid."""
    model = ifc.file(schema="IFC4")
    root.create_entity(model, ifc_class="IfcProject")
    unit.assign_unit(model)
    scene = context.add_context(model, context_type="Model")
    body = context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=scene,
    )
    shape = geometry.add_wall_representation(
        model, context=body, length=2, thickness=0.2, height=3
    )
    for i in range(count):
        wall = root.create_entity(model, ifc_class="IfcWall")
        geometry.assign_representation(
            model, product=wall, representation=shape
        )
        matrix = np.eye(4)
        matrix[:2, 3] = (3 * (i % 20), 2 * (i // 20))
        geometry.edit_object_placement(model, product=wall, matrix=matrix)
    return model


def measure(model):
    """Time operations through pixel readback, excluding file I/O."""
    times = {}
    frames = {}
    calls = []
    next_operation = None
    original = _ifc.triangulate

    def timed(name, operation):
        nonlocal next_operation
        next_operation = name
        start = perf_counter()
        value = operation()
        times[name] = round(1000 * (perf_counter() - start), 2)
        if isinstance(value, np.ndarray):
            frames[name] = hashlib.sha256(value.tobytes()).hexdigest()[:16]
        return value

    def triangulate(model, elements, **kwargs):
        start = perf_counter()
        shapes = original(model, elements, **kwargs)
        items = [o for parts in shapes.values() for o in parts.values()]
        calls.append(
            {
                "operation": next_operation,
                "ms": round(1000 * (perf_counter() - start), 2),
                "shapes": len(shapes),
                "bytes": sum(
                    g.positions.nbytes + g.indices.nbytes
                    for g in {o.geometry for o in items}
                )
                + sum(
                    m.nbytes
                    for m in {
                        id(o.transform): o.transform for o in items
                    }.values()
                ),
            }
        )
        return shapes

    def draw(view):
        view.show()
        return np.asarray(_viewport._windows[view]._canvas.draw())

    with (
        patch.object(_viewport, "by_surface", by_material),
        patch.object(_ifc, "triangulate", triangulate),
        patch.object(_viewport, "RenderCanvas", RenderCanvas),
        patch.object(_viewport.loop, "run", lambda: None),
    ):
        a = timed("create", lambda: bim.View(source=model))
        base = bim.Material(color="white", opacity=1)
        a.style = bim.Style(base)
        b = bim.View()
        try:
            timed("first", lambda: draw(a))
            port = _viewport._windows[a]
            adapter = port._renderer.device.adapter.info["device"]
            assert port._layout.key is by_material
            assert len(port._layout.group.children) == 1
            timed("assign", lambda: setattr(b, "source", model))
            b.material = base
            timed("second", lambda: draw(b))
            subset = sorted(a.source, key=lambda e: e.id())[::10]

            def ghost():
                a.style = bim.Style(base, bim.presets.ghost @ subset)
                image = np.asarray(_viewport._windows[a]._canvas.draw())
                a.style = bim.Style(base)
                return image

            timed("ghost", ghost)
            del port
            a.close()
            b.close()
            timed("reopen", lambda: draw(a))
            a.close()
            timed("render1", a.render)
            timed("render2", a.render)
            timed("update_closed", lambda: bim.update(model))
            timed("after_update", lambda: draw(a))
        finally:
            a.close()
            b.close()
    return {
        "adapter": adapter,
        "products": len(a.source),
        "ms": times,
        "frames": frames,
        "tessellation": calls,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file")
    parser.add_argument("--walls", type=int, default=400)
    args = parser.parse_args()
    model = ifc.open(args.file) if args.file else building(args.walls)
    print(json.dumps(measure(model)))
