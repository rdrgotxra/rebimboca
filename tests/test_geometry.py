"""Exercise shared IFC storage without creating a viewport."""

import gc
import weakref

import pytest

import rebimboca as bim
from rebimboca import _ifc

from .models import _wall


@pytest.fixture
def calls(monkeypatch):
    requests = []
    triangulate = _ifc.triangulate

    def record(model, elements, **kwargs):
        requests.append(frozenset(elements))
        return triangulate(model, elements, **kwargs)

    monkeypatch.setattr(_ifc, "triangulate", record)
    return requests


def test_only_presentation_requests_missing_included_geometry(calls):
    model, wall = _wall(0)
    extra = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    left = bim.View(source=wall)
    right = bim.View()
    right.source = model
    left.resolve(wall)
    right.resolve(extra)
    assert calls == []
    shapes = left._geometry.shapes(left._visible().keys())
    assert set(shapes) == {wall}
    assert calls == [{wall}]
    assert (
        right._geometry.shapes(right._visible().keys())[wall] is shapes[wall]
    )
    left.source = model
    assert left._geometry.shapes(left._visible().keys())[extra] is not None
    assert calls == [{wall}, {extra}]


@pytest.mark.parametrize(
    "mask",
    [
        bim.Style(behavior=bim.presets.hidden.behavior[0]),
        bim.Style(material=bim.Material(opacity=0)),
    ],
)
def test_hidden_products_are_prepared_only_when_revealed(calls, mask):
    model, wall = _wall(0)
    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    view = bim.View(source=model, style=mask)
    try:
        bim.selection.set(wall)
        view.render((64, 64))
        assert wall in view and wall in bim.selection()
        assert calls == []
        view.style = mask @ wall
        view.render((64, 64))
        assert calls == [{other}]
        del view.style
        view.render((64, 64))
        assert calls == [{other}, {wall}]
        view.render((64, 64))
        assert len(calls) == 2
    finally:
        bim.selection.set()


def test_only_a_surface_can_reveal_an_otherwise_hidden_product(calls):
    model, wall = _wall(0)
    other = model.create_entity("IfcWall", Representation=wall.Representation)
    view = bim.View(
        source=model,
        style=bim.Style(
            behavior=(
                bim.presets.hidden.behavior[0],
                bim.presets.visible.behavior[0] @ wall,
            )
        ),
    )
    view._representation()
    assert calls == [{wall}]
    candidate = bim.presets.visible.behavior[0] @ "glass"
    view.style = bim.Style(
        behavior=(candidate, bim.presets.hidden.behavior[0])
    )
    assert not view._visible()
    view.style = bim.Style(
        behavior=(bim.presets.hidden.behavior[0], candidate @ other)
    )
    assert set(view._visible()) == {other}


def test_shared_reveal_only_visits_each_definite_and_possible_path_once():
    reveal = bim.Behavior(visible=True)
    shared = bim.Style(behavior=(reveal @ "glass", reveal))
    for _ in range(32):
        shared = bim.Style(shared, shared)
    view = bim.View(
        source="wall",
        style=bim.Style(
            shared,
            bim.Style(behavior=bim.presets.hidden.behavior[0]),
            shared @ "glass",
        ),
    )
    group = view._visible()["wall"]
    assert group.for_surface("frame") == ({"visible": False}, None)
    assert group.for_surface("glass") == ({"visible": True}, {"visible": True})


def test_last_interested_view_releases_the_store():
    model, wall = _wall(0)
    a = bim.View(source=model)
    b = bim.View(source=wall)
    store = weakref.ref(_ifc._stores[model])
    positions = weakref.ref(
        a._geometry.shapes()[wall][None].geometry.positions
    )
    del a
    gc.collect()
    assert store() is not None
    assert positions() is b._geometry.shapes()[wall][None].geometry.positions
    del b.source
    gc.collect()
    assert store() is positions() is None
    assert model not in _ifc._stores


def test_update_rebuilds_only_interested_sources_once(calls):
    model, wall = _wall(0)
    other, column = _wall(1)
    a = bim.View(source=(model, other))
    b = bim.View(source=wall)
    old = a._geometry.shapes()[wall]
    unchanged = a._geometry.shapes()[column]
    extra = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    calls.clear()
    bim.update(model)
    assert calls == []
    assert extra in a and extra not in b
    assert a._geometry.shapes()[column] is unchanged
    assert a._geometry.shapes()[wall] is not old
    assert a._geometry.shapes()[wall] is b._geometry.shapes()[wall]
    assert calls == [{wall, extra}]


def test_negative_result_is_shared_until_update(calls):
    model, wall = _wall(0)
    body = wall.Representation
    wall.Representation = None
    a = bim.View(source=wall)
    b = bim.View(source=wall)
    assert a._geometry.shapes()[wall] is b._geometry.shapes()[wall] is None
    assert calls == [{wall}]
    wall.Representation = body
    bim.update(model)
    assert calls == [{wall}]
    assert a._geometry.shapes()[wall] is not None
    assert a._geometry.shapes()[wall] is b._geometry.shapes()[wall]
    assert calls == [{wall}, {wall}]


def test_failed_request_is_retried_without_losing_source(monkeypatch):
    model, wall = _wall(0)
    view = bim.View(source=model)
    old = view._geometry.shapes()[wall]
    model.by_type("IfcExtrudedAreaSolid")[0].Depth *= 2

    def fail(model, elements, **kwargs):
        raise RuntimeError("tessellation failed")

    with monkeypatch.context() as patch:
        patch.setattr(_ifc, "triangulate", fail)
        bim.update(model)
        with pytest.raises(RuntimeError, match="tessellation"):
            view._geometry.shapes()
        assert view.source() == {wall}
    assert view._geometry.shapes()[wall] is not old


def test_unchanged_update_reuses_shapes_and_direct_edits_rebuild(calls):
    model, wall = _wall(0)
    view = bim.View(model)
    old = view._geometry.shapes()[wall]
    view.update()
    bim.update(model)
    bim.update()
    assert view._geometry.shapes()[wall] is old
    assert calls == [{wall}]
    model.by_type("IfcExtrudedAreaSolid")[0].Depth *= 2
    view.update()
    new = view._geometry.shapes()[wall]
    assert new[None].positions()[:, 2].max() == pytest.approx(7)
    assert calls == [{wall}, {wall}]


def test_mixed_revisions_cannot_hide_a_shared_geometry_edit(calls):
    model, wall = _wall(0)
    peer = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    a, b = bim.View(wall), bim.View(peer)
    old = a._geometry.shapes()[wall]
    model.by_type("IfcExtrudedAreaSolid")[0].Depth *= 2
    b._geometry.shapes()
    b.update()
    assert a._geometry.shapes()[wall] is not old
    assert calls == [{wall}, {peer}, {wall}]
