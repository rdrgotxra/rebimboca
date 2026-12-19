"""Shared visual presets with editable local declarations."""

from ._style import Style

__all__ = [
    "alert",  # noqa: F822
    "default",
    "ghost",
    "hidden",
    "highlight",
    "selected",
    "visible",
]

default = Style(background="#e3e9ee")
selected = Style(color="#ff9d00", opacity=1)
highlight = Style(color="#ffb000")
hidden = Style(visible=False)
visible = Style(visible=True)
ghost = Style(opacity=0.3)


def __getattr__(name):
    # Named colors require pygfx's parser.
    if name != "alert":
        raise AttributeError(name)
    preset = Style(color="tomato")
    globals()[name] = preset
    return preset
