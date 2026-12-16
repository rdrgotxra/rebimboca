"""Verify the Model contract and the shared model registry."""

import numpy as np
import pytest

import rebimboca as bim


def _triangle(element=0):
    positions = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
    indices = np.array([[0, 1, 2]], dtype=np.uint32)
    element_ids = np.array([element], dtype=np.int32)
    return bim.Model(positions, indices, element_ids)


def test_model_normalizes_arrays_and_summarizes_itself():
    model = _triangle(7)
    assert model.positions.dtype == np.float32
    assert model.indices.dtype == np.uint32
    assert model.element_ids.dtype == np.int32
    assert model.normals is None
    assert repr(model) == "Model(1 triangles, 3 vertices, 1 elements)"


def test_model_validates_shapes_and_bounds():
    positions = np.zeros((3, 3), np.float32)
    with pytest.raises(ValueError):
        bim.Model(positions, [[0, 1, 3]], [0])
    with pytest.raises(ValueError):
        bim.Model(positions, [[0, 1, 2]], [0, 1])
    with pytest.raises(ValueError):
        bim.Model(positions, [[0, 1]], [0])
    with pytest.raises(ValueError):
        bim.Model(
            positions,
            [[0, 1, 2]],
            [0],
            normals=[[0, 0, 1]],
        )


def test_models_registry_tracks_by_identity():
    first, second = _triangle(), _triangle(1)
    bim.models.add(first, second)
    assert len(bim.models) == 2
    assert first in bim.models and second in bim.models
    assert list(bim.models) == [first, second]
    bim.models.remove(first)
    assert first not in bim.models and len(bim.models) == 1
    with pytest.raises(KeyError):
        bim.models.remove(first)
    bim.models.clear()
    assert len(bim.models) == 0


def test_models_rejects_foreign_values():
    with pytest.raises(TypeError):
        bim.models.add(object())
