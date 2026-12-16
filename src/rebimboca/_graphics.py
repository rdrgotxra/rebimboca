"""Build pygfx meshes from registered models and resolved styles."""

import numpy as np
import pygfx as gfx
from pygfx.utils import normals_from_vertices


def _rows(element_ids, rules):
    """Fold ordered (scope, effects) rules over every triangle."""
    visible = np.ones(len(element_ids), dtype=bool)
    opacity = np.ones(len(element_ids), dtype=np.float32)
    for scope, effects in rules:
        if not effects:
            continue
        if scope is None:
            mask = slice(None)
        else:
            mask = np.isin(element_ids, list(scope))
        if "visible" in effects:
            visible[mask] = effects["visible"]
        if "opacity" in effects:
            opacity[mask] = effects["opacity"]
    return visible, opacity


class Graphics:
    """Own one view's meshes, reconciled from models and styles."""

    def __init__(self):
        self.group = gfx.Group()
        self._meshes = {}
        self._bases = {}
        self._materials = {}

    def _base(self, model):
        key = id(model)
        entry = self._bases.get(key)
        if entry is not None and entry[0] is model:
            return entry[1]
        normals = model.normals
        if normals is None:
            normals = normals_from_vertices(model.positions, model.indices)
        geometry = gfx.Geometry(
            positions=model.positions,
            normals=normals,
            indices=model.indices,
        )
        self._bases[key] = (model, geometry)
        return geometry

    def _material(self, opacity):
        key = round(float(opacity), 6)
        material = self._materials.get(key)
        if material is None:
            material = gfx.MeshPhongMaterial(color="#cccccc", opacity=key)
            self._materials[key] = material
        return material

    def sync(self, models, rules):
        """Reconcile meshes for the given models and rules."""
        models = tuple(models)
        rules = tuple(rules)
        current = {id(model) for model in models}
        for key in tuple(self._bases):
            if key not in current:
                del self._bases[key]
        desired = {}
        for model in models:
            base = self._base(model)
            visible, opacity = _rows(model.element_ids, rules)
            for value in np.unique(opacity[visible]):
                faces = visible & (opacity == value)
                desired[(id(model), float(value))] = (
                    model,
                    base,
                    faces,
                    float(value),
                )
        removed = []
        for key in tuple(self._meshes):
            if key not in desired:
                mesh, _, _ = self._meshes.pop(key)
                removed.append(mesh)
        added = []
        for key, (model, base, faces, value) in desired.items():
            entry = self._meshes.get(key)
            if entry is not None and (
                entry[1] is model and np.array_equal(entry[2], faces)
            ):
                continue
            if entry is not None:
                removed.append(entry[0])
            geometry = gfx.Geometry(
                positions=base.positions,
                normals=base.normals,
                indices=model.indices[faces],
            )
            mesh = gfx.Mesh(geometry, self._material(value))
            self._meshes[key] = (mesh, model, faces)
            added.append(mesh)
        self.group.remove(*removed)
        self.group.add(*added)
        return bool(added or removed)

    def bounding_sphere(self):
        """Fit the camera to every model's positions."""
        bounds = [
            (model.positions.min(axis=0), model.positions.max(axis=0))
            for model, _ in self._bases.values()
            if len(model.positions)
        ]
        if not bounds:
            return None
        lower = np.min([low for low, _ in bounds], axis=0)
        upper = np.max([high for _, high in bounds], axis=0)
        center = (lower + upper) * 0.5
        radius = float(np.linalg.norm(upper - lower) * 0.5)
        return (*center, radius)
