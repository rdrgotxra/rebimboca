"""Frame the model with shared orthographic cameras."""

from ._camera import Camera as _Camera

__all__ = ["isometric", "top"]

isometric = _Camera("orthographic", direction=(-1, 1, -1), up=(0, 0, 1))
top = _Camera("orthographic", direction=(0, 0, -1), up=(0, 1, 0))
