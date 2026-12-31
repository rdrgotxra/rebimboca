"""Build small IFC models shared across test modules."""

import ifcopenshell as ifc
import numpy as np
from ifcopenshell.api import context, geometry, profile, root, style, unit
from ifcopenshell.util.element import copy_deep


def _wall(x):
    model = ifc.file(schema="IFC4")
    root.create_entity(model, ifc_class="IfcProject")
    unit.assign_unit(model, length={"is_metric": True, "raw": "MILLIMETERS"})
    scene = context.add_context(model, context_type="Model")
    body = context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=scene,
    )
    wall = root.create_entity(model, ifc_class="IfcWall")
    shape = geometry.add_wall_representation(
        model, context=body, length=2, thickness=0.2, height=3
    )
    geometry.assign_representation(model, product=wall, representation=shape)
    matrix = np.eye(4)
    matrix[:3, 3] = (x, -2, 1)
    geometry.edit_object_placement(model, product=wall, matrix=matrix)
    return model, wall


def _cylinder():
    model = ifc.file(schema="IFC4")
    root.create_entity(model, ifc_class="IfcProject")
    unit.assign_unit(model, length={"is_metric": True, "raw": "METERS"})
    scene = context.add_context(model, context_type="Model")
    body = context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=scene,
    )
    column = root.create_entity(model, ifc_class="IfcColumn")
    solid = profile.add_parameterized_profile(
        model, ifc_class="IfcCircleProfileDef"
    )
    solid.Radius = 0.5
    representation = geometry.add_profile_representation(
        model, context=body, profile=solid, depth=3
    )
    geometry.assign_representation(
        model, product=column, representation=representation
    )
    return model, column


def _paint(model, item, red):
    surface = style.add_style(model)
    style.add_surface_style(
        model,
        style=surface,
        ifc_class="IfcSurfaceStyleRendering",
        attributes={
            "SurfaceColour": {"Red": red, "Green": 0.0, "Blue": 1.0 - red},
            "Transparency": 0.2,
        },
    )
    style.assign_item_style(model, item=item, style=surface)
    return surface


def _two_parts():
    model, wall = _wall(0)
    body = wall.Representation.Representations[0]
    first = body.Items[0]
    second = copy_deep(model, first)
    second.Position.Location.Coordinates = (3000.0, 0.0, 0.0)
    body.Items = first, second
    return model, wall, _paint(model, first, 1.0), _paint(model, second, 0.0)
