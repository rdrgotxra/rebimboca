"""Define participation in drawing and picking."""

from ._definition import Composition, Setting, _Content, _Definition


class Behavior(_Content, _Definition):
    """Control drawing and picking per element or surface."""

    __slots__ = ()
    composition = Composition()
    visible = Setting(bool, default=True, doc="Whether content is drawn.")
    selectable = Setting(bool, default=True, doc="Allow pointer selection.")
    highlightable = Setting(
        bool, default=True, doc="Apply automatic selection feedback."
    )

    def __init__(
        self,
        *sources,
        visible=None,
        selectable=None,
        highlightable=None,
        name=None,
        description=None,
        **extra,
    ):
        super().__init__(
            sources,
            name,
            description,
            visible=visible,
            selectable=selectable,
            highlightable=highlightable,
            **extra,
        )
