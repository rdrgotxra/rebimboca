"""Adapt a presentation to the default rendercanvas host."""

import asyncio
from weakref import WeakKeyDictionary, ref

from rendercanvas.auto import RenderCanvas, loop

from ._meshes import by_surface
from ._presentation import Presentation

# Only standalone presentations need a root for View().show().
_windows = {}

# Notebook widgets are retained by their cells, not by the view.
_panels = WeakKeyDictionary()


def show(view, size):
    """Keep one default window alive per view until its native close."""
    # The notebook owns the widget. Do not root it in _windows.
    if hasattr(RenderCanvas, "_repr_mimebundle_"):
        cached = _panels.get(view)
        panel = cached() if cached else None
        if panel is None or panel.view is not view:
            panel = view.present(RenderCanvas(size=size))
            _panels[view] = ref(panel)
        return panel.canvas

    window = _windows.get(view)
    if window is None:
        window = Viewport(view, size)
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

    def __init__(self, view, size):
        canvas = RenderCanvas(size=size, title=_title(view.name))
        super().__init__(view, canvas=canvas, key=by_surface)

    def _release(self, event=None):
        if self.view is not None:
            _windows.pop(self.view, None)
        super()._release(event)

    def show(self):
        """Run the desktop loop unless a host is running it."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            loop.run()
