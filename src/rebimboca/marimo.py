"""Present views as widgets while the notebook owns the event loop."""

from weakref import ref

from . import ActiveSelection, Selection, Style, presets, update
from ._view import View as _View

__all__ = [
    "ActiveSelection",
    "Selection",
    "Style",
    "View",
    "presets",
    "update",
]


class View(_View):
    """A notebook view with its own cursor and reusable widget."""

    __slots__ = ("_panel",)

    def show(self, *, size=(720, 540)):
        """Reuse the canvas until closed or reassigned."""
        from rendercanvas.anywidget import AnywidgetRenderCanvas

        panel = self._panel() if hasattr(self, "_panel") else None
        if panel is None or panel.view is not self:
            panel = self.present(AnywidgetRenderCanvas(size=size))
            self._panel = ref(panel)
        return panel.canvas
