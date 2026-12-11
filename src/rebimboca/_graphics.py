"""Resolve face materials and reconcile independent pygfx meshes."""

import numpy as np
import pygfx as gfx

from ._models import material_rules


def _face_attributes(geometry, material):
    mode = getattr(material, "color_mode", None)
    if mode == "face" and hasattr(geometry, "colors"):
        return ("colors",)
    if mode == "face_map" and material.map is not None:
        channel = material.map.uv_channel
        return (f"texcoords{channel}" if channel else "texcoords",)
    return ()


def _subset(geometry, faces, face_attributes):
    # Keep the vertex domain intact. Face attributes must follow the
    # same selection as the triangle index buffer.
    attributes = {
        name: value
        for name, value in geometry.items()
        if isinstance(value, (gfx.Buffer, gfx.Texture))
    }
    for name in face_attributes:
        attributes[name] = attributes[name].data[faces]
    attributes["indices"] = geometry.indices.data[faces]
    return gfx.Geometry(**attributes)


def _apply_element_rules(region_ids, rules, ranks, slots, material_slot):
    ids, rule_ranks, rule_materials = rules
    offsets = np.searchsorted(ids, region_ids)
    safe_offsets = np.minimum(offsets, len(ids) - 1)
    region_ranks = rule_ranks[safe_offsets]
    selection = (ids[safe_offsets] == region_ids) & (region_ranks > ranks)
    if selection.any():
        active, inverse = np.unique(
            safe_offsets[selection], return_inverse=True
        )
        choices = [material_slot(rule_materials[i]) for i in active]
        slots[selection] = np.asarray(choices)[inverse]


class Graphics:
    """Own a view’s meshes, original appearances and picking data."""

    def __init__(self):
        self.group = gfx.Group()
        self.meshes = {}
        self._regions = {}
        self._default = gfx.MeshPhongMaterial(color="#cccccc", pick_write=True)
        self._appearances = {}

    def _appearance(self, rgba):
        material = self._appearances.get(rgba)
        if material is None:
            material = gfx.MeshPhongMaterial(color=rgba, pick_write=True)
            self._appearances[rgba] = material
        return material

    def _groups(self, geometry, rules, elements, styles):
        source_rule = rules.get(None, (-1, self._default))
        rank, material = max(
            source_rule,
            rules.get(id(geometry), source_rule),
            key=lambda rule: rule[0],
        )
        metadata = getattr(geometry, "_rebimboca", None)
        if metadata is None:
            yield None, material
            return

        materials = []
        material_slots = {}

        def material_slot(material):
            key = id(material)
            if key not in material_slots:
                material_slots[key] = len(materials)
                materials.append(material)
            return material_slots[key]

        style_ids = metadata["style_ids"]
        style_table = metadata["styles"]
        style_rows, inverse = np.unique(style_ids, return_inverse=True)
        style_ranks = []
        style_slots = []
        for row in style_rows:
            candidate = (rank, material)
            if row >= 0:
                step_id, rgba = style_table[row]
                override = styles.get(step_id)
                if override and override[0] > rank:
                    candidate = override
                elif rank == -1:
                    candidate = (-1, self._appearance(rgba))
            style_ranks.append(candidate[0])
            style_slots.append(material_slot(candidate[1]))

        if len(materials) == 1 and not elements:
            yield None, materials[0]
            return

        slots = np.asarray(style_slots)[inverse]
        if elements:
            _apply_element_rules(
                metadata["element_ids"],
                elements,
                np.asarray(style_ranks)[inverse],
                slots,
                material_slot,
            )
        active = np.unique(slots)
        if len(active) == 1:
            yield None, materials[active[0]]
            return

        order = np.argsort(slots, kind="stable")
        boundaries = np.flatnonzero(np.diff(slots[order])) + 1
        for faces in np.split(order, boundaries):
            yield faces, materials[slots[faces[0]]]

    def sync(self, sources, layers):
        """Resolve and reconcile a complete presentation."""
        layers = tuple(layers)
        desired = {}
        for source, geometries in sources:
            if not geometries:
                continue
            rules, elements, styles = material_rules(source, layers)
            if elements:
                ids = sorted(elements)
                ranks, materials = zip(*(elements[key] for key in ids))
                elements = np.asarray(ids), np.asarray(ranks), materials
            for ordinal, base in enumerate(geometries):
                for faces, material in self._groups(
                    base, rules, elements, styles
                ):
                    first_face = None if faces is None else int(faces[0])
                    attributes = (
                        ()
                        if faces is None
                        else _face_attributes(base, material)
                    )
                    key = (id(source), ordinal, first_face, attributes)
                    desired[key] = (source, base, faces, material)

        updates = []
        regions = {}
        meshes = {}
        for key, (source, base, faces, material) in desired.items():
            mesh = self.meshes.get(key)
            _, old_base, old_faces = self._regions.get(mesh, (None,) * 3)
            if (
                mesh is None
                or old_base is not base
                or not np.array_equal(old_faces, faces)
            ):
                geometry = (
                    base if faces is None else _subset(base, faces, key[-1])
                )
                mesh = gfx.Mesh(geometry, material)
            elif mesh.material is not material:
                updates.append((mesh, material))
            meshes[key] = mesh
            regions[mesh] = source, base, faces

        # Prepare all new meshes before changing the graph.
        added = regions.keys() - self._regions.keys()
        removed = self._regions.keys() - regions.keys()
        self.group.remove(*removed)
        self.group.add(*(mesh for mesh in meshes.values() if mesh in added))
        for mesh, material in updates:
            mesh.material = material
        self.meshes = meshes
        self._regions = regions
        return bool(added or removed or updates)

    def bounding_sphere(self):
        """Fit to distinct position buffers in the initial view."""
        bounds = []
        seen = set()
        for mesh in self.meshes.values():
            # The meshes are created with identity transforms.
            positions = mesh.geometry.positions
            if positions not in seen:
                seen.add(positions)
                bounds.append(mesh.get_world_bounding_box())
        lower, upper = np.stack(bounds).transpose(1, 0, 2)
        lower = lower.min(axis=0)
        upper = upper.max(axis=0)
        return (*((lower + upper) * 0.5), np.linalg.norm(upper - lower) * 0.5)

    def pick_info(self, info):
        """Resolve a picked mesh face back to its original source."""
        region = self._regions.get(info.get("world_object"))
        face = info.get("face_index")
        if region is None or face is None:
            return None
        source, geometry, faces = region
        size = geometry.indices.nitems if faces is None else len(faces)
        if not 0 <= face < size:
            return None
        base_face = face if faces is None else int(faces[face])
        result = dict(
            info,
            source=source,
            geometry=geometry,
            geometry_face=base_face,
            original_face=base_face,
        )
        metadata = getattr(geometry, "_rebimboca", None)
        if metadata is not None:
            element_id = int(metadata["element_ids"][base_face])
            item_id = int(metadata["item_ids"][base_face])
            row = int(metadata["style_ids"][base_face])
            result.update(
                original_face=int(metadata["face_ids"][base_face]),
                element_id=element_id,
                item_id=item_id,
                style_id=metadata["styles"][row][0] if row >= 0 else None,
            )
            if hasattr(source, "by_id"):
                try:
                    result["entity"] = source.by_id(element_id)
                except RuntimeError:
                    # The IFC may have changed since this tessellation.
                    result["entity"] = None
        return result
