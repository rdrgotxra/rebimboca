"""Declare mesh materials independently of views and presentations."""

from weakref import WeakSet

DEFAULT_SHADING = "smooth"


def _shading(value):
    """Validate the normal interpolation mode."""
    if value not in ("smooth", "flat"):
        raise ValueError("Expected 'smooth' or 'flat' shading")
    return value


class Material:
    """Describe a Rebimboca mesh material over one pygfx material.

    The wrapper owns a pygfx MeshPhongMaterial and exposes declarative
    settings. Presentations using the material subscribe to its changes;
    direct mutations through ``pygfx`` do not notify them.
    """

    def __init__(self, shading=DEFAULT_SHADING):
        import pygfx as gfx

        self._shading = _shading(shading)
        self._listeners = WeakSet()
        self._material = gfx.MeshPhongMaterial(
            flat_shading=self._shading == "flat",
            side="both",
        )

    @property
    def shading(self):
        """The lighting normals mode: 'smooth' or 'flat'."""
        return self._shading

    @shading.setter
    def shading(self, value):
        value = _shading(value)
        if value == self._shading:
            return
        self._shading = value
        self._material.flat_shading = value == "flat"
        self._notify()

    @property
    def pygfx(self):
        """The underlying pygfx material for advanced access."""
        return self._material

    def _attach(self, listener):
        self._listeners.add(listener)

    def _detach(self, listener):
        self._listeners.discard(listener)

    def _notify(self):
        for listener in tuple(self._listeners):
            listener._on_material_changed()

    def __repr__(self):
        return f"Material(shading={self._shading!r})"
