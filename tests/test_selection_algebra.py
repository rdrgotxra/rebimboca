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
    style = bim.Material(color="red") @ (cursor & {"wall", "door"})
    view = bim.View(
        source=("wall", "door", "roof"), style=bim.Style(material=style)
    )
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


def test_augmented_assignment_updates_view_cursor():
    cursor = bim.Selection()
    local = bim.View(
        source=["wall", "door"],
        selection=cursor,
        style=bim.Style(material=bim.Material(color="blue") @ cursor),
    )
    local.selection |= ["wall"]
    assert local.selection is cursor
    assert cursor() == {"wall"}
    assert local.resolve("wall") == {"color": "blue"}
    assert local.resolve("door") == {}
    with pytest.raises(AttributeError, match="cannot be replaced"):
        local.selection = bim.Selection()


def test_unused_expressions_are_lazy_and_diamonds_share_one_evaluation(
    monkeypatch,
):
    cursor = bim.Selection()
    shared = cursor & {"wall", "door"}
    calls = []
    operation = shared._operation

    def counted(left, right):
        calls.append(left)
        return operation(left, right)

    monkeypatch.setattr(shared, "_operation", counted)
    diamond = (shared - {"door"}) | shared
    cursor.set("wall")
    assert not calls

    study = bim.View(
        source=["wall", "door"],
        style=bim.Style(
            material=bim.presets.alert.material[0] @ shared,
            behavior=bim.presets.hidden.behavior[0] @ diamond,
        ),
        selection=bim.Selection(),
    )
    cursor.set("door")
    assert not calls
    visible, _ = study._representation()
    assert set(visible) == {"wall"}
    assert calls == [{"door"}]
    assert diamond() == {"door"}
    assert len(calls) == 2


def test_equivalent_source_replacement_tracks_only_new_inputs():
    left, right = bim.Selection(), bim.Selection()
    left.set("wall")
    right.set("wall")
    source = right & {"wall", "door"}
    view = bim.View(source=left & {"wall"}, selection=bim.Selection())
    frame = view._representation()
    view.source = source
    left.set()
    assert view._representation() is frame
    right.set("wall", "beam")
    assert view._representation() is frame
    right.set("door")
    assert view.source() == {"door"}
    assert view._representation() is not frame


def test_source_and_callback_observe_published_expression_once(monkeypatch):
    observations = []
    cursor = bim.Selection(on_change=lambda _: observations.append(a.source()))
    expr = cursor - {"roof"}
    a = bim.View(source=expr)
    b = bim.View(source=expr)
    calls = []
    operation = expr._operation

    def counted(left, right):
        calls.append(left)
        return operation(left, right)

    monkeypatch.setattr(expr, "_operation", counted)
    cursor.set("door", "roof")
    assert observations == [{"door"}]
    assert a.source() == b.source() == {"door"}
    assert calls == [{"door", "roof"}]


def test_replacing_nested_scope_detaches_its_cursor():
    cursor = bim.Selection()
    rule = bim.presets.hidden.behavior[0] @ (cursor & {"wall"})
    study = bim.View(
        source="wall",
        selection=bim.Selection(),
        style=bim.Style(behavior=rule),
    )
    assert set(study._representation()[0]) == {"wall"}
    cursor.set("wall")
    assert not study._representation()[0]
    del study.style
    frame = study._representation()
    cursor.set()
    assert study._representation() is frame


def test_background_reads_skip_element_operations(monkeypatch):
    focus = bim.Selection()
    scope = focus & {"wall"}
    view = bim.View(
        source="wall",
        style=bim.Style(behavior=bim.presets.hidden.behavior[0] @ scope),
    )

    def unexpected(*args):
        pytest.fail("A global decision should skip restricted rules")

    monkeypatch.setattr(scope, "_operation", unexpected)
    assert view.resolve() == view.explain()["resolved"]


def test_point_reads_agree_with_full_algebra_and_style_resolution():
    cursor = bim.Selection()
    mixed = (bim.presets.alert.material[0] @ (cursor, "fixed")).selection
    source = ("fixed", "wall", "door", "beam")
    group = ((mixed | {"door"}) & source) - (cursor & {"beam"})
    study = bim.View(
        source=source,
        style=bim.Style(behavior=bim.presets.hidden.behavior[0] @ group),
    )
    for members in ((), ("beam", "wall"), ("door",), ("outside",)):
        cursor.set(members)
        expected = group()
        for item in source:
            assert (item in group) == (item in expected)
            assert study.resolve(item).get("visible", True) == (
                item not in expected
            )


def test_material_scope_checks_each_target_before_combining_matches():
    cursor = bim.Selection()
    cursor.set("window", "glass")
    glass = bim.Material(color="blue")
    # Matching one different candidate on each side is insufficient.
    empty = (cursor & {"window"}) & (cursor & {"glass"})
    assert (glass @ empty).resolve("window", surface="glass") == {}
    rule = glass @ (cursor - {"window"})
    assert rule.resolve("window", surface="glass") == glass.declared


def test_shared_scope_skips_unchanged_frames_but_tracks_member_swaps():
    cursor = bim.Selection()
    scope = (cursor | {"fixed"}) & {"wall", "door", "fixed"}
    rule = bim.presets.hidden.behavior[0] @ (scope - {"fixed"})
    views = [
        bim.View(
            source=["wall", "door", "roof"], style=bim.Style(behavior=rule)
        )
        for _ in range(3)
    ]
    frames = [view._representation() for view in views]
    cursor.set("roof", "outside")
    for view, frame in zip(views, frames, strict=True):
        assert view._representation() is frame
    cursor.set("wall")
    for view in views:
        assert set(view._representation()[0]) == {"door", "roof"}
    cursor.set("door")
    for view in views:
        assert set(view._representation()[0]) == {"wall", "roof"}


def test_feedback_survives_unchanged_scope():
    cursor = bim.Selection()
    rule = bim.presets.hidden.behavior[0] @ (cursor & {"wall"})
    view = bim.View(
        source="door", selection=cursor, style=bim.Style(behavior=rule)
    )
    frame = view._representation()
    cursor.set("door")
    assert view._representation() is not frame


def test_surface_change_outside_view_content_invalidates_frame():
    cursor = bim.Selection()
    glass = bim.Material(color="blue")
    rule = bim.Style(material=glass @ (cursor & {"glass"}))
    view = bim.View(source="window", style=rule)
    frame = view._representation()
    cursor.set("glass")
    assert view._representation() is not frame


def test_deep_restriction_matches_full_membership_after_edit():
    cursor = bim.Selection()
    scope = cursor
    for _ in range(1200):
        scope = scope - {"door"}
    view = bim.View(
        source=["wall", "door"],
        style=bim.Style(behavior=bim.presets.hidden.behavior[0] @ scope),
    )
    view._representation()
    cursor.set("wall", "door")
    assert scope() == {"wall"}
    assert view.resolve("wall")["visible"] is False
    assert set(view._representation()[0]) == {"door"}


def test_frozen_exclusion_keeps_model_live_and_cursor_independent():
    from .models import _wall

    model, wall = _wall(0)
    cursor = bim.Selection()
    cursor.set(wall)
    view = bim.View()
    view.source = model - cursor()
    live = bim.View(source=model - cursor)
    cursor.set()
    assert not view.source
    assert live.source() == {wall}

    extra = model.create_entity("IfcWall", Representation=wall.Representation)
    bim.update(model)
    assert view.source() == {extra}
    assert live.source() == {wall, extra}
    assert (model & view.source())() == {extra}
    assert (view.source() | model)() == {wall, extra}
    assert (view.source() - model)() == set()
    assert view.source() - extra == set()


def test_snapshots_compose_across_consumers_without_releasing_members():
    changes = []
    cursor = bim.Selection(on_change=changes.append)
    cursor.set("wall", "terrain")
    source = bim.View(source=cursor).source
    rule = bim.presets.hidden.behavior[0] @ (cursor & ["wall", "terrain"])
    snapshots = [cursor(), source(), rule.selection(), changes[0]]
    cursor.set("other")
    for fixed in snapshots:
        assert isinstance(fixed, frozenset)
        assert fixed - "terrain" == {"wall"}
        assert ("wall", "door") - fixed == {"door"}
        assert (fixed & ["wall"]) | ("door",) == {"wall", "door"}
        assert (e for e in ["wall"]) & fixed == {"wall"}
        assert (fixed | cursor)() == {"wall", "terrain", "other"}
        assert (cursor - fixed)() == {"other"}
        assert hash(fixed) == hash(frozenset(fixed))


def test_snapshot_keeps_queries_and_nested_expressions_live():
    items = ["roof"]
    cursor = bim.Selection()
    captured = cursor()
    rule = captured | (items.copy, cursor, "wall")
    assert rule() == {"wall", "roof"}
    cursor.set("door")
    items.clear()
    bim.update()
    assert rule() == {"wall", "door"}
    assert not captured
