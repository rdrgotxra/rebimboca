"""Exercise general and targeted updates with linked selections."""

import asyncio
import gc
import weakref
from collections import Counter
from unittest.mock import ANY, Mock

import numpy as np
import pytest
from ifcopenshell.api import geometry
from rendercanvas.offscreen import RenderCanvas

import rebimboca as bim
from rebimboca import _ifc, _viewport
from rebimboca._selection import _Source

from .models import _wall


def test_query_cannot_publish_cursor_selection_during_update():
    original = bim.selection()
    armed = False

    def query():
        if armed:
            bim.selection.set("unexpected")
        return ["wall"]

    walls = _Source(query)
    armed = True
    with pytest.raises(RuntimeError, match="select"):
        bim.update()
    assert bim.selection() == original
    assert walls() == {"wall"}
    armed = False
    bim.update()


def test_task_spawned_by_query_reads_latest_published_selection():
    async def run():
        tasks = []

        async def later():
            return group()

        def query():
            if value == 1:
                tasks.append(asyncio.create_task(later()))
            return [value]

        value = 0
        group = _Source(query)
        value = 1
        bim.update()
        value = 2
        bim.update()
        assert await tasks[0] == group() == {2}

    asyncio.run(run())


def test_optional_selection_shares_one_initial_query_and_each_update():
    query = Mock(return_value=["wall"])
    walls = _Source(query)
    rule = bim.presets.ghost @ walls
    a = bim.View(source=walls)
    b = bim.View(
        source=["wall", "door"], style=bim.presets.ghost @ rule.selection
    )
    frozen = bim.presets.hidden.behavior[0] @ walls()
    assert rule.selection is walls
    assert walls() is a.source()
    assert b.style[0].selection is walls
    assert "wall" in walls
    query.assert_called_once_with()

    query.return_value = ["door"]
    bim.update()
    assert query.call_count == 2
    assert walls() is a.source()
    assert b.style[0].selection is walls
    assert walls() == {"door"}
    assert rule.resolve("door") == bim.presets.ghost.resolve("door")
    assert frozen.selection() == {"wall"}


def test_implicit_selection_can_be_reused_without_another_query():
    query = Mock(return_value=["wall"])
    rule = bim.presets.ghost @ query
    assert isinstance(rule.selection, _Source)
    other = bim.presets.hidden.behavior[0] @ rule.selection
    assert other.selection is rule.selection
    assert bim.View(source=rule.selection).source() == {"wall"}
    query.assert_called_once_with()


def test_nested_selection_tracks_cursor_and_queries_in_the_same_cycle():
    query = Mock(return_value=["wall"])
    try:
        bim.selection.set("wall")
        rule = bim.presets.ghost @ query @ bim.selection
        view = bim.View(source=("door", rule.selections[0] & bim.selection))
        assert view.source() == {"wall", "door"}
        bim.selection.set("column")
        assert view.source() == {"door"}
        query.assert_called_once_with()
        query.return_value = ["column"]
        bim.update()
        assert view.source() == {"column", "door"}
        assert query.call_count == 2
    finally:
        bim.selection.set()


def test_deep_restrictions_keep_shared_results_and_live_cursor():
    query = Mock(return_value=["wall"])
    shared = _Source(query)
    allowed = _Source(["wall", "door"])
    middle = shared & bim.selection
    scope = middle
    for _ in range(1500):
        scope = scope & allowed
    rule = bim.presets.ghost @ scope
    # Resolve the deepest node first, regardless of registry order.
    from rebimboca._selection import _Cycle

    try:
        bim.selection.set("door")
        query.assert_called_once_with()
        assert not rule.selection()
        query.return_value = ["door"]
        assert _Cycle().resolve(rule.selection) == {"door"}
        assert not middle() and not rule.selection()
        query.reset_mock()
        bim.update()
        query.assert_called_once_with()
        assert shared() == middle() == rule.selection() == {"door"}
        bim.selection.set()
        assert not rule.selection()
        query.assert_called_once_with()
    finally:
        bim.selection.set()


def test_indirect_query_reads_this_cycle_without_early_publication():
    query = Mock(return_value=["wall"])
    group = _Source(query)
    direct = bim.View(source=group)
    indirect = bim.View(source=lambda: group())
    nested = _Source(lambda: [group])
    fail = False

    def filtered():
        if "door" in group and fail:
            raise ValueError("cancel")
        return [key for key in group() if key == "door"]

    doors = _Source(filtered)
    query.assert_called_once_with()
    fail = True
    query.return_value = ["door"]
    with pytest.raises(ValueError, match="cancel"):
        bim.update()
    assert (
        group() == direct.source() == indirect.source() == nested() == {"wall"}
    )
    assert not doors()
    fail = False
    bim.update()
    assert query.call_count == 3
    assert (
        group() == direct.source() == indirect.source() == nested() == doors()
    )
    assert doors() == {"door"}


def test_cyclic_selection_query_fails_without_poisoning_future_updates():
    dependency = ["wall"]
    group = _Source(lambda: dependency)
    dependency = group
    with pytest.raises(ValueError, match="cyclic selection query"):
        bim.update()
    assert group() == {"wall"}
    dependency = ["door"]
    bim.update()
    assert group() == {"door"}


def test_active_selection_preserves_identity_across_clicks_and_updates():
    active = bim.selection
    assert isinstance(active, bim.Selection)
    assert not hasattr(bim, "selected")
    rule = bim.presets.ghost @ active
    assert rule.selection is active
    view = bim.View(source=active)
    other = bim.View(source=["wall", "door"], style=bim.presets.ghost @ active)
    try:
        bim.selection.set("wall")
        fixed = active()
        bim.selection.set("door")
        bim.update()
        assert bim.selection is active
        assert active() is view.source() is other.style[0].selection()
        assert fixed == {"wall"}
        assert "door" in active and "wall" not in active
        assert rule.resolve("door") == bim.presets.ghost.resolve("door")
        bim.selection.set()
        assert (
            not active() and not view.source and not other.style[0].selection()
        )
    finally:
        bim.selection.set()


def test_live_selection_reuses_other_queries_and_preserves_snapshots():
    query = Mock(return_value=["a", "b"])
    try:
        bim.selection.set("a")
        fixed = bim.presets.hidden.behavior[0] @ bim.selection()
        linked = bim.presets.ghost @ query @ bim.selection
        mixed = (
            bim.presets.hidden.behavior[0]
            @ (query, bim.selection)
            @ ("a", "c")
        )
        live = linked.selections[0] & linked.selections[1]
        combined = mixed.selections[0] & mixed.selections[1]
        view = bim.View(source=bim.selection)
        other = bim.View(
            source=query,
            style=bim.Style(
                behavior=bim.presets.hidden.behavior[0] @ bim.selection
            ),
        )
        query.reset_mock()
        bim.selection.set("b", "c")
        assert view.source() == {"b", "c"}
        assert other.resolve("a") == {}
        assert other.resolve("b") == {"visible": False}
        assert fixed.selection() == {"a"}
        assert live() == {"b"}
        assert combined() == {"a", "c"}
        query.assert_not_called()
        query.return_value = ["c"]
        bim.update()
        query.assert_called_once_with()
        assert live() == combined() == {"c"}
        bim.selection.set()
        assert not live() and not view.source
        assert combined() == {"c"}
    finally:
        bim.selection.set()


def extra_wall(model, wall):
    return model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )


@pytest.mark.parametrize("targeted", [False, True])
def test_all_geometry_bindings_are_current_before_first_draw(targeted):
    first, wall = _wall(0)
    second, column = _wall(4)
    items = [wall]
    views = [bim.View(source=lambda: items) for _ in range(2)]
    closed = bim.View(source=lambda: items)
    drawn = []

    def draw(view, *, view_only):
        assert not view_only
        for peer in (*views, closed):
            assert peer.source() == {column}
            assert set(peer._geometry.files) == {second}
        drawn.append(view)

    ports = [Mock() for view in views]
    for view, port in zip(views, ports, strict=True):
        view._presentations.add(port)
        port.update.side_effect = draw
    try:
        items[:] = [column]
        if targeted:
            bim.update(first)
        else:
            bim.update()
        assert len(drawn) == 2 and set(drawn) == set(views)
        for port in ports:
            port.reset_framing.assert_called_once_with()
    finally:
        for view in views:
            view._presentations.clear()


def test_file_invalidation_depends_on_all_live_queries():
    model, wall = _wall(0)
    view = bim.View(source=model)
    original = view._geometry.shapes()[wall]
    query = Mock(return_value=["other"])
    independent = bim.presets.hidden.behavior[0] @ query
    wall.Name = "Changed"
    query.side_effect = ValueError("unrelated query failed")
    with pytest.raises(ValueError, match="unrelated query"):
        bim.update(model)
    assert view._geometry.shapes()[wall] is original
    assert independent.selection() == {"other"}
    query.side_effect = None
    bim.update(model)
    assert view._geometry.shapes()[wall] is not original


def test_general_update_shares_calls_and_keeps_explicit_choices():
    model, first = _wall(0)
    calls = []

    def walls():
        calls.append(1)
        return iter(model.by_type("IfcWall"))

    manual = list(model.by_type("IfcWall"))
    fixed = bim.presets.ghost @ manual
    study = bim.presets.ghost @ walls
    alone = bim.presets.hidden.behavior[0] @ walls
    view = bim.View(source=(walls, "key"), style=study)
    other = bim.View(source=walls)
    manual.clear()
    second = extra_wall(model, first)
    calls.clear()
    bim.update()
    assert calls == [1]
    assert fixed.selection() == {first}
    assert view.source() == {first, second, "key"}
    assert alone.selection() == study.selection() == other.source()
    assert other.source() == {first, second}
    assert view.resolve(first) == bim.presets.ghost.resolve(first)
    assert calls == [1]


def test_each_file_expands_once_for_sources_and_standalone_styles(
    monkeypatch,
):
    model, first = _wall(0)
    view = bim.View(source=model)
    study = bim.presets.ghost @ model
    second_file, column = _wall(4)
    other = bim.View(source=(model, first, second_file))
    second = extra_wall(model, first)
    products = Mock(wraps=_ifc.products)
    monkeypatch.setattr(_ifc, "products", products)
    bim.update(model, model)
    counts = Counter(call.args[0] for call in products.call_args_list)
    assert counts[model] == counts[second_file] == 1
    assert set(counts.values()) == {1}
    assert view.source() == study.selection()
    assert other.source() == study.selection() | {column}
    assert study.selection() == {first, second}


def test_intersection_can_grow_again_and_survives_specialization():
    left, right = ["a"], ["b"]
    parent = bim.presets.ghost @ (lambda: left)
    child = parent @ (lambda: right)
    specialized = bim.Style(child, material=bim.Material(opacity=0.5)) @ (
        lambda: right
    )
    assert not child.resolve("b")
    left.append("b")
    bim.update()
    assert parent.selection() == {"a", "b"}
    assert specialized.resolve("b") == {
        **bim.presets.ghost.resolve("b"),
        "opacity": 0.5,
    }
    assert child.resolve("b") == bim.presets.ghost.resolve("b")
    right.clear()
    bim.update()
    assert not specialized.selection()


def test_failure_does_not_publish_partial_results_or_invalidate_geometry():
    model, wall = _wall(0)
    keys = ["a"]
    fail = False

    def query():
        if fail:
            raise ValueError("invalid study")
        return keys

    view = bim.View(
        source=(model, lambda: keys), style=bim.presets.ghost @ query
    )
    shape = view._geometry.shapes()[wall]
    keys.append("b")
    fail = True
    with pytest.raises(ValueError, match="invalid study") as error:
        bim.update()
    assert any(query.__qualname__ in note for note in error.value.__notes__)
    assert "b" not in view.source and "b" not in view.style[0].selection()
    assert view._geometry.shapes()[wall] is shape
    fail = False
    bim.update()
    assert "b" in view.source and "b" in view.style[0].selection()


def test_replacing_equal_snapshots_releases_queries():
    query = Mock(return_value=["a"])
    view = bim.View(source=query)
    study = bim.presets.ghost @ query
    reference = weakref.ref(query)
    view.source = view.source()
    del query, study
    gc.collect()
    assert reference() is None
    bim.update()
    assert view.source() == {"a"}


def test_targeted_update_refreshes_queries_across_files_once(monkeypatch):
    def fake_show(view, size):
        port = Mock()
        view._presentations.add(port)
        return port

    monkeypatch.setattr(_viewport, "show", fake_show)
    model, wall = _wall(0)
    other, column = _wall(1)
    keys = []
    view = bim.View(
        source=other,
        style=bim.Style(
            behavior=bim.presets.hidden.behavior[0] @ (lambda: keys)
        ),
    )
    both = bim.View(source=(model, other))
    before = both._geometry.shapes()
    first_port = view.show()
    both_port = both.show()
    try:
        keys.append(column)
        wall.Name = column.Name = "Changed"
        bim.update(model)
        assert view.resolve(column) == {"visible": False}
        first_port.update.assert_called_once_with(view, view_only=False)
        both_port.reset_framing.assert_not_called()
        assert both._geometry.shapes()[column] is before[column]
        assert both._geometry.shapes()[wall] is not before[wall]
        both_port.reset_mock()
        bim.update(model, other)
        both_port.update.assert_called_once_with(both, view_only=False)
        both_port.reset_framing.assert_called_once_with()
        assert both._geometry.shapes()[column] is not before[column]
    finally:
        view.close()
        both.close()


def test_targeted_update_invalidates_consumer_files():
    model_a, wall_a = _wall(0)
    model_b, wall_b = _wall(4)
    items = [wall_a]
    shared = bim.presets.ghost @ (lambda: items)
    target = bim.View(source=model_a, style=shared)
    consumer = bim.View(source=shared.selection)
    prepared = bim.View(source=model_b)
    old = prepared._geometry.shapes()[wall_b]
    matrix = np.eye(4)
    matrix[:3, 3] = (100, -2, 1)
    geometry.edit_object_placement(model_b, product=wall_b, matrix=matrix)
    items[:] = [wall_b]
    target.update()
    assert consumer.source() == {wall_b}
    new = consumer._geometry.shapes()[wall_b]
    assert new is not old
    assert new[None].positions()[:, 0].min() == pytest.approx(100)


def test_invalid_argument_rejected_before_queries():
    model, _ = _wall(0)
    query = Mock(return_value=[])
    view = bim.View(source=query)
    query.reset_mock()
    with pytest.raises(TypeError):
        bim.update(model, "file.ifc")
    query.assert_not_called()
    assert not view.source


def test_offscreen_update_reuses_shared_shapes_and_defers_closed_files(
    monkeypatch,
):
    monkeypatch.setattr(_viewport, "RenderCanvas", RenderCanvas)
    monkeypatch.setattr(_viewport.loop, "run", lambda: None)
    a, wall = _wall(0)
    b, other = _wall(4)
    hidden = []
    first = bim.View(
        source=a,
        style=bim.Style(
            behavior=bim.presets.hidden.behavior[0] @ (lambda: hidden)
        ),
    )
    second = bim.View(source=wall)
    closed = bim.View(source=b)
    try:
        first.show()
        second.show()
        old = closed._geometry.shapes()[other]
        tri = Mock(wraps=_ifc.triangulate)
        monkeypatch.setattr(_ifc, "triangulate", tri)
        hidden.append(wall)
        wall.Name = other.Name = "Changed"
        bim.update()
        tri.assert_called_once_with(
            a, {wall}, pool=second._geometry.files[a][0].pool, progress=ANY
        )
        assert not _viewport._windows[first]._layout.group.children
        assert _viewport._windows[second]._layout.group.children
        assert closed._geometry.shapes()[other] is not old
        assert tri.call_count == 2
    finally:
        first.close()
        second.close()


def test_bound_method_runs_once_and_its_generator_is_shared():
    class Query:
        calls = 0

        def walls(self):
            self.calls += 1
            yield self.calls

    query = Query()
    style = bim.presets.hidden.behavior[0] @ query.walls
    view = bim.View(source=query.walls, style=bim.Style(behavior=style))
    query.calls = 0
    bim.update()
    assert query.calls == 1
    assert view.source() == style.selection() == {1}


def test_nested_update_fails_without_publishing_or_blocking_retry():
    nested = False

    def query():
        if nested:
            bim.update()
        return "wall"

    view = bim.View(source=query)
    nested = True
    with pytest.raises(RuntimeError, match="during an update"):
        bim.update()
    nested = False
    bim.update()
    assert view.source() == {"wall"}


def test_direct_and_queried_files_use_same_products_on_targeted_update():
    a, _ = _wall(0)
    b, wall = _wall(1)
    direct = bim.View(source=b)
    linked = bim.View(source=lambda: b)
    extra = extra_wall(b, wall)
    bim.update(a)
    assert direct.source() == linked.source() == {wall, extra}


def test_global_update_follows_live_bindings_and_skips_snapshots():
    query = Mock(return_value=["wall"])
    other = Mock(return_value=["floor"])
    a = bim.View(source=query)
    b = bim.View(style=bim.presets.ghost @ query)
    rule = bim.presets.hidden.behavior[0] @ query @ ["door"]
    c = bim.View(source=["door"], style=bim.Style(behavior=rule))
    fixed = bim.View(source=query())
    independent = bim.View(source=other)
    detached = bim.presets.ghost @ query
    query.reset_mock()
    query.return_value = ["door"]
    query.assert_not_called()
    bim.update()
    query.assert_called_once_with()
    assert other.call_count == 2
    assert (
        a.source()
        == b.style[0].selection()
        == detached.selection()
        == {"door"}
    )
    assert c.resolve("door") == {"visible": False}
    assert fixed.source() == {"wall"} and independent.source() == {"floor"}
    del c.style
    assert c.resolve("door") == {}


def test_builtin_bound_method_is_recognized_as_query():
    items = ["a"]
    view = bim.View(source=items.copy)
    items.append("b")
    view.update()
    assert view.source() == {"a", "b"}


def test_bound_methods_distinguish_instances_in_one_cycle():
    class Model:
        elements = ("wall",)

        def walls(self):
            return self.elements

    first, second = Model(), Model()
    a = bim.View(source=first.walls)
    b = bim.View(source=second.walls)
    first.elements = ("new",)
    second.elements = ("other",)
    a.update()
    assert a.source() == {"new"} and b.source() == {"wall"}
    bim.update()
    assert a.source() == {"new"} and b.source() == {"other"}


def test_interactive_selection_is_the_only_public_selection_class():
    assert not hasattr(bim, "ActiveSelection")
    assert not hasattr(bim, "select")
    assert not hasattr(bim.Selection, "clear")
    changes = []
    focus = bim.Selection(on_change=changes.append)
    detail = bim.View(source=focus)
    focus.set("door", "wall")
    assert detail.source() == {"door", "wall"}
    focus.set()
    assert not detail.source
    assert changes == [{"door", "wall"}, set()]


def test_update_scopes_queries_once_per_cycle():
    query = Mock(return_value=["w"])
    a = bim.View(source=query)
    b = bim.View(source=query)
    query.reset_mock()
    bim.update()
    query.assert_called_once_with()
    assert a.source() == b.source() == {"w"}
    assert a.update() is None


def test_update_explicit_view_stays_scoped():
    first = Mock(return_value=["a"])
    second = Mock(return_value=["b"])
    a = bim.View(source=first)
    b = bim.View(source=second)
    first.reset_mock()
    second.reset_mock()
    a.update()
    first.assert_called_once_with()
    second.assert_not_called()
    assert b.source() == {"b"}


def test_view_update_refreshes_linked_inputs_but_skips_unrelated_queries():
    query = Mock(return_value=["wall"])
    unrelated = Mock(return_value=["roof"])
    rule = bim.presets.ghost @ query
    scope = rule.selection - {"roof"}
    owner = bim.View(source=scope, style=rule)
    peer = bim.View(source=scope)
    other = bim.View(source=unrelated)
    query.reset_mock()
    unrelated.reset_mock()
    query.return_value = ["door", "roof"]
    owner.update()
    query.assert_called_once_with()
    unrelated.assert_not_called()
    assert owner.source() == peer.source() == {"door"}
    assert other.source() == {"roof"}


def test_query_only_update_preserves_cached_geometry():
    model, wall = _wall(0)
    query = Mock(return_value=[wall])
    rule = bim.presets.ghost @ query
    view = bim.View(source=model, style=rule)
    study = bim.View(style=rule)
    old = view._geometry.shapes()[wall]
    query.return_value = []
    study.update()
    assert not rule.selection()
    assert view._geometry.shapes()[wall] is old


def test_shared_model_update_refreshes_all_live_views():
    model, _ = _wall(0)
    first = bim.View(source=model, selection=bim.Selection())
    second = bim.View(source=model)
    first_port, second_port = Mock(), Mock()
    first._presentations.add(first_port)
    second._presentations.add(second_port)
    try:
        bim.update(model)
        first_port.update.assert_called_once()
        second_port.update.assert_called_once()
    finally:
        first._presentations.clear()
        second._presentations.clear()


def test_query_reading_composed_view_source_sees_staged_inputs():
    items = ["wall"]
    group = _Source(items.copy)
    view = bim.View(source=group - {"roof"})
    derived = _Source(lambda: view.source)
    items[:] = ["door", "roof"]
    bim.View(source=derived).update()
    assert view.source() == derived() == {"door"}


def test_unchanged_scope_preserves_unrelated_geometry_and_framing():
    model, wall = _wall(0)
    items = ["outside"]
    group = _Source(items.copy)
    target = bim.View(source=group)
    consumer = bim.View(
        source=(wall, group & {wall}),
        style=bim.Style(
            behavior=bim.presets.hidden.behavior[0] @ (group & {wall})
        ),
    )
    peer = bim.View(source=model)
    port = Mock()
    peer._presentations.add(port)
    shape = peer._geometry.shapes()[wall]
    items[:] = ["elsewhere"]
    target.update()
    assert consumer.source() == {wall}
    assert peer._geometry.shapes()[wall] is shape
    port.reset_framing.assert_not_called()
    port.update.assert_not_called()


def test_failed_query_cannot_bind_pending_members_to_a_view():
    items = ["old"]
    group = _Source(items.copy)
    dest = bim.View()
    created = []

    def query():
        if items == ["new"]:
            assert group() == {"new"}
            dest.source = group
            created.append(bim.View(source=group))
            raise ValueError("cancel")
        return []

    rule = bim.presets.hidden.behavior[0] @ query
    items[:] = ["new"]
    with pytest.raises(ValueError, match="cancel"):
        bim.View(style=bim.Style(behavior=rule)).update()
    assert dest.source() == created[0].source() == group() == {"old"}


def test_explicit_update_shares_source_result_through_draw(monkeypatch):
    items = ["a"]
    source = _Source(items.copy) - {"x"}
    views = [bim.View(source=source) for _ in range(2)]
    ports = [Mock(), Mock()]
    for view, port in zip(views, ports, strict=True):
        view._presentations.add(port)
        port.update.side_effect = lambda v, **kw: v._representation()
    operation = Mock(wraps=source._operation)
    monkeypatch.setattr(source, "_operation", operation)
    items[:] = ["b"]
    views[0].update()
    operation.assert_called_once()
    assert all(v.source() == {"b"} for v in views)


def test_style_change_on_peer_redraws_without_clearing_its_model():
    model, wall = _wall(0)
    items = []
    rule = bim.presets.hidden.behavior[0] @ items.copy
    target = bim.View(style=bim.Style(behavior=rule))
    peer = bim.View(source=model, style=bim.Style(behavior=rule))
    port = Mock()
    peer._presentations.add(port)
    shape = peer._geometry.shapes()[wall]
    items.append(wall)
    target.update()
    assert peer.resolve(wall)["visible"] is False
    port.update.assert_called_once()
    port.reset_framing.assert_not_called()
    assert peer._geometry.shapes()[wall] is shape


def test_cancelled_query_keeps_new_views_bound_to_confirmed_geometry():
    model, old = _wall(0)
    new = model.create_entity("IfcWall")
    items = [old]
    group = (bim.presets.hidden.behavior[0] @ items.copy).selection
    created = []

    def query():
        if items == [new]:
            assert group() == {new}
            created.append(bim.View(source=group))
            created.append(bim.View(source=group - {"excluded"}))
            raise ValueError("cancel")
        return []

    rule = bim.presets.hidden.behavior[0] @ query
    items[:] = [new]
    with pytest.raises(ValueError, match="cancel"):
        bim.View(style=bim.Style(behavior=rule)).update()

    for view in created:
        assert view.source() == {old}
        assert view._geometry.files[model][1] == {old}

    created[0].update()
    for view in created:
        assert view.source() == {new}
        assert view._geometry.files[model][1] == {new}
