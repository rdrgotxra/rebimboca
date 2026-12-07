"""Contracts of the declarative infrastructure.

These tests do not know IfcOpenShell: they use strings as keys to verify
resolution, indexing, assignment and deletion.
"""

import pytest

import rebimboca as bim
from rebimboca._descriptors import DirectSetting

GROUP_TYPES = [list, tuple, set, frozenset, iter]


# --- DirectSetting: resolved read, local write -------------------------------


def test_reading_uses_default_without_declaration():
    assert bim.Scene().background == "white"


def test_local_write_wins_over_default():
    scene = bim.Scene()
    scene.background = "blue"
    assert scene.background == "blue"


def test_delete_falls_back_to_default():
    scene = bim.Scene()
    scene.background = "blue"
    del scene.background
    assert scene.background == "white"


def test_none_is_a_declaration_not_absence():
    scene = bim.Scene()
    scene.background = None
    assert scene.background is None
    del scene.background
    assert scene.background == "white"


def test_declared_holds_only_what_was_declared():
    scene = bim.Scene()
    scene.background = "blue"
    assert scene._declared == {"background": "blue"}


def test_unknown_setting_name_raises():
    with pytest.raises(TypeError, match="Unknown .*backgroud"):
        bim.Scene(backgroud="blue")


def test_unknown_attribute_raises():
    scene = bim.Scene()
    with pytest.raises(AttributeError, match="backgroud"):
        scene.backgroud = "blue"


def test_private_attribute_is_free():
    scene = bim.Scene()
    scene._note = "ok"
    assert scene._note == "ok"


def test_method_cannot_be_overwritten():
    scene = bim.Scene()
    with pytest.raises(AttributeError):
        scene.derive = 3


def test_descriptor_as_value_is_not_validated_yet():
    # Known gap until per-setting value validation exists: a descriptor is
    # accepted as a value and comes back on read.
    scene = bim.Scene(background=DirectSetting("white"))
    assert isinstance(scene.background, DirectSetting)


def test_models_as_keyword_argument_is_rejected():
    with pytest.raises(TypeError, match="positional"):
        bim.Scene(models=())


# --- IndexedSetting: per-key read -------------------------------------------


def test_missing_key_raises_key_error():
    with pytest.raises(KeyError):
        bim.Scene().color["wall"]


def test_get_returns_none_or_fallback():
    scene = bim.Scene()
    assert scene.color.get("wall") is None
    assert scene.color.get("wall", "gray") == "gray"


def test_false_is_a_declaration_not_absence():
    scene = bim.Scene()
    scene.visible["wall"] = False
    assert "wall" in scene.visible
    assert scene.visible["wall"] is False


# --- IndexedSetting: collective operations ----------------------------------


@pytest.mark.parametrize("group_type", GROUP_TYPES, ids=lambda t: t.__name__)
def test_collective_write(group_type):
    scene = bim.Scene()
    scene.color[group_type(["a", "b"])] = "red"
    assert scene.color["a"] == "red"
    assert scene.color["b"] == "red"


@pytest.mark.parametrize(
    "group_type", GROUP_TYPES[:-1], ids=lambda t: t.__name__
)
def test_collective_read_returns_only_existing(group_type):
    scene = bim.Scene()
    scene.visible["a"] = True
    assert scene.visible[group_type(["a", "b"])] == {"a": True}


@pytest.mark.parametrize("group_type", GROUP_TYPES, ids=lambda t: t.__name__)
def test_collective_delete(group_type):
    scene = bim.Scene()
    scene.color["a"] = "red"
    scene.color["b"] = "blue"
    del scene.color[group_type(["a", "b"])]
    assert scene.color.get("a") is None
    assert scene.color.get("b") is None


def test_delete_is_idempotent():
    scene = bim.Scene()
    del scene.color["a"]
    del scene.color["a"]
    assert scene.color.get("a") is None


def test_empty_group_declares_nothing():
    scene = bim.Scene()
    scene.color[[]] = "red"
    assert "color" not in scene._declared


def test_nested_group_raises():
    scene = bim.Scene()
    with pytest.raises(TypeError, match="nested"):
        scene.color[["a", ["b"]]] = "red"


# --- IndexedSetting: integral assignment ------------------------------------


def test_integral_assignment_replaces_without_merge():
    scene = bim.Scene()
    scene.color["a"] = "red"
    scene.color = {"b": "blue"}
    assert scene.color.get("a") is None
    assert scene.color["b"] == "blue"


def test_integral_assignment_rejects_tuple_key_as_group():
    # A tuple means "group" in scene.color[...]; therefore tuples are
    # rejected as keys of an integral mapping.
    with pytest.raises(TypeError, match="individual"):
        bim.Scene().color = {("a", "b"): "red"}


def test_non_mapping_assignment_raises():
    with pytest.raises(TypeError, match="mapping"):
        bim.Scene().color = ["a", "b"]


def test_empty_local_mapping_does_not_block_inheritance():
    parent = bim.Scene()
    parent.color["a"] = "red"
    child = parent.derive()
    child.color = {}
    assert child.color["a"] == "red"


def test_delete_color_equals_empty_mapping():
    # Contract: same resolved result, different local storage.
    parent = bim.Scene()
    parent.color["a"] = "red"

    with_empty = parent.derive()
    with_empty.color = {}

    with_delete = parent.derive()
    del with_delete.color

    assert dict(with_empty.color) == dict(with_delete.color) == {"a": "red"}
    assert "color" in with_empty._declared
    assert "color" not in with_delete._declared


def test_delete_missing_key_does_not_remove_inheritance():
    parent = bim.Scene()
    parent.color["a"] = "red"
    child = parent.derive()
    del child.color["a"]
    assert child.color["a"] == "red"


# --- Mapping interface ---------------------------------------------------


def test_mapping_interface():
    scene = bim.Scene()
    scene.color["a"] = "red"
    assert "a" in scene.color
    assert len(scene.color) == 1
    assert list(scene.color) == ["a"]
    assert list(scene.color.values()) == ["red"]
    assert dict(scene.color) == {"a": "red"}
    assert dict(scene.color) == dict(scene.color.items())


def test_group_is_not_a_key_in_contains():
    assert ["a"] not in bim.Scene().color


def test_unhashable_key_has_useful_message():
    with pytest.raises(TypeError, match="not a valid key"):
        bim.Scene().color[{"a": 1}] = "red"


def test_dict_keys_works_as_group():
    scene = bim.Scene()
    scene.color[{"a": 1, "b": 2}.keys()] = "red"
    assert scene.color["a"] == "red"
    assert scene.color["b"] == "red"


def test_dict_values_works_as_group():
    scene = bim.Scene()
    scene.color[{"a": 1, "b": 2}.values()] = "red"
    assert scene.color[1] == "red"
    assert scene.color[2] == "red"


def test_dict_items_is_not_a_group():
    # items() yields tuples and is not hashable: it raises as a key.
    with pytest.raises(TypeError, match="not a valid key"):
        bim.Scene().color[{"a": 1}.items()] = "red"


def test_indexed_setting_accessed_from_class_raises():
    scene = bim.Scene()
    with pytest.raises(TypeError, match="mapping"):
        scene.color = type(scene).color


# --- _BoundMap: dynamic link and materialization -------------------------


def test_bound_map_obtained_before_reflects_changes():
    scene = bim.Scene()
    mapping = scene.color
    scene.color["a"] = "red"
    assert mapping["a"] == "red"


def test_assigning_bound_map_materializes_without_live_link():
    source = bim.Scene()
    source.color["a"] = "red"
    target = bim.Scene()
    target.color = source.color
    assert isinstance(target._declared["color"], dict)
    source.color["a"] = "blue"
    assert target.color["a"] == "red"
