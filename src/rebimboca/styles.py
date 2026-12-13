"""Shared visual presets with editable local declarations."""

from ._style import Style

__all__ = ["ghost", "hidden", "visible"]

hidden = Style(visible=False)
visible = Style(visible=True)
ghost = Style(opacity=0.3)
