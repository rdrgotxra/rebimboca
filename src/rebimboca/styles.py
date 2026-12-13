"""Factories for the first declarative visibility styles."""

from ._style import Style


def visible():
    """Create a style that makes elements visible."""
    return Style(visible=True)


def hidden():
    """Create a style that hides elements."""
    return Style(visible=False)
