"""Compare smooth, flat and wireframe shading on one shared cylinder.

In `poetry run rebimboca`:
    >>> from examples.materials import smooth, flat, wire
    >>> smooth.show()
    >>> flat.show()
    >>> wire.show()
"""

import pygfx as gfx

import rebimboca as bim

cylinder = gfx.cylinder_geometry(radial_segments=16)
smooth = bim.Scene(cylinder, title="Smooth")
smooth.material[cylinder] = gfx.MeshPhongMaterial(color="gray")
flat = smooth.derive(title="Flat")
flat.material[cylinder] = gfx.MeshPhongMaterial(
    color="gray", flat_shading=True
)
wire = smooth.derive(title="Wireframe")
wire.material[cylinder] = gfx.MeshPhongMaterial(color="gray", wireframe=True)
