"""Adapt a presentation to the default rendercanvas host."""

import asyncio
from weakref import WeakKeyDictionary, ref

from rendercanvas.auto import RenderCanvas, loop

from ._meshes import by_surface
from ._presentation import Presentation

# Only desktop windows opened by View().show() are rooted here.
_windows = {}

# Both view and presentation stay weak; the notebook cell
# retains the widget.
_panels = WeakKeyDictionary()


def show(view, size):
    """Reuse one default presentation for the active host."""
    # Return the notebook widget without rooting it in _windows.
    if hasattr(RenderCanvas, "_repr_mimebundle_"):
        cached = _panels.get(view)
        panel = cached() if cached else None
        if panel is None or panel.view is not view:
            panel = view.present(RenderCanvas(size=size))
            _panels[view] = ref(panel)
        return panel.canvas

    window = _windows.get(view)
    try:
        if window is None:
            window = Viewport(view, size)
            _windows[view] = window
        else:
            window.canvas.request_draw()
        return window.show()
    except Exception:
        if window is not None:
            window.close()
        raise


def _title(name):
    return f"Rebimboca - {name}" if name else "Rebimboca"


class Viewport(Presentation):
    """Create the default canvas and run its loop when necessary."""

    def __init__(self, view, size):
        self._loading = False
        canvas = RenderCanvas(size=size, title=_title(view.name))
        super().__init__(view, canvas=canvas, key=by_surface)

    def _rename(self, name):
        self.canvas.set_title(_title(name))

    def _progress(self, done, total):
        """Draw the previous scene and process GLFW events."""
        if self.view is None:
            return
        if done is None:
            if self._loading:
                self._loading = False
                self._rename(self.view.name)
            return
        if type(self.canvas).__module__ != "rendercanvas.glfw":
            return
        self._loading = True
        title = _title(self.view.name)
        self.canvas.set_title(f"{title} — Atualizando IFC… {done}/{total}")
        # The synchronous console command owns the loop.
        self.canvas._process_events()
        if self.view is not None and not self.canvas.get_closed():
            self.canvas.force_draw()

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
