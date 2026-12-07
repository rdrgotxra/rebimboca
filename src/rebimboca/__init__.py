from ._scene import Scene, Style

__all__ = ["Scene", "Style", "open_ifc"]


def open_ifc(path, format=None):
    """Open an IFC file with ifcopenshell.

    The format is guessed from the extension when omitted. The import
    stays inside the function so that importing rebimboca does not
    load ifcopenshell.
    """
    import ifcopenshell

    return ifcopenshell.open(path, format)
