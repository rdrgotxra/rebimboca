"""Integration with real IfcOpenShell objects.

These tests verify that entities and IFC files work as individual keys —
and that files are *Iterable* but not *Iterator*, which is what supports
the choice of `_KEY_GROUP_TYPES`.
"""

import gc
import subprocess
import sys
from textwrap import dedent
from weakref import WeakValueDictionary, ref

import ifcopenshell
import pytest

import rebimboca as bim
from rebimboca._models import _ModelValues


def test_import_and_empty_models_do_not_load_ifcopenshell():
    script = dedent("""\
        import sys
        import rebimboca as bim

        assert "ifcopenshell" not in sys.modules
        assert not bim.models
        scene = bim.Scene()
        assert scene.models == ()
        scene.models = ()
        assert "ifcopenshell" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=5)


def test_models_register_on_construction_and_assignment(
    ifc_file, other_ifc_file
):
    registry = bim.models
    assert ifc_file not in registry
    assert other_ifc_file not in registry
    assert not hasattr(registry, "add")
    assert not hasattr(registry, "remove")

    scene = bim.Scene(ifc_file)
    detail = scene.derive()
    assert ifc_file in registry
    assert detail.models == (ifc_file,)

    scene.models = (other_ifc_file,)
    assert detail.models == (other_ifc_file,)
    assert {ifc_file, other_ifc_file} <= set(registry)

    del scene.models
    assert detail.models == ()
    assert {ifc_file, other_ifc_file} <= set(registry)


def test_models_registry_does_not_keep_files_alive():
    model = ifcopenshell.file(schema="IFC4")
    entry = ref(model)
    scene = bim.Scene(model)

    del model
    gc.collect()
    assert entry() is scene.models[0] and entry() in bim.models

    del scene.models
    gc.collect()
    assert entry() is None


def test_equal_model_proxies_have_independent_registry_lifetimes():
    model = ifcopenshell.file(schema="IFC4")
    proxy = model.create_entity("IfcWall").file
    assert proxy is not model and proxy == model

    scene = bim.Scene(model)
    assert model in bim.models
    assert proxy not in bim.models
    detail = scene.derive(proxy)
    assert model in bim.models and proxy in bim.models
    scene.models = (model, model)
    assert sum(candidate is model for candidate in bim.models) == 1
    scene.models = ()
    original = ref(model)
    del model
    gc.collect()

    assert original() is None
    assert any(registered is proxy for registered in bim.models)
    assert detail.models[0] is proxy


def test_model_values_do_not_look_up_keys_during_iteration():
    class NoLookup(WeakValueDictionary):
        def __getitem__(self, key):
            pytest.fail("A weak value can disappear before key lookup")

    first = ifcopenshell.file(schema="IFC4")
    second = ifcopenshell.file(schema="IFC4")
    registry = NoLookup({id(first): first, id(second): second})
    values = _ModelValues(registry)
    pending = iter(values)
    assert next(pending) is first
    second_ref = ref(second)
    del second
    gc.collect()
    assert second_ref() is None
    assert list(pending) == []
    assert list(values) == [first]


def test_invalid_models_leave_the_previous_declaration_intact(
    ifc_file, other_ifc_file
):
    scene = bim.Scene(other_ifc_file)
    with pytest.raises(TypeError, match=r"ifcopenshell\.file"):
        scene.models = (ifc_file, object())

    assert scene.models == (other_ifc_file,)
    assert other_ifc_file in bim.models
    assert ifc_file not in bim.models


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
    assert model in bim.models
    assert model.by_type("IfcWall")[0].Name == "North wall"
    other = bim.open(path, **options)
    assert other != model
    assert {model, other} <= set(bim.models)


def test_open_propagates_missing_file_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        bim.open(tmp_path / "missing.ifc")
