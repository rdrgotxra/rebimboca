"""Check CPU tessellation with small in-memory IFC files."""

from types import SimpleNamespace

import ifcopenshell as ifc
import numpy as np
import pytest
from ifcopenshell.api import context, geometry, root, unit

from rebimboca._ifc import (
    is_entity,
    is_model,
    products,
    surface_appearance,
    triangulate,
)


@pytest.mark.parametrize(("transparency", "alpha"), [(-0.2, 1.0), (1.5, 0.0)])
def test_surface_appearance_skips_incomplete_shading_and_clamps_opacity(
    transparency, alpha
):
    surface = SimpleNamespace(Styles=None)
    assert surface_appearance(surface) == ("#c1c9d2", 1.0)
    missing = SimpleNamespace(is_a=lambda name: True, SurfaceColour=None)
    surface.Styles = (missing,)
    assert surface_appearance(surface) == ("#c1c9d2", 1.0)
    shading = SimpleNamespace(
        is_a=lambda name: True,
        SurfaceColour=SimpleNamespace(Red=0.2, Green=0.4, Blue=0.6),
        Transparency=transparency,
    )
    surface.Styles = (missing, shading)
    assert surface_appearance(surface) == ((0.2, 0.4, 0.6), alpha)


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


def test_products_skip_volumes_and_empty_products():
    model, wall = _wall(1)
    assert is_model(model) and not is_entity(model)
    assert is_entity(wall) and not is_model(wall)
    model.create_entity("IfcWall")
    for name in ("IfcSpace", "IfcOpeningElement"):
        model.create_entity(name, Representation=wall.Representation)
    assert set(products(model)) == {wall}


def test_products_skip_linework_but_keep_a_mixed_representation():
    model, wall = _wall(1)
    line = model.create_entity(
        "IfcShapeRepresentation", RepresentationType="GeometricCurveSet"
    )
    shape = model.create_entity(
        "IfcProductDefinitionShape", Representations=(line,)
    )
    grid = model.create_entity("IfcGrid", Representation=shape)
    assert set(products(model)) == {wall}
    shape.Representations += wall.Representation.Representations
    assert set(products(model)) == {wall, grid}


def test_triangulate_ignores_abstract_keys_and_missing_geometry():
    model = ifc.file(schema="IFC4")
    empty = model.create_entity("IfcWall")
    project = model.create_entity("IfcProject")
    assert triangulate(model, ["wall", None, project, empty]) == {}


def test_incomplete_products_do_not_reach_the_iterator(monkeypatch):
    from ifcopenshell import geom

    def unexpected_iterator(*args, **kwargs):
        raise AssertionError("Invalid input may stall the native iterator")

    monkeypatch.setattr(geom, "iterator", unexpected_iterator)
    model, wall = _wall(1)
    invalid = model.create_entity(
        "IfcWall", Representation=wall.Representation
    )
    empty = model.create_entity(
        "IfcWall",
        GlobalId=ifc.guid.new(),
        Representation=model.create_entity("IfcProductDefinitionShape"),
    )
    assert empty not in products(model)
    assert triangulate(model, [invalid, empty]) == {}


def test_local_buffers_reconstruct_world_metres_and_step_ids_are_file_local():
    first, a = _wall(4)
    second, b = _wall(9)
    assert a.id() == b.id()
    with pytest.raises(ValueError, match="one IFC"):
        triangulate(first, [a, b])
    original = first.to_string(), second.to_string()
    meshes = triangulate(first, iter([a, "wall", a])) | triangulate(
        second, [b]
    )
    assert (first.to_string(), second.to_string()) == original
    assert set(meshes) == {a, b}
    for wall, x in ((a, 4), (b, 9)):
        item = meshes[wall][None]
        positions, indices = item.positions(), item.geometry.indices
        assert item.geometry.positions.dtype == np.float32
        assert item.transform.dtype == np.float64
        assert positions.dtype == np.float64
        assert indices.dtype == np.uint32
        assert positions.shape[1] == 3
        assert indices.shape == (12, 3)
        assert indices.max() < len(positions)
        np.testing.assert_allclose(positions.min(axis=0), [x, -2, 1])
        np.testing.assert_allclose(positions.max(axis=0), [x + 2, -1.8, 4])


def test_world_positions_keep_wall_thickness_at_large_coordinates():
    model, wall = _wall(0)
    matrix = np.eye(4)
    matrix[:3, 3] = (282270.275, 9114184.123, 8.62)
    geometry.edit_object_placement(model, product=wall, matrix=matrix)
    points = triangulate(model, [wall])[wall][None].positions()
    np.testing.assert_allclose(
        points.min(axis=0), matrix[:3, 3], rtol=0, atol=1e-7
    )
    np.testing.assert_allclose(
        np.ptp(points, axis=0), [2, 0.2, 3], rtol=0, atol=1e-7
    )


def test_far_offset_inside_representation_is_removed_before_float32():
    model, wall = _wall(0)
    solid = wall.Representation.Representations[0].Items[0]
    solid.Position = model.createIfcAxis2Placement3D(
        model.createIfcCartesianPoint((0.0, 9114184123.0, 0.0))
    )
    item = triangulate(model, [wall])[wall][None]
    assert np.abs(item.geometry.positions).max() <= 1.5
    np.testing.assert_allclose(
        item.positions()[:, 1].min(), 9114182.123, rtol=0, atol=1e-7
    )
    np.testing.assert_allclose(np.ptp(item.positions()[:, 1]), 0.2)
