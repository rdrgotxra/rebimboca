"""Shared helpers for offscreen tests."""


def click(renderer, x, y, *, modifiers=()):
    """Send a primary-button click to a renderer."""
    for kind in ("pointer_down", "pointer_up"):
        renderer.convert_event(
            {
                "event_type": kind,
                "x": x,
                "y": y,
                "button": 1,
                "buttons": (),
                "modifiers": modifiers,
                "time_stamp": 0,
            }
        )
