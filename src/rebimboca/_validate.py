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
    """Accept Material declarations, mesh materials or interpreters."""
    from ._definition import Restriction
    from ._material import Material

    def accepted(item):
        if isinstance(item, tuple):
            return all(accepted(part) for part in item)
        return isinstance(item, Material) or (
            isinstance(item, Restriction) and isinstance(item.source, Material)
        )

    if isinstance(value, tuple):
        if not accepted(value):
            raise TypeError(
                "Expected a Material, mesh material or surface interpreter"
            )
        return value
    if accepted(value):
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
    from ._definition import Restriction
    from ._style import Style

    if isinstance(value, Style) or (
        isinstance(value, Restriction) and isinstance(value.source, Style)
    ):
        return value
    raise TypeError("Expected a Style or restriction.")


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
