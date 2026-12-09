"""Integration with real IfcOpenShell objects.

These tests verify that entities and IFC files work as individual keys —
and that files are *Iterable* but not *Iterator*, which is what supports
the choice of `_GROUPS`.
"""

import subprocess
import sys
from textwrap import dedent

import ifcopenshell
import pytest

import rebimboca as bim


def test_import_and_empty_models_do_not_load_ifcopenshell():
    script = dedent("""\
        import sys
        import rebimboca as bim

        assert "ifcopenshell" not in sys.modules
        scene = bim.Scene()
        assert scene.models == ()
        scene.models = ()
        assert "ifcopenshell" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=5)


def test_entity_as_individual_key(entity):
    scene = bim.Scene()
    scene.color[entity] = "red"
    assert scene.color[entity] == "red"


def test_file_as_individual_key(ifc_file):
    scene = bim.Scene()
    scene.visible[ifc_file] = False
    assert scene.visible[ifc_file] is False


def test_different_files_with_same_id_do_not_collide(ifc_file, other_ifc_file):
    a = ifc_file.create_entity("IfcWall")
    b = other_ifc_file.create_entity("IfcWall")
    assert a.id() == b.id()

    scene = bim.Scene()
    scene.color[a] = "red"
    scene.color[b] = "blue"
    assert scene.color[a] == "red"
    assert scene.color[b] == "blue"


def test_entity_list_as_group(ifc_file):
    walls = [ifc_file.create_entity("IfcWall") for _ in range(3)]
    scene = bim.Scene()
    scene.visible[walls] = False
    assert all(scene.visible[wall] is False for wall in walls)


def test_entity_generator_as_group(ifc_file):
    walls = [ifc_file.create_entity("IfcWall") for _ in range(3)]
    scene = bim.Scene()
    scene.color[(wall for wall in walls)] = "red"
    assert all(scene.color[wall] == "red" for wall in walls)


def test_hiding_model_in_derived_does_not_affect_parent(
    ifc_file, other_ifc_file
):
    building = bim.Scene(ifc_file, other_ifc_file)
    maquette = building.derive()
    maquette.visible[other_ifc_file] = False

    assert building.visible.get(other_ifc_file) is None
    assert maquette.visible[other_ifc_file] is False
    assert maquette.models == (ifc_file, other_ifc_file)


def test_derived_shares_the_same_files(ifc_file):
    parent = bim.Scene(ifc_file)
    child = parent.derive()
    assert child.models[0] is ifc_file


def test_models_preserve_identity_of_passed_object(ifc_file):
    assert bim.Scene(ifc_file).models[0] is ifc_file


def test_file_from_entity_is_a_new_proxy(entity, ifc_file):
    # Each access to entity.file creates a new proxy for the same C++
    # file: compare with == (or use as a key), never with `is`.
    assert entity.file is not ifc_file
    assert entity.file == ifc_file
    assert hash(entity.file) == hash(ifc_file)


@pytest.mark.parametrize(
    ("filename", "options"),
    [
        ("model.ifc", {}),
        ("model.data", {"format": ".ifc"}),
    ],
)
def test_open_reads_an_ifc_file(tmp_path, entity, filename, options):
    path = tmp_path / filename
    entity.Name = "North wall"
    entity.file.write(path)

    model = bim.open(path, **options)

    assert isinstance(model, ifcopenshell.file)
    assert model.by_type("IfcWall")[0].Name == "North wall"


def test_open_propagates_missing_file_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        bim.open(tmp_path / "missing.ifc")
