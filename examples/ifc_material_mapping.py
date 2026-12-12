"""Inspect IFC appearance and experiment with explicit style mappings.

In the Rebimboca shell, call make_studies(demo_model()) and show each
scene. The original wall has two differently styled triangles even
though both construction materials are associated with the same wall.
"""

import json
from argparse import ArgumentParser

import ifcopenshell
import pygfx as gfx
from ifcopenshell.api import context, geometry, material, root, style, unit
from ifcopenshell.util.element import (
    get_elements_by_material,
    get_elements_by_style,
)

import rebimboca as bim
from rebimboca._models import get_geometries


def demo_model():
    """Create a wall with two construction materials and two styles."""
    source = ifcopenshell.file(schema="IFC4")
    root.create_entity(source, ifc_class="IfcProject")
    unit.assign_unit(source)
    model = context.add_context(source, context_type="Model")
    body = context.add_context(
        source,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=model,
    )
    wall = root.create_entity(source, ifc_class="IfcWall")
    representation = geometry.add_mesh_representation(
        source,
        body,
        vertices=[
            [(0, 0, 0), (1, 0, 0), (1, 1, 0)],
            [(0, 0, 0), (1, 1, 0), (0, 1, 0)],
        ],
        faces=[[(0, 1, 2)], [(0, 1, 2)]],
    )
    geometry.assign_representation(source, wall, representation)
    constituents = material.add_material_set(source, name="Wall assembly")
    for name in ("Concrete", "Glass"):
        item = material.add_material(source, name=name)
        material.add_constituent(source, constituents, item)
    material.assign_material(
        source,
        products=[wall],
        type="IfcMaterialConstituentSet",
        material=constituents,
    )
    for item, (name, rgb) in zip(
        (*representation.Items, None),
        (
            ("Concreto", (0.6, 0.2, 0.3)),
            ("Vidro", (0.2, 0.5, 0.8)),
            ("Reserva", (0.5, 0.5, 0.5)),
        ),
        strict=True,
    ):
        surface = style.add_style(source, name=name)
        style.add_surface_style(
            source,
            style=surface,
            attributes={
                "SurfaceColour": dict(zip(("Red", "Green", "Blue"), rgb)),
                "Transparency": 0.0,
            },
        )
        if item is not None:
            style.assign_item_style(source, item=item, style=surface)
    return source


def _appearance_rows(source):
    # Read each distinct imported table once. No face scan is involved.
    tables = {
        id(table): table
        for mesh_geometry in get_geometries(source)
        if (table := mesh_geometry._rebimboca["styles"])
    }
    return tuple(
        dict.fromkeys(row for table in tables.values() for row in table)
    )


def inspect_surfaces(source):
    """Return imported styles and their native IFC associations."""
    rows = _appearance_rows(source)
    imported_ids = {step_id for step_id, _ in rows}
    return {
        "appearance_rows": [
            {
                "step_id": step_id,
                "name": source.by_id(step_id).Name
                if step_id is not None
                else None,
                "rgba": rgba,
            }
            for step_id, rgba in rows
        ],
        "unrepresented_styles": [
            {"step_id": entry.id(), "name": entry.Name}
            for entry in source.by_type("IfcSurfaceStyle")
            if entry.id() not in imported_ids
        ],
        "construction_material_elements": {
            f"{entry.Name} (#{entry.id()})": sorted(
                element.id()
                for element in get_elements_by_material(source, entry)
            )
            for entry in source.by_type("IfcMaterial")
        },
        "surface_style_elements": {
            f"{entry.Name} (#{entry.id()})": sorted(
                element.id()
                for element in get_elements_by_style(source, entry)
            )
            for entry in source.by_type("IfcSurfaceStyle")
            if entry.id() in imported_ids
        },
    }


def _surfaces_by_name(source):
    found = {}
    for step_id in dict.fromkeys(
        step_id for step_id, _ in _appearance_rows(source)
    ):
        if step_id is not None:
            entity = source.by_id(step_id)
            found.setdefault(entity.Name, []).append(entity)
    return found


def make_studies(source):
    """Build equivalent source views with three mapping approaches."""
    original = bim.Scene(source, title="Original appearance")
    direct = original.derive(title="Explicit IFC style")
    by_name = original.derive(title="External name lookup")
    classified = original.derive(
        style=bim.Style(), title="Classification and palette"
    )

    concrete = gfx.MeshPhongMaterial(color="#e7d3a9")
    glass = gfx.MeshPhongMaterial(color="#82b4d4", opacity=0.5)
    surfaces = _surfaces_by_name(source)

    # A. The caller picks one concrete IFC entity explicitly.
    if surfaces.get("Concreto"):
        direct.material[surfaces["Concreto"][0]] = concrete

    # B. Names and aliases belong to this script.
    names = ("Concrete", "Concreto", "Betao")
    found = [entity for name in names for entity in surfaces.get(name, ())]
    if found:
        by_name.material[found] = concrete

    # C. Reuse the same classifications with another palette later.
    classification = dict.fromkeys(names, "concrete") | {"Vidro": "glass"}
    palette = {"concrete": concrete, "glass": glass}
    for name, entities in surfaces.items():
        role = classification.get(name)
        if role in palette:
            classified.style.material[entities] = palette[role]

    # The local layer wins over the Style.
    if found:
        classified.material[found[0]] = gfx.MeshPhongMaterial(color="white")
    return original, direct, by_name, classified


def main():
    """Print the source's surface inventory."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("ifc", nargs="?")
    args = parser.parse_args()
    source = bim.open(args.ifc) if args.ifc else demo_model()
    print(json.dumps(inspect_surfaces(source), indent=2))


if __name__ == "__main__":
    main()
