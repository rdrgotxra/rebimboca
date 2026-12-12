"""Measure triangle accuracy before and after recentering in float64."""

import argparse
import json
from itertools import islice
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import numpy as np
from ifcopenshell.api import context, geometry, root, unit
from ifcopenshell.util.geolocation import (
    get_helmert_transformation_parameters,
    get_wcs,
    xyz2enh,
)
from ifcopenshell.util.shape import get_faces, get_shape_matrix, get_vertices
from ifcopenshell.util.unit import calculate_unit_scale


def tessellate(element, world):
    options = ifcopenshell.geom.settings()
    options.set("use-world-coords", world)
    options.set("weld-vertices", False)
    shape = ifcopenshell.geom.create_shape(options, element)
    return (
        get_vertices(shape.geometry),
        get_faces(shape.geometry),
        get_shape_matrix(shape),
    )


def count_zero_area(vertices, faces):
    triangles = vertices[faces]
    area2 = np.cross(
        triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    )
    return int(np.count_nonzero(np.all(area2 == 0, axis=1)))


def numeric_summary(vertices, faces, origin):
    absolute = vertices.astype(np.float32).astype(np.float64)
    shifted = (vertices - origin).astype(np.float32).astype(np.float64)
    restored = shifted + origin
    return {
        "vertices": len(vertices),
        "faces": len(faces),
        "min": vertices.min(axis=0).tolist(),
        "max": vertices.max(axis=0).tolist(),
        "float32_max_ulp": float(
            np.abs(np.spacing(vertices.astype(np.float32))).max()
        ),
        "float32_max_error": float(np.abs(absolute - vertices).max()),
        "relative_float32_max_error": float(np.abs(restored - vertices).max()),
        "zero_area_float64": count_zero_area(vertices, faces),
        "zero_area_absolute_float32": count_zero_area(absolute, faces),
        "zero_area_relative_float32": count_zero_area(restored, faces),
    }


def sample_part(element):
    local, local_faces, transform = tessellate(element, False)
    world, world_faces, _ = tessellate(element, True)
    same_order = len(local) == len(world) and np.array_equal(
        local_faces, world_faces
    )
    transform_error = None
    if same_order:
        placed = local @ transform[:3, :3].T + transform[:3, 3]
        transform_error = float(np.abs(placed - world).max())
    return (
        {
            "step_id": element.id(),
            "ifc_class": element.is_a(),
            "world_from_local": transform.tolist(),
            "placement_consistency_error_m": transform_error,
            "local": numeric_summary(local, local_faces, np.zeros(3)),
        },
        world,
        world_faces,
    )


def map_parameters(model):
    if model.schema == "IFC2X3":
        return []
    return [
        {
            "step_id": conversion.id(),
            "type": conversion.is_a(),
            "eastings": conversion.Eastings,
            "northings": conversion.Northings,
            "height": conversion.OrthogonalHeight,
            "scale": conversion.Scale,
            "crs_name": conversion.TargetCRS.Name,
        }
        for conversion in model.by_type("IfcMapConversion")
    ]


def investigate(model, elements):
    sample = []
    failures = []
    for element in elements:
        try:
            row, world, faces = sample_part(element)
        except (ValueError, RuntimeError) as exc:
            failures.append({"step_id": element.id(), "error": str(exc)})
        else:
            sample.append((row, world, faces))
    if not sample:
        raise RuntimeError("No triangulated objects in the precision sample")

    # One common origin for the entire sample retains distances between
    # elements. The map operation is a separate layer with other units.
    origin = np.stack([world.mean(axis=0) for _, world, _ in sample]).mean(
        axis=0
    )
    conversions = map_parameters(model)
    unit_scale = calculate_unit_scale(model)
    transform = (
        get_helmert_transformation_parameters(model)
        if len(conversions) == 1
        else None
    )
    if transform is not None:
        wcs = get_wcs(model)
        engineering_to_wcs = np.eye(4) if wcs is None else np.linalg.inv(wcs)

        def map_coordinates(world):
            xyz = (world / unit_scale) @ engineering_to_wcs[
                :3, :3
            ].T + engineering_to_wcs[:3, 3]
            return np.stack(xyz2enh(*xyz.T, *transform), axis=-1)

        map_origin = map_coordinates(origin[None, :])[0]
    parts = []
    for row, world, faces in sample:
        row["world_m"] = numeric_summary(world, faces, origin)
        if transform is not None:
            row["map_units"] = numeric_summary(
                map_coordinates(world), faces, map_origin
            )
        parts.append(row)
    return {
        "schema": model.schema_identifier,
        "metres_per_project_unit": unit_scale,
        "map_conversions": conversions,
        "mesh_origin_m": origin.tolist(),
        "sample": parts,
        "failed": failures,
    }


def synthetic():
    """Create a millimetre-scale triangle far from the origin."""
    model = ifcopenshell.file(schema="IFC4")
    root.create_entity(model, ifc_class="IfcProject")
    metre = unit.add_si_unit(model, unit_type="LENGTHUNIT")
    unit.assign_unit(model, units=[metre])
    base = context.add_context(model, context_type="Model")
    body = context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=base,
    )
    element = root.create_entity(model, ifc_class="IfcBuildingElementProxy")
    rep = geometry.add_mesh_representation(
        model,
        body,
        vertices=[[(0.0, 0.0, 0.0), (0.001, 0.0, 0.0), (0.0, 0.001, 0.0)]],
        faces=[[(0, 1, 2)]],
    )
    geometry.assign_representation(model, element, rep)
    placement = np.eye(4)
    placement[:3, 3] = [1e6, 2e6, 300.0]
    geometry.edit_object_placement(model, element, matrix=placement)
    return investigate(model, [element])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("viadotto", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    model = ifcopenshell.open(args.viadotto)
    selected = [
        element
        for name in ("IfcMechanicalFastener", "IfcPile", "IfcBeam")
        for element in islice(model.by_type(name), 2)
        if element.Representation
    ]
    result = {
        "synthetic": synthetic(),
        "viadotto_file": args.viadotto.name,
        "viadotto": investigate(model, selected),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
