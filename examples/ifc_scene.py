"""Prepare two representations of the same IFC file in the shell.

In the Rebimboca shell, call make_scenes(path) and then show each scene.
The derived scene uses an orange wireframe for walls. After the first
frame, pick((x, y)) returns the IFC entity at a logical canvas pixel.
"""

import pygfx as gfx

import rebimboca as bim


def make_scenes(path):
    """Return an original IFC view and a derived wall study."""
    source = bim.open(path)
    building = bim.Scene(source, title="Original IFC styles")
    study = building.derive(title="Wall study")
    study.material[source.by_type("IfcWall")] = gfx.MeshPhongMaterial(
        color="#dc732f", wireframe=True, pick_write=True
    )
    return building, study


def show_in_octarine(path):
    """Preview the aggregate using an installed Octarine."""
    from octarine import Viewer

    from rebimboca._ifc_importer import convert

    viewer = Viewer()
    for geometry in convert(bim.open(path)):
        viewer.add(geometry)
    return viewer
