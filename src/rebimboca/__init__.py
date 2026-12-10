from ._models import _register_model, models
from ._scene import Scene, Style, scenes

__all__ = ["Scene", "Style", "models", "open", "scenes"]


def open(path, format=None):
    """Open an IFC file with ifcopenshell.

    The format is guessed from the extension when omitted. The import
    stays inside the function so that importing rebimboca does not
    load ifcopenshell.
    """
    import ifcopenshell

    model = ifcopenshell.open(path, format)
    _register_model(model)
    return model
