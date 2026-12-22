"""Check style declarations without converting their values."""

from re import fullmatch


def opacity(value):
    """Accept numbers in the unit interval, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("opacity expects int or float, excluding bool")
    if not 0 <= value <= 1:
        raise ValueError("opacity must be between 0 and 1")


def color(value):
    """Check a color declaration using pygfx's parser."""
    # Built-in RGB presets should not load pygfx in headless sessions.
    if isinstance(value, str) and fullmatch(r"#[0-9a-fA-F]{6}", value):
        return

    from pygfx import Color

    if not isinstance(value, (str, tuple, Color)):
        raise TypeError("Expected a color string, tuple or Color")
    Color(value)


def material(value):
    """Accept a mesh material or a surface interpreter."""
    if callable(value):
        return
    from pygfx import MeshAbstractMaterial

    if not isinstance(value, MeshAbstractMaterial):
        raise TypeError("Expected a mesh material or surface interpreter")


def name(value):
    """Names describe objects without identifying them uniquely."""
    if value is not None:
        if not isinstance(value, str):
            raise TypeError("Expected a string name")
        if not value.strip():
            raise ValueError("Expected a nonblank name")
    return value
