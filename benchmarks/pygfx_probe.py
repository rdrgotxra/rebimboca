"""Exercise split face picking, overlays and redraw without an IFC."""

import json
from unittest.mock import patch

import numpy as np
import pygfx as gfx
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _viewport


def probe_faces():
    canvas = RenderCanvas(size=(160, 100))
    try:
        renderer = gfx.WgpuRenderer(canvas)
        scene = gfx.Scene()
        base = gfx.Geometry(
            positions=[[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]],
            indices=[[0, 1, 2], [0, 2, 3]],
        )
        parts = [
            gfx.Geometry(
                positions=base.positions,
                indices=base.indices.data[[face]],
                source_face=np.array([face], dtype=np.uint32),
            )
            for face in (1, 0)
        ]
        material = gfx.MeshBasicMaterial(color="cyan", pick_write=True)
        meshes = [gfx.Mesh(part, material) for part in parts]
        scene.add(*meshes)
        camera = gfx.OrthographicCamera(3.2, 2)
        camera.local.z = 3
        canvas.request_draw(lambda: renderer.render(scene, camera))
        original = canvas.draw().copy()
        pixels = [(55, 25), (105, 75)]
        hits = [renderer.get_pick_info(pixel) for pixel in pixels]
        original_faces = [
            int(
                hit["world_object"].geometry.source_face.data[
                    hit["face_index"]
                ]
            )
            for hit in hits
        ]
        overlay = gfx.Mesh(
            parts[0],
            gfx.MeshBasicMaterial(
                color="magenta",
                pick_write=False,
                depth_compare="<=",
                depth_write=False,
            ),
        )
        overlay.render_order = 1
        scene.add(overlay)
        highlighted = canvas.draw().copy()
        material.color = "yellow"
        recolored = canvas.draw().copy()
        overlay_preserves_pick = (
            renderer.get_pick_info(pixels[0])["world_object"] is meshes[0]
        )
        color_geometry = gfx.Geometry(
            positions=base.positions,
            indices=base.indices,
            colors=np.array([[1, 0, 0, 1], [0, 1, 0, 1]], np.float32),
        )
        scene.remove(*meshes, overlay)
        scene.add(
            gfx.Mesh(color_geometry, gfx.MeshBasicMaterial(color_mode="face"))
        )
        face_colors = canvas.draw()
        return {
            "shared_positions": all(
                part.positions is base.positions for part in parts
            ),
            "local_faces": [hit["face_index"] for hit in hits],
            "original_faces": original_faces,
            "overlay_changed_pixels": int(
                np.count_nonzero(np.any(original != highlighted, axis=-1))
            ),
            "overlay_keeps_pick_target": overlay_preserves_pick,
            "recolored_pixel": recolored[75, 105].tolist(),
            "face_color_meshes": len(scene.children),
            "face_color_pixels": [
                face_colors[y, x].tolist() for x, y in pixels
            ],
            "original_material_color": list(material.color),
        }
    finally:
        canvas.close()


def probe_show():
    class CountingCanvas(RenderCanvas):
        draw_requests = 0

        def request_draw(self, *args, **kwargs):
            self.draw_requests += 1
            return super().request_draw(*args, **kwargs)

    geometry = gfx.box_geometry()
    base = bim.Scene(geometry)
    derived = base.derive()
    material = gfx.MeshBasicMaterial(color="cyan")
    base.material[geometry] = material
    with patch.object(_viewport, "RenderCanvas", CountingCanvas):
        try:
            base.show()
            derived.show()
            first, second = (s._viewport for s in (base, derived))
            mesh_a, mesh_b = (
                next(iter(vp._graphics.meshes.values()))
                for vp in (first, second)
            )
            first._canvas.draw()
            buffer = mesh_a.geometry.positions._wgpu_object
            second._canvas.draw()
            before = first._canvas.draw_requests
            material.color = "yellow"
            base.show()
            return {
                "independent_meshes": mesh_a is not mesh_b,
                "shared_geometry": mesh_a.geometry is mesh_b.geometry,
                "shared_material": mesh_a.material is mesh_b.material,
                "shared_wgpu_device": (
                    first._renderer.device is second._renderer.device
                ),
                "same_position_allocation": (
                    buffer is not None
                    and buffer is mesh_b.geometry.positions._wgpu_object
                ),
                "show_requested_draw_after_mutation": (
                    first._canvas.draw_requests > before
                ),
            }
        finally:
            base.close()
            derived.close()


if __name__ == "__main__":
    print(json.dumps({"faces": probe_faces(), "show": probe_show()}, indent=2))
