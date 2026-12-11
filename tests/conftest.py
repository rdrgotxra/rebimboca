"""Build shared IFC fixtures in memory without external model files."""

import ifcopenshell
import pytest


@pytest.fixture
def ifc_file():
    """Return an empty IFC4 file."""
    return ifcopenshell.file(schema="IFC4")


@pytest.fixture
def other_ifc_file():
    """Return an independent IFC4 file for cross-model tests."""
    return ifcopenshell.file(schema="IFC4")


@pytest.fixture
def entity(ifc_file):
    """Return a wall belonging to `ifc_file`."""
    return ifc_file.create_entity("IfcWall")


@pytest.fixture
def styled_model(ifc_file):
    """Create two IFC elements with shared and distinct styles."""
    from ifcopenshell.api import context, geometry, root, style, unit

    root.create_entity(ifc_file, ifc_class="IfcProject")
    unit.assign_unit(ifc_file)
    model = context.add_context(ifc_file, context_type="Model")
    body = context.add_context(
        ifc_file,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=model,
    )
    red = style.add_style(ifc_file, name="Red")
    blue = style.add_style(ifc_file, name="Blue")
    for surface, rgb, transparency in (
        (red, (1.0, 0.0, 0.0), 0.0),
        (blue, (0.0, 0.0, 1.0), 0.4),
    ):
        style.add_surface_style(
            ifc_file,
            style=surface,
            attributes={
                "SurfaceColour": dict(zip(("Red", "Green", "Blue"), rgb)),
                "Transparency": transparency,
            },
        )

    parts = (
        ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0)),
        ((1.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 1.0, 0.0)),
        ((2.0, 0.0, 0.0), (3.0, 0.0, 0.0), (3.0, 1.0, 0.0)),
    )
    elements = []
    for vertices, styles in ((parts, [red, blue]), (parts[:1], [blue])):
        wall = root.create_entity(ifc_file, ifc_class="IfcWall")
        rep = geometry.add_mesh_representation(
            ifc_file,
            body,
            vertices=list(vertices),
            faces=[[(0, 1, 2)]] * len(vertices),
        )
        geometry.assign_representation(ifc_file, wall, rep)
        for item, surface in zip(rep.Items, styles):
            style.assign_item_style(ifc_file, item=item, style=surface)
        elements.append(wall)
    return ifc_file, elements, (red, blue)
