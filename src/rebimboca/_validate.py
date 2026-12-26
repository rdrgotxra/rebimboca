"""Validate accepted inputs and return them unchanged."""

from numbers import Real
from re import fullmatch


def opacity(value):
    """Accept real numbers in the unit interval, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError("opacity expects a real number, excluding bool")
    if not 0 <= value <= 1:
        raise ValueError("opacity must be between 0 and 1")
    return value


def color(value):
    """Check a color declaration using pygfx's parser."""
    # Built-in RGB presets should not load pygfx in headless sessions.
    if isinstance(value, str) and fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value

    from pygfx import Color

    if not isinstance(value, (str, tuple, Color)):
        raise TypeError("Expected a color string, tuple or Color")
    Color(value)
    return value


def material(value):
    """Accept a Material, mesh material or surface interpreter."""
    from ._definition import source_of
    from ._material import Material

    if isinstance(value, tuple):
        if not all(isinstance(source_of(v), Material) for v in value):
            raise TypeError("Expected Material contributions")
        return value
    if isinstance(source_of(value), Material):
        return value
    if callable(value):
        return value
    from pygfx import MeshAbstractMaterial

    if not isinstance(value, MeshAbstractMaterial):
        raise TypeError(
            "Expected a Material, mesh material or surface interpreter"
        )
    return value


def name(value):
    """Accept an optional nonblank string name."""
    if value is not None:
        if not isinstance(value, str):
            raise TypeError("Expected a string name")
        if not value.strip():
            raise ValueError("Expected a nonblank name")
    return value


def description(value):
    """Accept optional free-form text."""
    if value is not None and not isinstance(value, str):
        raise TypeError("Expected a string description")
    return value


def contribution(value):
    """Accept a Style or restriction without copying it."""
    from ._definition import source_of
    from ._style import Style

    if not isinstance(source_of(value), Style):
        raise TypeError("Expected a Style or restriction.")
    return value


def selection(value):
    """Accept an interactive Selection cursor."""
    from ._selection import Selection

    if not isinstance(value, Selection):
        raise TypeError("Expected a Selection")
    return value


def view(value):
    """Accept a live View."""
    from ._view import View

    if not isinstance(value, View):
        raise TypeError("Expected a View")
    return value


def camera(value):
    """Accept a Camera or None."""
    if value is None:
        return None
    from ._camera import Camera

    if not isinstance(value, Camera):
        raise TypeError("Expected a Camera")
    return value


def callback(value):
    """Accept an optional callable callback."""
    if value is not None and not callable(value):
        raise TypeError("Expected a callable on_change")
    return value
