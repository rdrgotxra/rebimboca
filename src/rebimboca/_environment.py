"""Declare shared scene conditions independently of content."""

from . import _validate
from ._definition import Composition, Setting, _Definition, resolve


class Environment(_Definition):
    """Compose global scene conditions, with local overrides last."""

    __slots__ = ()
    composition = Composition()
    background = Setting(
        _validate.color, default="white", doc="Scene background."
    )

    def __init__(
        self,
        *sources,
        background=None,
        name=None,
        description=None,
        **extra,
    ):
        super().__init__(
            sources, name, description, background=background, **extra
        )

    def resolve(self):
        """Resolve local and inherited scene conditions."""
        return resolve((self,))

    def explain(self):
        """Trace the sources of scene conditions."""
        from ._inspect import explain_definition

        return explain_definition(self, None, None)
