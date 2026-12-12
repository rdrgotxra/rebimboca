"""Explore independent visibility in two scenes with the same geometry.

In the Rebimboca shell, call make_scenes(), then show both scenes.
The close-up hides the box. Delete its visibility declaration to bring
the box back in the same color, without moving the fitted camera.
"""

import pygfx as gfx

import rebimboca as bim


def make_scenes():
    """Return an overview, a close-up and their shared box source."""
    box = gfx.box_geometry()
    sphere = gfx.sphere_geometry()
    sphere.positions.data[:, 0] += 2
    sphere.positions.update_full()

    overview = bim.Scene(box, sphere, title="Overview")
    overview.material[box] = gfx.MeshPhongMaterial(
        color="orange", pick_write=True
    )
    detail = overview.derive(title="Sphere only")
    detail.visible[box] = False
    return overview, detail, box
