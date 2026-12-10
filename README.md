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

**Current scope:** render native pygfx geometry with CPU-backed float32
positions and 32-bit triangle indices. IFC files are accepted and
registered, but showing a scene containing one raises
`NotImplementedError` until the IFC importer exists. A representation
failure does not undo the declaration or stop other scenes from
refreshing. If several scenes fail, their errors are reported together.
`color`, `opacity`, `visible` and `edge` do not affect rendering in this
version; configure appearance through pygfx materials.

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
