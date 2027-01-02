"""Validate values shared by several public classes."""

from functools import lru_cache
from math import isfinite
from numbers import Real
from re import fullmatch


def _real(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} expects a real number, excluding bool")
    return value


def finite(value, name):
    """Accept finite real numbers, excluding booleans."""
    _real(value, name)
    if not isfinite(value):
        raise ValueError(f"{name} must be finite")
    return value


def at_least(name, minimum=0):
    """Build a numeric validator with an inclusive lower bound."""

    def validate(value):
        if finite(value, name) < minimum:
            raise ValueError(f"{name} must be at least {minimum}")
        return float(value)

    return validate


def unit(name):
    def validate(value):
        if not 0 <= _real(value, name) <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
        return value

    return validate


def choice(name, *options):
    """Build a validator for a fixed set of alternatives."""

    def validate(value):
        if value not in options:
            raise ValueError(f"Expected {name} in {options}, got {value!r}")
        return value

    return validate


@lru_cache(maxsize=128)
def _color_string(value):
    """Parse recurring palette names once across element queries."""
    # Built-in RGB presets should not load pygfx in headless sessions.
    if not fullmatch(r"#[0-9a-fA-F]{6}", value):
        from pygfx import Color

        Color(value)


def color(value):
    """Check a color declaration using pygfx's parser."""
    if isinstance(value, str):
        _color_string(value)
        return value

    from pygfx import Color

    if not isinstance(value, (tuple, Color)):
        raise TypeError("Expected a color string, tuple or Color")
    Color(value)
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
