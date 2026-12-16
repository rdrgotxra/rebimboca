"""Exercise mesh reconciliation from models and resolved rules."""

import numpy as np

import rebimboca as bim
from rebimboca._graphics import Graphics


def _mesh():
    positions = np.array(
        [
            [0, 0, 0],
            [1, 0, 0],
            [1, 1, 0],
            [0, 1, 0],
            [2, 0, 0],
            [3, 0, 0],
            [3, 1, 0],
            [2, 1, 0],
        ],
        dtype=np.float32,
    )
    indices = np.array(
        [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], dtype=np.uint32
    )
    element_ids = np.array([0, 0, 1, 1], dtype=np.int32)
    return bim.Model(positions, indices, element_ids)


def _state(graphics):
    return sorted(
        (mesh.geometry.indices.nitems, round(mesh.material.opacity, 3))
        for mesh in graphics.group.children
    )


def test_graphics_folds_visibility_and_opacity_per_element():
    model = _mesh()
    graphics = Graphics()
    assert graphics.sync([model], ()) is True
    assert _state(graphics) == [(4, 1.0)]
    assert graphics.sync([model], ()) is False

    hidden = ((frozenset({1}), {"visible": False}),)
    assert graphics.sync([model], hidden) is True
    assert _state(graphics) == [(2, 1.0)]

    ghost = ((frozenset({0}), {"opacity": 0.3}),)
    assert graphics.sync([model], ghost) is True
    assert _state(graphics) == [(2, 0.3), (2, 1.0)]

    assert graphics.sync([model], ((None, {"visible": False}),)) is True
    assert _state(graphics) == []


def test_graphics_removes_meshes_when_models_disappear():
    model = _mesh()
    graphics = Graphics()
    graphics.sync([model], ())
    assert _state(graphics) == [(4, 1.0)]
    assert graphics.sync([], ()) is True
    assert _state(graphics) == []
    assert graphics.bounding_sphere() is None


def test_graphics_bounds_follow_the_models():
    model = _mesh()
    graphics = Graphics()
    assert graphics.bounding_sphere() is None
    graphics.sync([model], ())
    bounds = graphics.bounding_sphere()
    assert bounds is not None
    center = tuple(float(value) for value in bounds[:3])
    assert center == (1.5, 0.5, 0.0)
    assert bounds[3] > 0
    graphics.sync([], ())
    assert graphics.bounding_sphere() is None
