"""Shared test fixtures."""

import pytest

import rebimboca as bim


@pytest.fixture(autouse=True)
def empty_models():
    bim.models.clear()
    bim.models._observers.clear()
    yield
    bim.models._observers.clear()
    bim.models.clear()
