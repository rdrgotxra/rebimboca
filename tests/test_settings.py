"""Contracts of the declarative infrastructure.

These tests do not know IfcOpenShell: they use strings as keys to verify
resolution, indexing, assignment and deletion.
"""

import pytest

import rebimboca as bim
from rebimboca._descriptors import (
    DirectSetting,
    IndexedSetting,
    _validate_type,
)

GROUP_TYPES = [list, tuple, set, frozenset, iter]


def test_local_settings_ignore_ancestors_and_do_not_notify_dependents():
    class Example(bim.Scene):
        label = DirectSetting(str, default="Untitled", inherit=False)
        notes = IndexedSetting(str, default={"wall": "default"}, inherit=False)

    parent = Example(label="parent", notes={"wall": "parent", "door": "old"})
    child = Example(parent=parent)
    assert child.label == "Untitled"
    assert child.notes["wall"] == "default"
    assert "door" not in child.notes
    assert child.notes[["wall", "door"]] == {"wall": "default"}
    assert dict(child.notes) == {"wall": "default"}

    child.label = "child"
    child.notes["wall"] = "child"
    assert child.label == child.notes["wall"] == "child"
    del child.label
    del child.notes["wall"]
    assert child.label == "Untitled"
    assert child.notes["wall"] == "default"

    parent_changes, child_changes = [], []
    parent._refresh = parent_changes.append
    child._refresh = child_changes.append
    parent.label = "new parent"
    parent.notes["door"] = "new"
    del parent.label
    del parent.notes
    parent.background = "blue"

    assert parent_changes == ["label", "notes", "label", "notes", "background"]
    assert child_changes == ["background"]
    assert child.background == "blue"


def test_direct_setting_factory_validates_defaults_per_instance():
    def default(scene):
        return scene.background

    class Example(bim.Scene):
        label = DirectSetting(str, default_factory=default)

    scene = Example(background="blue")
    assert scene.label == "blue"
    scene.label = "local"
    scene.background = 42
    assert scene.label == "local"

    del scene.label
    with pytest.raises(TypeError, match="label expects str"):
        _ = scene.label
    scene.background = "green"
    assert scene.label == "green"


def test_direct_setting_requires_exactly_one_default_source():
    with pytest.raises(TypeError, match="either default or default_factory"):
        DirectSetting(str)
    with pytest.raises(TypeError, match="either default or default_factory"):
        DirectSetting(str, default="local", default_factory=lambda s: "x")


def test_validate_type():
    _validate_type(False, bool, name="edge")
    _validate_type(0.5, int, float, name="opacity")
    _validate_type(None, str, type(None), name="color")

    with pytest.raises(
        TypeError, match="^opacity expects int or float, got str$"
    ):
        _validate_type("0.5", int, float, name="opacity")


@pytest.mark.parametrize(
    ("name", "valid", "invalid", "expected"),
    [("edge", False, 1, "bool"), ("opacity", 0.5, "0.5", "int or float")],
)
def test_invalid_setting_preserves_value_without_notification(
    name, valid, invalid, expected
):
    scene = bim.Scene(**{name: valid})
    changes = []
    scene._on_change = changes.append

    with pytest.raises(TypeError, match=f"{name} expects {expected}"):
        setattr(scene, name, invalid)

    assert getattr(scene, name) == valid
    assert not changes


@pytest.mark.parametrize(
    ("descriptor", "expected"),
    [
        (DirectSetting(bool, default=1), "setting expects bool"),
        (IndexedSetting(str, default={"wall": 1}), "setting expects str"),
        (IndexedSetting(str, default=[]), "setting expects Mapping"),
    ],
)
def test_invalid_defaults_fail_when_descriptors_are_bound(
    descriptor, expected
):
    with pytest.raises(TypeError, match=expected):
        type("Example", (), {"setting": descriptor})


@pytest.mark.parametrize("value_type", [None, (), (str, "not a type")])
def test_setting_requires_a_type_or_nonempty_tuple(value_type):
    with pytest.raises(TypeError, match="Expected a type"):
        DirectSetting(value_type, default="blue")


def test_valid_defaults_are_prepared_without_declaring_values():
    default = {"wall": "blue"}
    validated = []

    class Example(bim.Scene):
        edge = DirectSetting(bool, default=False, validate=validated.append)
        color = IndexedSetting(str, default=default, validate=validated.append)
        empty_a = IndexedSetting(str)
        empty_b = IndexedSetting(str)

    default["wall"] = "red"
    scene = Example()

    assert validated == [False, "blue"]
    assert scene.edge is False
    assert dict(scene.color) == {"wall": "blue"}
    assert scene._declared == {}
    assert Example.empty_a.default is not Example.empty_b.default


def test_direct_validation_does_not_transform_or_notify_on_failure():
    def validate(value):
        if not value:
            raise ValueError("Label must not be empty")
        return value.upper()

    class Example(bim.Scene):
        label = DirectSetting(str, default="default", validate=validate)

    scene = Example(label="wall")
    changes = []
    scene._on_change = changes.append
    scene.label = "wall"
    scene.label = "wall"
    with pytest.raises(ValueError, match="Label must not be empty"):
        scene.label = ""

    assert scene.label == "wall"
    assert changes == ["label", "label"]


# DirectSetting: resolved read, local write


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


def test_unrestricted_setting_preserves_assigned_value():
    scene = bim.Scene(background=DirectSetting(str, default="white"))
    assert isinstance(scene.background, DirectSetting)


def test_models_as_keyword_argument_is_rejected():
    with pytest.raises(TypeError, match="positional"):
        bim.Scene(models=())


def test_colors_keep_alternative_representations():
    rgb = (0.5, 0.75, 1.0)
    scene = bim.Scene(background=rgb, color={"wall": rgb})
    assert scene.background == rgb
    assert scene.color["wall"] == rgb


# IndexedSetting: per-key read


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


# IndexedSetting: collective operations


def test_collective_operations_validate_and_notify_once():
    validated = []

    class Example(bim.Scene):
        color = IndexedSetting(str, validate=validated.append)

    scene = Example()
    changes = []
    scene._on_change = lambda name: changes.append((name, dict(scene.color)))

    scene.color[[]] = 123
    del scene.color[[]]
    assert not validated and not changes

    for _ in range(2):
        scene.color[["wall", "roof"]] = "red"
    with pytest.raises(TypeError, match="color expects str"):
        scene.color[["wall", "roof"]] = 123
    del scene.color[["wall", "roof", "missing"]]

    assert validated == ["red", "red"]
    assert changes == [("color", {"wall": "red", "roof": "red"})] * 2 + [
        ("color", {})
    ]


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


# IndexedSetting: integral assignment


@pytest.mark.parametrize(
    ("invalid", "error", "message"),
    [(1, TypeError, "color expects str"), ("", ValueError, "Empty color")],
)
def test_invalid_mapping_preserves_declaration(invalid, error, message):
    def validate(value):
        if not value:
            raise ValueError("Empty color")

    class Example(bim.Scene):
        color = IndexedSetting(str, validate=validate)

    scene = Example(color={"wall": "red"})
    changes = []
    scene._on_change = changes.append

    with pytest.raises(error, match=message):
        scene.color = {"wall": "blue", "roof": invalid}
    assert dict(scene.color) == {"wall": "red"}
    assert not changes


def test_integral_assignment_shallow_copies_mapping():
    value = [0.5, 0.75, 1.0]
    colors = {"wall": value}
    scene = bim.Scene(color=colors)
    colors["wall"] = "red"
    assert scene.color["wall"] is value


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
    with pytest.raises(TypeError, match="expects Mapping"):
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


def test_deleting_local_declarations_restores_nearest_source():
    parent = bim.Scene(background="gray", color={"wall": "red"})
    style = bim.Style(background="black", color={"wall": "blue"})
    child = parent.derive(style=style, background="white")
    child.color["wall"] = "green"

    del child.background
    del child.color["wall"]

    assert child.background == "black"
    assert dict(child.color) == {"wall": "blue"}


# Mapping interface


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
    with pytest.raises(TypeError, match="expects Mapping"):
        scene.color = type(scene).color


# _BoundMapping: dynamic link and materialization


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
