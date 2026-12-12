"""Resolve face materials and reconcile independent pygfx meshes."""

import numpy as np
import pygfx as gfx

from ._models import selection_rules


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


def _compile_rules(source, layers):
    direct, entities = selection_rules(source, layers)
    ids = sorted(entities)
    ranks = np.array([entities[key][0] for key in ids], dtype=np.intp)
    values = [entities[key][1] for key in ids]
    last_rank = int(ranks.max()) if len(ranks) else -1
    return (
        direct,
        entities,
        np.asarray(ids, dtype=np.intp),
        ranks,
        values,
        last_rank,
    )


def _element_rows(metadata, ids, ranks, floor):
    # Resolve each run once, expanding to faces only after the lookup.
    elements = metadata["element_ids"]
    offsets = np.minimum(np.searchsorted(ids, elements), len(ids) - 1)
    matches = (ids[offsets] == elements) & (ranks[offsets] > floor)
    return offsets, np.where(matches, ranks[offsets], -1)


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

    def _face_values(self, geometry, rules, fallback, appearance=False):
        direct, entities, ids, ranks, values, last_rank = rules
        source_rule = direct.get(None, (-1, fallback))
        rank, base_value = max(
            source_rule,
            direct.get(id(geometry), source_rule),
            key=lambda rule: rule[0],
        )
        metadata = getattr(geometry, "_rebimboca", None)
        use_appearance = appearance and rank < 0
        if metadata is None or (not use_appearance and rank >= last_rank):
            return [base_value], None

        choices = [base_value]
        by_identity = {id(base_value): 0}

        def slot(value):
            key = id(value)
            if key not in by_identity:
                by_identity[key] = len(choices)
                choices.append(value)
            return by_identity[key]

        # Compare element and style precedence only where they coexist.
        style_table = metadata["styles"]
        has_style_rules = use_appearance or (
            rank < last_rank
            and any(
                entities.get(step_id, (-1, None))[0] > rank
                for step_id, _ in style_table
            )
        )
        face_slots = None
        face_ranks = rank
        if has_style_rules:
            rows, inverse = np.unique(
                metadata["style_ids"], return_inverse=True
            )
            style_slots = []
            style_ranks = []
            for row in rows:
                priority, value = rank, base_value
                if row >= 0:
                    step_id, rgba = style_table[row]
                    override = entities.get(step_id)
                    if override and override[0] > rank:
                        priority, value = override
                    elif use_appearance:
                        value = self._appearance(rgba)
                style_slots.append(slot(value))
                style_ranks.append(priority)
            face_slots = np.asarray(style_slots)[inverse]
            face_ranks = np.asarray(style_ranks)[inverse]

        if rank < last_rank:
            offsets, row_ranks = _element_rows(metadata, ids, ranks, rank)
            if (row_ranks >= 0).any():
                widths = np.diff(metadata["face_offsets"])
                row_slots = np.zeros(len(offsets), dtype=np.intp)
                selected = row_ranks >= 0
                active, inverse = np.unique(
                    offsets[selected], return_inverse=True
                )
                row_slots[selected] = np.asarray(
                    [slot(values[i]) for i in active]
                )[inverse]
                element_slots = np.repeat(row_slots, widths)
                if face_slots is None:
                    face_slots = element_slots
                else:
                    wins = np.repeat(row_ranks, widths) > face_ranks
                    face_slots[wins] = element_slots[wins]

        if face_slots is None:
            return choices, None
        first = face_slots[0]
        if (face_slots == first).all():
            return [choices[first]], None
        return choices, face_slots

    def _groups(self, geometry, materials, visibility):
        values, slots = self._face_values(geometry, visibility, True)
        faces = None
        if slots is not None:
            faces = np.flatnonzero(np.asarray(values)[slots])
        if (faces is None and not values[0]) or (
            faces is not None and not len(faces)
        ):
            return

        values, slots = self._face_values(
            geometry, materials, self._default, appearance=True
        )
        if slots is None:
            yield faces, values[0]
            return

        selected = slots if faces is None else slots[faces]
        order = np.argsort(selected, kind="stable")
        boundaries = np.flatnonzero(np.diff(selected[order])) + 1
        for group in np.split(order, boundaries):
            yield (
                group if faces is None else faces[group],
                values[selected[group[0]]],
            )

    def sync(self, sources, layers, visible=()):
        """Resolve and reconcile a complete presentation."""
        layers = tuple(layers)
        visible = tuple(visible)
        desired = {}
        for source, geometries in sources:
            if not geometries:
                continue
            materials = _compile_rules(source, layers)
            visibility = _compile_rules(source, visible)
            for ordinal, base in enumerate(geometries):
                for faces, material in self._groups(
                    base, materials, visibility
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
        groups = {}
        for key, mesh in self.meshes.items():
            _, base, faces = self._regions[mesh]
            groups.setdefault(key[:2], []).append((mesh, base, faces))

        bounds = []
        seen = set()
        for parts in groups.values():
            mesh, base, faces = parts[0]
            if faces is None or sum(len(part[2]) for part in parts) == (
                base.indices.nitems
            ):
                # Initial meshes have identity transforms.
                if base.positions not in seen:
                    seen.add(base.positions)
                    bounds.append(mesh.get_world_bounding_box())
            else:
                for _, _, faces in parts:
                    points = base.positions.data[base.indices.data[faces]]
                    points = points.reshape(-1, 3)
                    bounds.append((points.min(axis=0), points.max(axis=0)))
        if not bounds:
            return None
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
            row = (
                np.searchsorted(
                    metadata["face_offsets"], base_face, side="right"
                )
                - 1
            )
            element_id = int(metadata["element_ids"][row])
            item_id = int(metadata["item_ids"][base_face])
            row = int(metadata["style_ids"][base_face])
            face_ids = metadata.get("face_ids")
            result.update(
                original_face=(
                    base_face if face_ids is None else int(face_ids[base_face])
                ),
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
