"""Public API for opening IFC files and composing scenes."""

from ._models import _register_model, models
from ._scene import Scene, Style, scenes

__all__ = ["Scene", "Style", "models", "open", "scenes"]


def open(path, format=None):
    """Open and register an IFC file without wrapping it.

    If `format` is omitted, IfcOpenShell infers it from the file suffix.
    """
    import ifcopenshell

    model = ifcopenshell.open(path, format)
    _register_model(model)
    return model
