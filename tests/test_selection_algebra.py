"""Check live set algebra on selections and style targets."""

import pytest

import rebimboca as bim


def test_selection_algebra_tracks_cursor_changes():
    walls = ["wall", "beam"]
    doors = ["door"]
    cursor = bim.Selection()
    both = cursor | walls
    common = cursor & walls
    only = cursor - doors
    reverse = walls & cursor

    cursor.set("wall")
    assert both() == {"wall", "beam"}
    assert common() == {"wall"}
    assert only() == {"wall"}
    assert reverse() == {"wall"}

    cursor.set("door")
    assert both() == {"wall", "beam", "door"}
    assert common() == set()
    assert only() == set()
    assert reverse() == set()

    cursor.set()
    assert both() == {"wall", "beam"}
    assert common() == set()
    assert only() == set()
    assert reverse() == set()


def test_selection_algebra_combines_two_live_cursors():
    left = bim.Selection()
    right = bim.Selection()
    union = left | right
    intersection = left & right
    difference = left - right

    left.set("wall", "door")
    right.set("door", "roof")
    assert union() == {"wall", "door", "roof"}
    assert intersection() == {"door"}
    assert difference() == {"wall"}

    right.set("wall")
    assert union() == {"wall", "door"}
    assert intersection() == {"wall"}
    assert difference() == {"door"}


def test_selection_algebra_composes_as_a_live_style_target():
    cursor = bim.Selection()
    style = bim.Style(color="red") @ (cursor & {"wall", "door"})
    view = bim.View(source=("wall", "door", "roof"), style=style)
    assert view.resolve("wall") == {}
    cursor.set("wall")
    assert view.resolve("wall") == {"color": "red"}
    assert view.resolve("door") == {}
    assert view.resolve("roof") == {}
    cursor.set("wall", "door", "roof")
    assert view.resolve("door") == {"color": "red"}
    assert view.resolve("roof") == {}


def test_selection_algebra_rejects_styles_and_unknown_operands():
    cursor = bim.Selection()
    with pytest.raises(TypeError):
        cursor | bim.Style()
    with pytest.raises(TypeError):
        bim.Style() @ (cursor | bim.Style())


def test_augmented_assignment_mutates_the_selection_cursor():
    cursor = bim.Selection()
    original = id(cursor)
    cursor |= ["wall", "door"]
    assert id(cursor) == original
    assert cursor() == {"wall", "door"}
    cursor &= ["door", "roof"]
    assert id(cursor) == original
    assert cursor() == {"door"}
    cursor -= ["door"]
    assert id(cursor) == original
    assert cursor() == set()


def test_augmented_assignment_updates_project_and_view_cursors():
    project = bim.Project()
    view = bim.View(project=project, source=["wall"])
    view.style = bim.Style(color="red") @ project.selection
    project.selection |= ["wall"]
    assert project.selection() == {"wall"}
    assert view.resolve("wall") == {"color": "red"}
    with pytest.raises(AttributeError, match="cannot be replaced"):
        project.selection = bim.Selection()

    cursor = bim.Selection()
    local = bim.View(
        source=["wall", "door"],
        selection=cursor,
        style=bim.Style(color="blue") @ cursor,
    )
    local.selection |= ["wall"]
    assert local.selection is cursor
    assert cursor() == {"wall"}
    assert local.resolve("wall") == {"color": "blue"}
    assert local.resolve("door") == {}
    with pytest.raises(AttributeError, match="cannot be replaced"):
        local.selection = bim.Selection()
    with pytest.raises(AttributeError, match="cannot be replaced"):
        view.selection = bim.Selection()
