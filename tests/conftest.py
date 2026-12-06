"""Fixtures shared by the tests.

The fixtures build IFC files in memory: fast, with no disk access and no
dependency on models outside the repository.
"""

import ifcopenshell
import pytest


@pytest.fixture
def ifc_file():
    """An empty IFC file."""
    return ifcopenshell.file(schema="IFC4")


@pytest.fixture
def other_ifc_file():
    """A second empty IFC file, independent from the first."""
    return ifcopenshell.file(schema="IFC4")


@pytest.fixture
def entity(ifc_file):
    """An IFC entity belonging to `ifc_file`."""
    return ifc_file.create_entity("IfcWall")
