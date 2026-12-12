# Rebimboca

Rebimboca is a Python library and interactive shell for exploring IFC
models. IfcOpenShell owns the model data; Rebimboca manages scenes and
their presentation.

## Quick start

Run `poetry run rebimboca` to start the interactive shell with `bim`
already imported. In a notebook, use `import rebimboca as bim`.

```python
import pygfx as gfx

cylinder = gfx.cylinder_geometry()
style = bim.Style(background="#dce4e8")
building = bim.Scene(cylinder, style=style, title="Cylinder")
building.material[cylinder] = gfx.MeshPhongMaterial(color="gray")

detail = building.derive(title="Wireframe")
detail.background = "blue"
detail.material[cylinder] = gfx.MeshPhongMaterial(wireframe=True)
detail.show()
```

`bim.open()` returns an ordinary `ifcopenshell.file`. You can also pass
files opened directly with IfcOpenShell to `Scene`. A scene consults its
local settings, then its style, then repeats that lookup up the parent
chain. Inheritance is live: `del detail.background` restores the
inherited color. Models are inherited as a whole tuple, not merged.
Titles are local; when omitted, the shell can infer them from variable
names, with numbered `Untitled` labels as a fallback.

`bim.scenes` and `bim.models` are live, read-only collections. They list
registered objects without keeping them alive.

`scene.show()` opens or reuses a viewport without starting an event loop.
In a notebook, leave it as the last expression of a cell to display the
canvas. In a desktop script, call `rendercanvas.auto.loop.run()` after
preparing the viewports. Long synchronous operations block window events
until they return. An open viewport keeps its scene alive until closed.
Call `scene.close()` to close it without resetting the scene or camera.

Each scene draws its own meshes using the original `gfx.Geometry`
buffers. Background, model and material assignments update the open
viewport, including through inheritance. Materials are shared by
reference: after editing a material in place, reassign it to request a
new frame (for example, `building.material[cylinder] = material`).
Removing a model from `scene.models` does not remove its material
assignment. That assignment keeps the model alive and applies again if
it returns to the scene. Use `del scene.material[model]` to remove the
local assignment when it is no longer needed.

## Exploring IFC

```python
model = bim.open("architecture.ifc")
building = bim.Scene(model)
detail = building.derive()

styles = model.by_type("IfcSurfaceStyle")
if styles:
    detail.material[styles[0]] = gfx.MeshPhongMaterial(
        color="orange", pick_write=True
    )
detail.material[model.by_type("IfcWindow")] = gfx.MeshPhongMaterial(
    color="lightblue", wireframe=True, pick_write=True
)
building.show()
detail.show()
```

IFC is tessellated lazily, with shared native geometry and separate
meshes in each viewport. The default layout is one base geometry per
file. Unstyled faces use the viewport material. Imported appearances
currently cover uniform color and transparency. Opening elements are
used as cuts in host geometry. Textures and specialized IFC styles are
outside the current importer.

Materials may target a source, original surface style or IFC element.
The closest scene or style wins on each face. Within one layer, the
last assignment wins where selections overlap, even when a material
is reassigned unchanged. Use `del detail.material[key]` to remove a
local declaration.

Call `detail.pick((x, y))` with logical pixels measured from the
top-left of the canvas after a frame has been drawn. A hit includes the
original source, the face in the drawn mesh, the face in the base
geometry and the face in the source tessellation. IFC hits include
the element, item and style IDs, and the IFC entity when available.
Enable `pick_write=True` on user materials that should be pickable.
A repeated `show()` requests a new frame, including after mutating a
native material in place.

An IFC extraction is a snapshot of that source object. Reopen the IFC
after editing and saving it externally to obtain a new snapshot.
### Visibility

```python
roofs = model.by_type("IfcRoof")
detail.visible[roofs] = False
del detail.visible[roofs]
```

A source, base geometry, IFC element or IFC surface style can be
assigned `True` or `False`. The default presentation is visible.
The same layer and write-order rules as materials apply independently.
Deleting a local declaration restores the effective inherited value
or the visible default. Hidden faces are absent from picking and
retain their material declarations. An already fitted camera stays
in place. A scene opened with everything hidden fits when its first
drawable geometry appears.

`color`, `opacity` and `edge` do not affect rendering in this version.
See the [architecture guide](ARCHITECTURE.md),
[layout experiments](benchmarks/README.md) and
[consolidation measurements](benchmarks/consolidation.md).

## Documentation in code

- Write docstrings and comments in English. Wrap prose at 72 columns and
  keep Python code within 79 columns.
- Give each substantive module a short docstring describing its role.
  Document public classes, functions and methods. For classes, describe
  their responsibility and lifetime; for functions and methods, state
  the contract. Mention return values, side effects or constraints when
  they are not obvious. Start with a one-line summary.
- Document internal helpers only when callers need to know a contract
  that the signature does not convey. Do not annotate every private
  method, constructor or special method just for completeness.
- Use `#` comments next to the code to explain why a decision was made,
  especially for invariants, ordering and compatibility. Do not repeat
  what the code or a nearby docstring already says.
- In tests, let the test name describe the behavior. Add comments to
  explain non-obvious setup or regression details, not to restate the
  assertions or divide files into sections.
