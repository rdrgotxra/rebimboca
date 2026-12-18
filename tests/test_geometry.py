"""Exercise synchronous IFC preparation without creating a viewport."""

import gc
import weakref

import pytest

import rebimboca as bim
from rebimboca import _geometry, _ifc

from .test_ifc import _wall


@pytest.fixture
def calls(monkeypatch):
    requests = []
    triangulate = _ifc.triangulate

    def record(elements):
        requests.append(frozenset(elements))
        return triangulate(elements)

    monkeypatch.setattr(_ifc, "triangulate", record)
    return requests


def test_source_prepares_only_missing_geometry_before_show(calls):
    model, wall = _wall(0)
    extra = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    left = bim.View(source=wall, exclude=wall)
    assert calls == [{wall}]
    shape = left._geometry.shapes[wall]
    assert shape is not None
    right = bim.View()
    right.source = model
    assert calls == [{wall}, {extra}]
    assert right._geometry.shapes[wall] is shape
    assert extra not in left._geometry.shapes
    left.exclude = ()
    left.overlay = bim.hidden
    left.source = model
    assert left._viewport is right._viewport is None
    assert len(calls) == 2


def test_last_interested_view_releases_the_store():
    model, wall = _wall(0)
    a = bim.View(source=model)
    b = bim.View(source=wall)
    store = weakref.ref(_geometry._stores[model])
    positions = weakref.ref(a._geometry.shapes[wall][0])
    del a
    gc.collect()
    assert store() is not None
    assert positions() is b._geometry.shapes[wall][0]
    del b.source
    gc.collect()
    assert store() is positions() is None
    assert model not in _geometry._stores


def test_update_rebuilds_only_interested_sources_once(calls):
    model, wall = _wall(0)
    other, column = _wall(1)
    a = bim.View(source=(model, other))
    b = bim.View(source=wall)
    old = a._geometry.shapes[wall]
    unchanged = a._geometry.shapes[column]
    extra = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    calls.clear()
    bim.update(model)
    assert calls == [{wall, extra}]
    assert extra in a and extra not in b
    assert a._geometry.shapes[column] is unchanged
    assert a._geometry.shapes[wall] is not old
    assert a._geometry.shapes[wall] is b._geometry.shapes[wall]


def test_negative_result_is_shared_until_update(calls):
    model, wall = _wall(0)
    body = wall.Representation
    wall.Representation = None
    a = bim.View(source=wall)
    b = bim.View(source=wall)
    assert a._geometry.shapes[wall] is b._geometry.shapes[wall] is None
    assert calls == [{wall}]
    wall.Representation = body
    bim.update(model)
    assert calls == [{wall}, {wall}]
    assert a._geometry.shapes[wall] is not None
    assert a._geometry.shapes[wall] is b._geometry.shapes[wall]


def test_failure_keeps_the_previous_source_and_store(monkeypatch):
    model, wall = _wall(0)
    other, _ = _wall(1)
    a = bim.View(source=model)
    old = a._geometry.shapes[wall]

    def fail(elements):
        raise RuntimeError("tessellation failed")

    monkeypatch.setattr(_ifc, "triangulate", fail)
    with pytest.raises(RuntimeError):
        a.source = other
    assert a.source == {wall}
    assert model in a._models
    with pytest.raises(RuntimeError):
        bim.update(model)
    assert a._geometry.shapes[wall] is old
    assert bim.View(source=wall)._geometry.shapes[wall] is old


def test_failed_second_index_does_not_publish_a_partial_update(monkeypatch):
    model, wall = _wall(0)
    a = bim.View(source=model)
    b = bim.View(source=wall)
    old = a._geometry.shapes[wall]
    geometry = _geometry.Geometry
    built = []

    def fail_second(source, registry):
        if built:
            raise RuntimeError("second index failed")
        built.append(geometry(source, registry))
        return built[0]

    monkeypatch.setattr(_geometry, "Geometry", fail_second)
    with pytest.raises(RuntimeError, match="second index"):
        bim.update(model)
    assert a._geometry.shapes[wall] is b._geometry.shapes[wall] is old
    assert bim.View(source=model)._geometry.shapes[wall] is old
