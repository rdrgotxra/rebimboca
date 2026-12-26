"""Declare shared visual presets with editable local declarations."""

from functools import cache

from ._style import Style

__all__ = [
    "alert",
    "default",
    "ghost",
    "hidden",
    "highlight",
    "selected",
    "visible",
]


@cache
def _context_material():
    """Load pygfx only when a presentation needs the context."""
    import pygfx as gfx

    # All layers cover the same screen samples, even across meshes.
    # Draw after opaque surfaces without blocking picks behind them.
    return gfx.MeshBasicMaterial(
        color="#b6c2ce",
        side="both",
        alpha_config={
            "method": "stochastic",
            "pattern": "bayer",
            "seed": "screen",
        },
        render_queue=2700,
        depth_write=False,
        pick_write=False,
    )


def _ghost(surface):
    """Replace every IFC finish with the same unlit context."""
    return _context_material()


default = Style(background="#e3e9ee")
selected = Style(color="#ff9d00", opacity=1)
highlight = Style(color="#ffb000")
hidden = Style(visible=False)
visible = Style(visible=True)
ghost = Style(material=_ghost, opacity=0.25, selectable=False)
alert = Style(color="#ff6347")
