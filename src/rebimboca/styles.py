"""Shared visual presets with editable local declarations."""

from ._style import Style

__all__ = ["alert", "ghost", "hidden", "highlight", "selected", "visible"]  # noqa: F822

hidden = Style(visible=False)
visible = Style(visible=True)
ghost = Style(opacity=0.3)


def __getattr__(name):
    # Defer importing pygfx until the first color preset is used.
    colors = {"highlight": "#ffb000", "alert": "tomato", "selected": "#ff9d00"}
    if name not in colors:
        raise AttributeError(name)
    preset = Style(color=colors[name])
    if name == "selected":
        preset.opacity = 1
    globals()[name] = preset
    return preset
