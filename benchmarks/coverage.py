"""Compare aligned IFC walls under different coverage policies."""

import json

import numpy as np
import pygfx as gfx
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from tests.models import _wall


def walls():
    model, first = _wall(0)
    others = []
    for index in range(1, 12):
        wall = model.create_entity(
            "IfcWall",
            GlobalId=str(index).zfill(22),
            Representation=first.Representation,
        )
        matrix = np.eye(4)
        matrix[:3, 3] = (0, -2 + index * 0.5, 1)
        geometry.edit_object_placement(model, product=wall, matrix=matrix)
        others.append(wall)
    return model, others


def run():
    model, others = walls()
    view = bim.View(source=model, selection=bim.Selection())
    panel = view.present(RenderCanvas(size=(200, 200), pixel_ratio=1))
    view.style = bim.Style(environment=bim.Environment(background="black"))
    paper = bim.Style(material=bim.Material(color="white"))

    def sample(*styles, material=None, behavior=None):
        view.style = bim.Style(
            paper, *styles, material=material, behavior=behavior
        )
        image = np.asarray(panel.canvas.draw())
        return image[80:120, 80:120, :3].copy()

    results = {}
    try:
        panel._camera.show_object(
            panel._layout.group, view_dir=(0, 1, 0), up=(0, 0, 1)
        )
        modes = ("auto", "solid", "blend", "weighted_blend", "dither", "bayer")
        cases = {
            mode: bim.Style(material=bim.Material(blend=mode, opacity=0.25))
            for mode in modes
        }
        cases["opacity"] = bim.Style(material=bim.Material(opacity=0.25))
        cases["ghost"] = bim.presets.ghost
        for name, rule in cases.items():
            one = sample(
                rule, behavior=bim.presets.hidden.behavior[0] @ others
            )
            many = sample(rule)
            results[name] = {
                "one_rgb_mean": round(float(one.mean()), 2),
                "twelve_rgb_mean": round(float(many.mean()), 2),
                "equal_pixels": np.array_equal(one, many),
            }

        # Compare a shared screen mask with and without depth writes.
        # Exchange front and back colors while keeping coverage fixed.
        def masked(color, intrinsic, depth):
            return gfx.MeshBasicMaterial(
                color=color,
                opacity=min(intrinsic, 0.25),
                side="both",
                depth_write=depth,
                alpha_config={
                    "method": "stochastic",
                    "pattern": "bayer",
                    "seed": "screen",
                },
            )

        paper = bim.Style(behavior=bim.Behavior(selectable=False))
        first = next(iter(view.source - others))
        for depth in (False, True):
            red = masked("red", 0.1, depth)
            blue = masked("blue", 0.6, depth)
            samples = {}
            for label, front, back in (
                ("red_front", red, blue),
                ("blue_front", blue, red),
            ):
                # Test native depth policies separately.
                sample(
                    material=(
                        bim.Material(color="red") @ first,
                        bim.Material(color="blue") @ others,
                    ),
                )
                for mesh in panel._layout.group.children:
                    element, _ = panel._layout.pick(mesh, 0, 0)
                    mesh.style = bim.Style(
                        material=front if element == first else back
                    )
                image = np.asarray(panel.canvas.draw())[80:120, 80:120, :3]
                samples[label] = image.mean(axis=(0, 1)).tolist()
                for mesh in panel._layout.group.children:
                    mesh.render_order = 0 if mesh.material is front else 1
                reordered = np.asarray(panel.canvas.draw())[80:120, 80:120, :3]
                samples[label + "_front_drawn_first"] = reordered.mean(
                    axis=(0, 1)
                ).tolist()
            results[f"shared_depth_{depth}"] = samples
        # Keep geometry fixed and reverse only the mesh draw order.
        for mode in ("blend", "weighted_blend"):
            paper = bim.Style(material=bim.Material(opacity=0.4, blend=mode))
            sample(
                behavior=bim.presets.hidden.behavior[0] @ others[1:],
                material=(
                    bim.Material(color="red") @ first,
                    bim.Material(color="blue") @ others[0],
                ),
            )
            meshes = panel._layout.group.children
            assert len(meshes) == 2
            samples = {}
            for color in ("red", "blue"):
                for mesh in meshes:
                    mesh.render_order = int(
                        mesh.material.color != gfx.Color(color)
                    )
                pixels = np.asarray(panel.canvas.draw())[80:120, 80:120, :3]
                samples[color + "_first"] = pixels.mean(axis=(0, 1)).tolist()
            results["order_" + mode] = samples
        return {"pygfx": gfx.__version__, "results": results}
    finally:
        panel.close()


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
