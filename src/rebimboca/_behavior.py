"""Define participation in drawing and picking."""

from ._definition import Composition, Setting, _Content, _Definition


class Behavior(_Content, _Definition):
    """Control drawing and picking per element or surface."""

    __slots__ = ()
    composition = Composition()
    visible = Setting(
        bool,
        default=True,
        doc="Whether content is drawn (bool, default True).",
    )
    selectable = Setting(
        bool, default=True, doc="Allow pointer selection (bool, default True)."
    )
    highlightable = Setting(
        bool,
        default=True,
        doc="Apply automatic selection feedback (bool, default True). "
        "Explicit cursor rules still apply when False.",
    )
    cast_shadow = Setting(
        bool,
        doc="Override shadow casting (bool). By default only opaque "
        "surfaces cast, using opacity before selection feedback.",
    )
    receive_shadow = Setting(
        bool,
        default=True,
        doc="Receive shadows on Phong and PBR surfaces (bool, default True).",
    )

    def __init__(
        self,
        *sources,
        visible=None,
        selectable=None,
        highlightable=None,
        cast_shadow=None,
        receive_shadow=None,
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
            cast_shadow=cast_shadow,
            receive_shadow=receive_shadow,
            **extra,
        )
