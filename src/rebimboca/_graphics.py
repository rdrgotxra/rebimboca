"""Build independent meshes from shared pygfx geometries."""

import pygfx as gfx


class Graphics:
    """Reconcile one scene's meshes without copying their geometry."""

    def __init__(self):
        self.group = gfx.Group()
        self.meshes = {}
        self._default = gfx.MeshPhongMaterial(color="#cccccc")

    def sync(self, materials):
        """Apply resolved materials and report changes."""
        changed = False
        for geometry in self.meshes.keys() - materials.keys():
            self.group.remove(self.meshes.pop(geometry))
            changed = True

        for geometry, material in materials.items():
            material = self._default if material is None else material
            mesh = self.meshes.get(geometry)
            if mesh is None:
                mesh = gfx.Mesh(geometry, material)
                self.meshes[geometry] = mesh
                self.group.add(mesh)
                changed = True
            elif mesh.material is not material:
                mesh.material = material
                changed = True

        return changed
