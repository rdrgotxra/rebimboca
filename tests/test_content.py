"""Verify the View source content contract."""

import subprocess
import sys
from textwrap import dedent

import pytest

import rebimboca as bim


def test_membership_is_independent_of_visibility():
    view = bim.View(
        source="wall", style=bim.Style(behavior=bim.presets.hidden.behavior[0])
    )
    assert "wall" in view
    assert "door" not in view
    assert view.resolve("wall") == {"visible": False}


def test_content_starts_empty_and_deletes_to_empty():
    view = bim.View()
    assert view.source() == frozenset()
    view.source = {"w1"}
    del view.source
    assert view.source() == frozenset()


def test_content_normalizes_like_the_scope_operator():
    view = bim.View()
    view.source = "w1"
    assert view.source() == frozenset({"w1"})
    view.source = ["w1", "w2"]
    assert view.source() == frozenset({"w1", "w2"})
    view.source = None
    assert view.source() == frozenset()
    view.source = 7
    assert view.source() == frozenset({7})


def test_content_snapshots_the_selection():
    view = bim.View()
    source = ["w1"]
    view.source = source
    source.append("w2")
    assert view.source() == frozenset({"w1"})
    view.source = (key for key in ["w1", "w2"])
    assert view.source() == frozenset({"w1", "w2"})


def test_content_rejects_styles_and_keeps_previous_value():
    view = bim.View(source={"w1", "w2"})
    previous = view.source()
    mixed = ["w3", bim.presets.ghost]
    generated = (item for item in mixed)
    for value in (
        bim.Style(),
        bim.presets.ghost,
        bim.presets.hidden.behavior[0],
        mixed,
        generated,
    ):
        with pytest.raises(TypeError, match="not Styles"):
            view.source = value
        assert view.source() == previous


def test_exclude_is_not_part_of_the_view_api():
    with pytest.raises(TypeError):
        bim.View(exclude="wall")
    view = bim.View(source="wall")
    with pytest.raises(AttributeError):
        view.exclude = "wall"


def test_python_selections_do_not_import_ifcopenshell():
    script = dedent("""\
        import sys
        import rebimboca as bim

        view = bim.View()
        assert "ifcopenshell" not in sys.modules
        view.source = ["w1", "w2"]
        view.style = bim.presets.ghost @ (key for key in view.source)
        assert view.resolve("w1") == bim.presets.ghost.resolve("w1")
        assert "ifcopenshell" not in sys.modules
    """)
    subprocess.run([sys.executable, "-c", script], check=True, timeout=10)


def test_empty_source_represents_nothing():
    view = bim.View(style=bim.Style(behavior=bim.presets.visible.behavior[0]))
    assert view.resolve("w1") == {"visible": False}


def test_source_limits_the_universe():
    view = bim.View(source={"w1"}, style=bim.presets.ghost)
    assert view.resolve("w1") == bim.presets.ghost.resolve("w1")
    assert view.resolve("w2") == {"visible": False}
    assert bim.View(source={"w1"}).resolve("w1") == {}


def test_content_does_not_affect_view_wide_resolution():
    view = bim.View(
        source={"w1"},
        style=bim.Style(environment=bim.Environment(background="ivory")),
    )
    assert view.resolve() == {"background": "ivory"}


def test_ifc_entity_is_a_single_source_element():
    import ifcopenshell as ifc

    model = ifc.file(schema="IFC4")
    wall = model.create_entity("IfcWall", Name="Z")
    view = bim.View(source=wall)
    assert view.source() == frozenset({wall})


def test_content_unites_mixed_selections_and_freezes_the_result():
    walls = ["w1", "w2"]
    doors = ("d1", "d2")
    view = bim.View()
    view.source = walls, doors
    walls.clear()
    assert view.source() == frozenset({"w1", "w2", "d1", "d2"})
    assert "w2" in view and "d1" in view
    assert doors not in view


def test_nested_generators_and_repeated_collections():
    walls = {"w1", "w2"}
    groups = (group for group in [walls, [None, (b"d1", 7)]])
    view = bim.View(source=("w1", groups, walls, []))
    assert view.source() == frozenset({"w1", "w2", b"d1", 7})


def test_invalid_nested_selection_preserves_previous_value():
    view = bim.View(source="wall")
    before = view.source()
    with pytest.raises(TypeError, match="not Styles"):
        view.source = (["w1"], [("d1", bim.presets.hidden.behavior[0])])
    assert view.source() == before


def test_cyclic_selection_is_rejected():
    selection = ["wall"]
    selection.append(selection)
    with pytest.raises(ValueError, match="cyclic"):
        bim.View(source=selection)


def test_equal_step_ids_in_independent_ifc_files_remain_distinct():
    import ifcopenshell as ifc

    arch = ifc.file(schema="IFC4")
    struct = ifc.file(schema="IFC4")
    wall = arch.create_entity("IfcWall")
    column = struct.create_entity("IfcColumn")
    assert wall.id() == column.id()
    view = bim.View(source=([wall], column))
    assert wall in view and column in view
    view.style = bim.presets.ghost @ wall
    assert view.resolve(wall) == bim.presets.ghost.resolve(wall)
    assert view.resolve(column) == {}


def test_source_edits_leave_the_shared_cursor_and_peer_untouched():
    cursor = bim.Selection()
    a = bim.View(source=cursor)
    b = bim.View(source=cursor)
    assert not a.source and not cursor
    cursor.set("wall", "terrain")
    assert len(cursor) == len(a.source) == 2
    assert set(a.source) == set(cursor)
    assert a.source() is b.source() is cursor()
    a.source -= ("terrain",)
    a.source |= ["roof"]
    a.source &= (item for item in ["wall", "roof", "door"])
    assert a.source() == {"wall", "roof"}
    assert b.source() == cursor() == {"wall", "terrain"}
    cursor.set("door", "terrain")
    assert a.source() == {"door", "roof"}
    assert b.source() == {"door", "terrain"}


def test_source_composition_follows_inputs_until_explicitly_captured():
    items = ["wall", "terrain"]
    general = bim.View(source=items.copy)
    building = general.source - ("terrain",)
    live = bim.View(source=building)
    fixed = bim.View(source=building())
    general.source = "replacement"
    items.append("roof")
    live.update()
    assert general.source() == {"replacement"}
    assert live.source() == {"wall", "roof"}
    assert fixed.source() == {"wall"}
    assert (["wall", "door"] - live.source)() == {"door"}
    assert (("roof",) & live.source)() == {"roof"}
    assert ("door" | live.source)() == {"wall", "roof", "door"}


def test_material_can_exclude_ifc_terrain_from_view_source():
    import ifcopenshell as ifc

    model = ifc.file()
    site = model.create_entity("IfcSite")
    wall = model.create_entity("IfcWall")
    terrain = tuple(model.by_type("IfcSite"))
    view = bim.View(source=[wall, site])
    white = bim.Material(color="white")
    view.style = bim.Style(material=white @ (view.source - terrain))
    assert view.style[-1].material[0].resolve(wall) == {"color": "white"}
    assert view.style[-1].material[0].resolve(site) == {}
    assert (view.source - site)() == {wall}
    assert (view.source - model.by_type("IfcSite"))() == {wall}


def test_retained_source_outlives_its_view_without_retaining_it():
    import gc
    import weakref

    cursor = bim.Selection()
    view = bim.View(source=cursor - "terrain")
    source = view.source
    owner = weakref.ref(view)
    del view
    gc.collect()
    assert owner() is None
    cursor.set("wall", "terrain")
    assert source() == {"wall"}
