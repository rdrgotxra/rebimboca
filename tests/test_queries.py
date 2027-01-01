"""Check IFC queries in point reads, frames and rendered parts."""

from unittest.mock import Mock

import ifcopenshell
import numpy as np
import pytest
from ifcopenshell.api import pset

import rebimboca as bim
from rebimboca._material import Palette

from .models import _two_parts, _wall


@pytest.mark.parametrize(
    "source", [bim.element("Name"), [bim.surface("Name")]]
)
def test_value_queries_are_not_content_sources(source):
    with pytest.raises(TypeError, match="material @"):
        bim.View(source=source)


def test_element_predicate_groups_by_match_until_a_value_needs_the_element():
    read = Mock(side_effect=lambda item: item % 2 == 0)
    predicate = bim.element(read)
    paint = bim.Material(color="blue")
    view = bim.View(range(10), style=bim.Style(material=paint @ predicate))
    groups = view._visible()
    assert read.call_count == 10
    assert len(set(groups.values())) == 2
    assert groups[0].base[0] == {"color": "blue"}
    assert groups[1].base[0] == {}
    paint.opacity = bim.element(lambda item: item / 10)
    groups = view._visible()
    assert groups[2].base[0]["opacity"] == 0.2
    assert groups[4].base[0]["opacity"] == 0.4
    del paint.opacity
    assert len(set(view._visible().values())) == 2


@pytest.mark.parametrize("nested", [False, True])
def test_grouping_preserves_predicate_guards_and_cursor_feedback(nested):
    cursor = bim.Selection()
    cursor.set("a")
    read = Mock(side_effect=lambda item: {"a": True}[item])
    paint = bim.Material(color="blue")
    predicate = bim.element(read)
    if nested:
        style = bim.Style(material=paint @ predicate) @ cursor
    else:
        style = bim.Style(material=paint @ cursor @ predicate)
    view = bim.View("a", "b", selection=cursor, style=style)
    groups = view._visible()
    assert groups["a"].base[1]["color"] == "blue"
    assert groups["b"].base[1] == {}
    read.assert_called_once_with("a")


def test_predicate_grouping_separates_selected_elements_and_missing_data():
    cursor = bim.Selection()
    cursor.set("a")
    predicate = bim.element(lambda item: True if item != "c" else None)
    rule = bim.Material(color="red") @ predicate
    view = bim.View(
        "a", "b", "c", selection=cursor, style=bim.Style(material=rule)
    )
    groups = view._visible()
    assert groups["a"].base[1]["color"] == "#ff9d00"
    assert groups["b"].base[1]["color"] == "red"
    assert groups["c"].base[1] == {}


def test_selector_parses_once_per_frame_and_reads_each_target(monkeypatch):
    from ifcopenshell.util import selector

    model = ifcopenshell.file()
    a = model.createIfcWall(Name="red")
    b = model.createIfcWall(Name="blue")
    view = bim.View(
        a, b, style=bim.Style(material=bim.Material(color=bim.element("Name")))
    )
    grammar = selector.get_element_grammar
    parse = Mock(wraps=grammar.parse)
    monkeypatch.setattr(grammar, "parse", parse)
    groups = view._visible()
    assert groups[a].base[0]["color"] == "red"
    assert groups[b].base[0]["color"] == "blue"
    parse.assert_called_once_with("Name")
    a.Name = "green"
    assert view._visible()[a].base[0]["color"] == "green"
    assert parse.call_count == 2


def test_palette_retains_active_colors_and_bounds_inactive_cache(monkeypatch):
    from rebimboca import _material

    monkeypatch.setattr(_material, "_CACHE_LIMIT", 2)
    colors = bim.element(lambda item: item)
    view = bim.View(
        "red",
        "blue",
        "green",
        style=bim.Style(material=bim.Material(color=colors)),
    )
    palette = Palette()
    visible = view._visible()
    shapes = {item: {None: None} for item in visible}
    first = palette.resolve(visible, shapes)
    second = palette.resolve(visible, shapes)
    assert all(first[k].material is second[k].material for k in first)
    palette.resolve({}, {})
    assert len(palette._materials) == 2


def test_element_paths_missing_values_and_live_cursor():
    model = ifcopenshell.file()
    wall = model.createIfcWall(Name="North")
    door = model.createIfcDoor()
    props = pset.add_pset(model, product=wall, name="Pset_WallCommon")
    pset.edit_pset(model, pset=props, properties={"IsExternal": False})
    exterior = bim.element("Pset_WallCommon.IsExternal")
    cursor = bim.Selection()
    cursor.set(wall, door)
    ink = bim.Material(color="blue")
    rule = ink @ cursor @ (bim.element("Name") == "North")
    view = bim.View(
        wall,
        door,
        selection=cursor,
        style=bim.Style(
            material=rule, behavior=bim.Behavior(selectable=exterior)
        ),
    )
    expected = {"color": "blue", "selectable": False}
    assert view.resolve(wall) == expected
    assert view.resolve(door) == {}
    assert view.explain(wall)["presented"]["color"] == "blue"
    report = view.explain(door)
    assert report["decisions"]["selectable"][0]["status"] == "missing"
    assert report["decisions"]["selectable"][0]["query"] is exterior
    assert view._visible()[wall].base[1]["color"] == "blue"
    cursor.set()
    assert view.resolve(wall) == {"selectable": False}
    assert "element('Name')" in repr(rule)
    assert (ink @ (exterior != True)).resolve(door) == {}


def test_missing_queries_yield_to_winner_or_pending_surface():
    model, wall, frame, _ = _two_parts()
    base = bim.Material(color="red")
    missing = bim.Material(color=bim.element(lambda item: None))
    other = bim.Material(color=bim.element(lambda item: None))
    view = bim.View(model, style=bim.Style(material=(base, missing, other)))
    report = view.explain(wall)
    first, second, winner = report["decisions"]["color"]
    assert winner["status"] == "winner"
    assert winner["definition"] is base
    assert winner["value"] == report["resolved"]["color"] == "red"
    assert first["status"] == "missing" and first["definition"] is other
    assert second["status"] == "missing" and second["definition"] is missing

    finish = bim.Material(color=bim.surface(lambda item: "blue"))
    view.style = bim.Style(material=(base, finish, missing))
    report = view.explain(wall)
    assert "color" not in report["resolved"]
    skipped, pending, fallback = report["decisions"]["color"]
    assert pending["status"] == "pending" and pending["definition"] is finish
    assert skipped["status"] == "missing"
    assert fallback["status"] == "waiting"
    assert fallback["value"] == "red"
    report = view.explain(wall, surface=frame)
    assert report["decisions"]["color"][1]["value"] == "blue"
    assert report["decisions"]["color"][2]["status"] == "overridden"


def test_waiting_value_wins_when_surface_data_is_missing():
    base = bim.Material(color="red")
    finish = bim.Material(color=bim.surface(lambda item: None))
    view = bim.View("wall", style=bim.Style(material=(base, finish)))
    choices = view.explain("wall")["decisions"]["color"]
    assert [d["status"] for d in choices] == ["pending", "waiting"]
    report = view.explain("wall", surface="frame")
    choices = report["decisions"]["color"]
    assert [d["status"] for d in choices] == ["missing", "winner"]
    assert choices[1]["value"] == report["resolved"]["color"] == "red"


def test_explain_never_evaluates_shadowed_queries():
    read = Mock(side_effect=AssertionError("Unexpected query"))
    query = bim.element(read)
    base = bim.Material(color=query)
    paint = bim.Material(base, color="red")
    winner, skipped = paint.explain("wall")["decisions"]["color"]
    assert winner["status"] == "winner"
    assert skipped["status"] == "unevaluated"
    assert skipped["value"] is None
    assert skipped["query"] is query
    read.assert_not_called()


def test_model_update_with_query_resets_framing():
    model, _ = _wall(0)
    view = bim.View(source=model)
    view.style = bim.Style(
        material=bim.Material(color=bim.element(lambda item: "gray"))
    )
    port = Mock()
    view._presentations.add(port)
    try:
        bim.update(model)
        port.reset_framing.assert_called_once_with()
    finally:
        view._presentations.clear()


@pytest.mark.parametrize("key, value", [("color", "blue"), ("opacity", 0.6)])
def test_surface_winner_skips_element_fallback_in_frame(key, value):
    model, wall, frame, glass = _two_parts()
    read = Mock(side_effect=AssertionError("Unexpected fallback"))
    base = bim.Material(**{key: bim.element(read)})
    finish = bim.Material(**{key: bim.surface(lambda item: value)})
    view = bim.View(model, style=bim.Style(material=(base, finish)))
    parts = Palette().resolve(*view._representation())
    for surface in (frame, glass):
        assert view.resolve(wall, surface=surface) == {key: value}
        expected = pytest.approx(value) if key == "opacity" else value
        assert getattr(parts[wall, surface].material, key) == expected
    read.assert_not_called()


def test_pending_cursor_rule_defers_only_the_affected_highlight():
    model, wall, frame, glass = _two_parts()
    cursor = bim.Selection()
    cursor.set(wall)
    rule = (
        bim.Material(color="blue")
        @ cursor
        @ bim.surface(lambda item: item == glass)
    )
    view = bim.View(model, selection=cursor, style=bim.Style(material=rule))
    report = view.explain(wall)
    assert report["presented"] == {"opacity": 1}
    choices = report["decisions"]["color"]
    assert [d["status"] for d in choices] == ["waiting", "pending"]
    group = view._visible()[wall]
    for surface, expected in ((frame, "#ff9d00"), (glass, "blue")):
        report = view.explain(wall, surface=surface)
        base, presented = group.for_surface(surface)
        assert base == report["resolved"]
        assert base == view.resolve(wall, surface=surface)
        assert presented == report["presented"]
        assert presented["color"] == expected


def test_pending_highlight_preserves_the_resolved_color():
    cursor = bim.Selection()
    cursor.set("wall")
    view = bim.View(
        "wall",
        selection=cursor,
        style=bim.Style(
            material=bim.Material(color="red"),
            behavior=bim.Behavior(highlightable=bim.surface(lambda s: False)),
        ),
    )
    report = view.explain("wall")
    assert report["resolved"] == {"color": "red"}
    assert report["presented"] == {}
    assert view.explain("wall", surface="frame")["presented"] == {
        "color": "red",
        "highlightable": False,
    }


def test_surface_paths_pending_and_rendered_appearance():
    model, wall, frame, glass = _two_parts()
    frame.Styles[0].Transparency = 0.0
    transparency = bim.surface("Styles.0.Transparency")
    paper = bim.Material(color="ivory", roughness=0.8)
    acrylic = bim.Material(
        color="cyan", opacity=transparency.map(lambda t: 1 - t)
    )
    rule = acrylic @ "ifcwall" @ (transparency > 0)
    view = bim.View(model, style=bim.Style(material=(paper, rule)))
    assert view.resolve(wall) == {"roughness": 0.8}
    assert view.explain(wall)["decisions"]["color"][0]["status"] == "pending"
    assert view.resolve(wall, surface=frame) == paper.declared
    report = view.explain(wall, surface=glass)
    assert report["resolved"] == {
        "color": "cyan",
        "roughness": 0.8,
        "opacity": 0.8,
    }
    assert report["decisions"]["opacity"][0]["query"] is acrylic.opacity
    assert report["appearance"]["effective"]["opacity"] == 0.8
    parts = Palette().resolve(*view._representation())
    assert parts[wall, frame].material.color == "ivory"
    assert parts[wall, glass].material.color == "cyan"
    before = view.render(size=(160, 120))
    view.style = bim.Style(behavior=bim.Behavior(visible=transparency == 0))
    assert set(Palette().resolve(*view._representation())) == {(wall, frame)}
    assert not np.array_equal(before, view.render(size=(160, 120)))
    view.style = bim.presets.hidden, bim.presets.visible @ (transparency > 0)
    assert set(Palette().resolve(*view._representation())) == {(wall, glass)}
    view.style = bim.Style(behavior=bim.Behavior(visible=False))
    assert not view._visible()


def test_shared_queries_refresh_and_handle_multiple_files():
    a, b = ifcopenshell.file(), ifcopenshell.file()
    left, right = a.createIfcWall(), b.createIfcWall()
    values = {left: 0.25, right: 0.75}
    calls = []

    def read(item):
        calls.append(item)
        return values[item]

    amount = bim.element(read)
    paint = bim.Material(opacity=amount)
    view = bim.View(
        left,
        right,
        style=bim.Style(
            material=(
                paint @ (amount >= 0) @ (amount <= 1),
                bim.Material(color="green") @ (amount > 0.5),
            )
        ),
    )
    groups, _ = view._representation()
    assert groups[left].base[0] == {"opacity": 0.25}
    assert groups[right].base[0] == {"opacity": 0.75, "color": "green"}
    assert len(calls) == 2
    values[left] = 0
    view.update()
    assert left not in view._representation()[0]
    assert len(calls) == 4


def test_surface_function_shared_across_groups_and_missing_fallback():
    calls = []

    def read(item):
        calls.append(item)
        return item.Name

    _, wall, frame, glass = _two_parts()
    other = wall.file.createIfcWall()
    glass.Name = "Glass"
    frame.Name = None
    name = bim.surface(read)
    base = bim.Material(color="red")
    paint = bim.Material(base)
    view = bim.View(wall, other, style=bim.Style(material=paint))
    paint.color = name.map(
        lambda value: "blue" if value == "Glass" else "gray"
    )
    paint.opacity = bim.element(lambda item: 0.3 if item == wall else 1)
    groups = view._visible()
    for group in groups.values():
        assert group.for_surface(glass)[0]["color"] == "blue"
        assert group.for_surface(frame)[0]["color"] == "red"
        assert group.for_surface(None)[0]["color"] == "red"
    assert calls == [glass, frame]
    del paint.color
    assert view.resolve(wall)["color"] == "red"


def test_query_validation_and_shadowing():
    target = ifcopenshell.file().createIfcWall()
    invalid = bim.element(lambda item: 2)
    paint = bim.Material(opacity=invalid)
    assert paint.resolve() == {}
    with pytest.raises((ValueError, TypeError)) as error:
        paint.resolve(target)
    assert "IfcWall" in error.value.__notes__[0]
    assert bim.Material(paint, opacity=0).resolve(target) == {"opacity": 0}
    with pytest.raises(TypeError, match="boolean"):
        (paint @ invalid).resolve(target)
    with pytest.raises(TypeError):
        bim.Environment(background=invalid)
    with pytest.raises(TypeError):
        bool(invalid > 0)
    with pytest.raises(TypeError):
        bim.surface(1)
    with pytest.raises(TypeError):
        invalid.map("Name")
