"""Exercise shared IFC storage without creating a viewport."""

import gc
import weakref

import pytest

import rebimboca.console as bim
from rebimboca import _ifc, _store

from .test_ifc import _wall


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
    left = bim.View(source=model, exclude=extra)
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
    del left.exclude
    assert left._geometry.shapes(left._visible().keys())[extra] is not None
    assert calls == [{wall}, {extra}]


@pytest.mark.parametrize("mask", [bim.presets.hidden, bim.Style(opacity=0)])
def test_hidden_products_are_prepared_only_when_revealed(calls, mask):
    model, wall = _wall(0)
    other = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    view = bim.View(source=model, overlay=mask)
    try:
        bim.session.select(wall)
        view.render((64, 64))
        assert wall in view and wall in bim.session.selection()
        assert calls == []
        view.overlay = mask @ wall
        view.render((64, 64))
        assert calls == [{other}]
        del view.overlay
        view.render((64, 64))
        assert calls == [{other}, {wall}]
        view.render((64, 64))
        assert len(calls) == 2
    finally:
        bim.session.select()


def test_last_interested_view_releases_the_store():
    model, wall = _wall(0)
    a = bim.View(source=model)
    b = bim.View(source=wall)
    store = weakref.ref(_store._stores[model])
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
    assert model not in _store._stores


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
    bim.session.update(model)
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
    bim.session.update(model)
    assert calls == [{wall}]
    assert a._geometry.shapes()[wall] is not None
    assert a._geometry.shapes()[wall] is b._geometry.shapes()[wall]
    assert calls == [{wall}, {wall}]


def test_failed_request_is_retried_without_losing_source(monkeypatch):
    model, wall = _wall(0)
    view = bim.View(source=model)
    old = view._geometry.shapes()[wall]

    def fail(model, elements, **kwargs):
        raise RuntimeError("tessellation failed")

    with monkeypatch.context() as patch:
        patch.setattr(_ifc, "triangulate", fail)
        bim.session.update(model)
        with pytest.raises(RuntimeError, match="tessellation"):
            view._geometry.shapes()
        assert view.source == {wall}
    assert view._geometry.shapes()[wall] is not old
