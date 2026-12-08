from ._scene import Scene, Style

__all__ = ["Scene", "Style", "ifc", "show"]


def ifc(path, format=None):
    """Open an IFC file with ifcopenshell.

    The format is guessed from the extension when omitted. The import
    stays inside the function so that importing rebimboca does not
    load ifcopenshell.
    """
    import ifcopenshell

    return ifcopenshell.open(path, format)


def show(*scenes):
    """Show the scenes together using the same event loop."""
    if not scenes:
        return

    for scene in scenes:
        scene.show()

    from rendercanvas.auto import loop

    loop.run()
