"""Verify the View source/exclude content contract."""

import subprocess
import sys
from textwrap import dedent

import pytest

import rebimboca as bim


def test_membership_is_independent_of_visibility():
    view = bim.View(source="wall", overlay=bim.presets.hidden)
    assert "wall" in view
    assert "door" not in view
    assert view.resolve("wall") == {"visible": False}
    view.exclude = "wall"
    assert "wall" not in view
    assert view.resolve("wall") == {"visible": False}
    del view.exclude
    assert "wall" in view


def test_content_starts_empty_and_deletes_to_empty():
    view = bim.View()
    assert view.source == frozenset()
    assert view.exclude == frozenset()
    view.source = {"w1"}
    view.exclude = {"w2"}
    del view.source
    del view.exclude
    assert view.source == frozenset()
    assert view.exclude == frozenset()


def test_content_normalizes_like_the_scope_operator():
    view = bim.View()
    view.source = "w1"
    assert view.source == frozenset({"w1"})
    view.source = ["w1", "w2"]
    assert view.source == frozenset({"w1", "w2"})
    view.source = None
    assert view.source == frozenset()
    view.exclude = 7
    assert view.exclude == frozenset({7})


def test_content_snapshots_the_selection():
    view = bim.View()
    source = ["w1"]
    view.source = source
    source.append("w2")
    assert view.source == frozenset({"w1"})
    view.exclude = (key for key in ["w1", "w2"])
    assert view.exclude == frozenset({"w1", "w2"})


def test_selectable_filter_is_optional_and_independent_of_content():
    view = bim.View(source={"w1", "w2"})
    assert view.selectable is None
    assert "selectable=" not in repr(view)
    view.selectable = "w1"
    assert view.selectable == frozenset({"w1"})
    assert "w1" in view and "w2" in view
    assert "selectable=1" in repr(view)
    view.selectable = ["w2", "w2"]
    assert view.selectable == frozenset({"w2"})
    view.selectable = []
    assert view.selectable == frozenset()
    view.selectable = None
    assert view.selectable is None
    del view.selectable
    assert view.selectable is None
    for value in (bim.Style(), bim.presets.ghost):
        with pytest.raises(TypeError):
            view.selectable = value


def test_selectable_query_follows_updates_without_changing_content():
    allowed = ["w1"]
    view = bim.View(source={"w1", "w2"}, selectable=lambda: allowed)
    assert view.selectable == frozenset({"w1"})
    allowed[:] = ["w2"]
    assert view.selectable == frozenset({"w1"})
    bim.update(view)
    assert view.selectable == frozenset({"w2"})
    assert view.source == frozenset({"w1", "w2"})


@pytest.mark.parametrize("attribute", ["source", "exclude"])
def test_content_rejects_styles_and_keeps_previous_value(attribute):
    view = bim.View(source={"w1", "w2"}, exclude="w2")
    previous = getattr(view, attribute)
    mixed = ["w3", bim.presets.ghost]
    generated = (item for item in mixed)
    for value in (
        bim.Style(),
        bim.presets.ghost,
        bim.presets.hidden,
        mixed,
        generated,
    ):
        with pytest.raises(TypeError, match="not Styles"):
            setattr(view, attribute, value)
        assert getattr(view, attribute) == previous


def test_python_selections_do_not_import_ifcopenshell():
    script = dedent("""\
        import sys
        import rebimboca as bim

        view = bim.View()
        assert "ifcopenshell" not in sys.modules
        view.source = ["w1", "w2"]
        view.exclude = {"w2"}
        view.overlay = bim.presets.ghost @ (key for key in view.source)
        assert view.resolve("w1") == {"opacity": 0.3}
        assert "ifcopenshell" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=10)


def test_empty_source_represents_nothing():
    view = bim.View(overlay=bim.presets.visible)
    assert view.resolve("w1") == {"visible": False}


def test_source_limits_the_universe():
    view = bim.View(source={"w1"}, overlay=bim.presets.ghost)
    assert view.resolve("w1") == {"opacity": 0.3}
    assert view.resolve("w2") == {"visible": False}
    assert bim.View(source={"w1"}).resolve("w1") == {}


def test_exclude_is_absolute_over_styles():
    view = bim.View(
        source={"w1", "w2"},
        exclude={"w1"},
        overlay=bim.Style(bim.presets.visible, bim.presets.ghost),
    )
    assert view.resolve("w1") == {"visible": False}
    assert view.resolve("w2") == {"visible": True, "opacity": 0.3}


def test_content_does_not_affect_view_wide_resolution():
    view = bim.View(
        source={"w1"},
        overlay=bim.Style(background="ivory"),
    )
    assert view.resolve() == {"background": "ivory"}


def test_ifc_entity_is_a_single_source_element():
    import ifcopenshell as ifc

    model = ifc.file(schema="IFC4")
    wall = model.create_entity("IfcWall", Name="Z")
    view = bim.View(source=wall, exclude=None)
    assert view.source == frozenset({wall})
    assert view.exclude == frozenset()


def test_content_unites_mixed_selections_and_freezes_the_result():
    walls = ["w1", "w2"]
    doors = ("d1", "d2")
    view = bim.View()
    view.source = walls, doors
    view.exclude = ["w1"], ("d2",)
    walls.clear()
    assert view.source == frozenset({"w1", "w2", "d1", "d2"})
    assert view.exclude == frozenset({"w1", "d2"})
    assert "w2" in view and "d1" in view
    assert "w1" not in view and "d2" not in view
    assert doors not in view


def test_nested_generators_and_repeated_collections():
    walls = {"w1", "w2"}
    groups = (group for group in [walls, [None, (b"d1", 7)]])
    view = bim.View(source=("w1", groups, walls, []))
    assert view.source == frozenset({"w1", "w2", b"d1", 7})


@pytest.mark.parametrize("attribute", ["source", "exclude"])
def test_invalid_nested_selection_preserves_previous_value(attribute):
    view = bim.View(source="wall", exclude="door")
    before = getattr(view, attribute)
    with pytest.raises(TypeError, match="not Styles"):
        setattr(view, attribute, (["w1"], [("d1", bim.presets.hidden)]))
    assert getattr(view, attribute) == before


def test_cyclic_selection_is_rejected():
    selection = ["wall"]
    selection.append(selection)
    with pytest.raises(ValueError, match="cyclic"):
        bim.View(source=selection)


def test_exclusion_survives_source_replacement():
    view = bim.View(exclude="wall", overlay=bim.presets.visible)
    assert "wall" not in view
    view.source = "wall"
    assert "wall" not in view
    del view.source
    assert view.exclude == frozenset({"wall"})
    view.source = "wall", "door"
    assert "door" in view
    assert "wall" not in view
    del view.exclude
    assert "wall" in view


def test_equal_step_ids_in_independent_ifc_files_remain_distinct():
    import ifcopenshell as ifc

    arch = ifc.file(schema="IFC4")
    struct = ifc.file(schema="IFC4")
    wall = arch.create_entity("IfcWall")
    column = struct.create_entity("IfcColumn")
    assert wall.id() == column.id()
    view = bim.View(source=([wall], column), exclude=wall)
    assert wall not in view
    assert column in view
    del view.exclude
    view.overlay = bim.presets.ghost @ wall
    assert view.resolve(wall) == {"opacity": 0.3}
    assert view.resolve(column) == {}
