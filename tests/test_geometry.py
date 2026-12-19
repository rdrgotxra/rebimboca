# [Estudo] O registro de chamadas ao importador distingue uma consulta
# [Estudo] ao acervo de uma nova triangulação. As referências fracas
# [Estudo] permitem verificar a liberação dos dados.
"""Exercise shared IFC storage without creating a viewport."""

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


def test_only_presentation_requests_missing_included_geometry(calls):
    model, wall = _wall(0)
    extra = model.create_entity(
        "IfcWall", GlobalId="1" * 22, Representation=wall.Representation
    )
    left = bim.View(source=model, exclude=extra)
    right = bim.View()
    right.source = model
    left.resolve(wall)
    right.explain(extra)
    assert calls == []
    shapes = left._geometry.shapes(left.exclude)
    assert set(shapes) == {wall}
    assert calls == [{wall}]
    assert right._geometry.shapes(right.exclude)[wall] is shapes[wall]
    del left.exclude
    assert left._geometry.shapes(left.exclude)[extra] is not None
    assert calls == [{wall}, {extra}]


def test_last_interested_view_releases_the_store():
    model, wall = _wall(0)
    a = bim.View(source=model)
    b = bim.View(source=wall)
    store = weakref.ref(_geometry._stores[model])
    positions = weakref.ref(a._geometry.shapes()[wall][None][0])
    del a
    gc.collect()
    assert store() is not None
    assert positions() is b._geometry.shapes()[wall][None][0]
    del b.source
    gc.collect()
    assert store() is positions() is None
    assert model not in _geometry._stores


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

    def fail(elements):
        raise RuntimeError("tessellation failed")

    with monkeypatch.context() as patch:
        patch.setattr(_ifc, "triangulate", fail)
        bim.update(model)
        with pytest.raises(RuntimeError, match="tessellation"):
            view._geometry.shapes()
        assert view.source == {wall}
    assert view._geometry.shapes()[wall] is not old
