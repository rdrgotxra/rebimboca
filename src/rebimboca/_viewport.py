"""Adapt a presentation to the default rendercanvas host."""

import asyncio

from rendercanvas.auto import RenderCanvas, loop

from ._meshes import by_surface
from ._presentation import Presentation
from ._session import session

# Only standalone presentations need a root for View().show().
_windows = {}


def show(view):
    """Keep one default window alive per view until its native close."""
    window = _windows.get(view)
    if window is None:
        window = Viewport(view)
        _windows[view] = window
    else:
        window.canvas.request_draw()
    try:
        return window.show()
    except Exception:
        window.close()
        raise


def _title(name):
    return f"Rebimboca - {name}" if name else "Rebimboca"


class Viewport(Presentation):
    """Create the default canvas and run its loop when necessary."""

    def __init__(self, view):
        canvas = RenderCanvas(
            size=(720, 540), title=_title(session.views._name(view))
        )
        super().__init__(view, canvas=canvas, key=by_surface)

    def _release(self, event=None):
        if self.view is not None:
            _windows.pop(self.view, None)
        super()._release(event)

    def set_title(self, name):
        self.canvas.set_title(_title(name))

    def show(self):
        """Return a notebook widget or run a standalone desktop loop."""
        if hasattr(self._canvas, "_repr_mimebundle_"):
            return self._canvas
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            loop.run()
