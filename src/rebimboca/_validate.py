"""Validate values shared by several public classes."""

from math import isfinite
from numbers import Real
from re import fullmatch


def finite(value, name):
    """Accept finite real numbers, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} expects a real number, excluding bool")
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
        if not 0 <= finite(value, name) <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
        return value

    return validate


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
