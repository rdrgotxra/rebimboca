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
