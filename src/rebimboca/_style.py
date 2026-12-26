"""Declare and resolve view-wide and per-element visual effects."""

from . import _definition, _validate
from ._definition import Restriction, Setting, _Context, _Definition

_FALLBACK_VISIBLE = True
_FALLBACK_SELECTABLE = True
_FALLBACK_BACKGROUND = "white"

# Compatibility aliases for callers that inspect style dependencies.
dependencies = _definition.dependencies
contributions = _definition.contributions


class Style(_Definition):
    """Compose sources in order, then apply local declarations.

    None leaves a setting undeclared. Assigning None is equivalent
    to deleting it. Use resolve() to include inherited values. A
    subclass may add domain settings with Setting descriptors and
    accept them as constructor keywords.
    """

    __slots__ = ()

    _layer_name = "style"

    visible = Setting(
        bool,
        "element",
        default=_FALLBACK_VISIBLE,
        doc="Whether the element is drawn.",
    )
    selectable = Setting(
        bool,
        "element",
        default=_FALLBACK_SELECTABLE,
        doc="Whether the pointer may select the element.",
    )
    opacity = Setting(
        _validate.opacity,
        "element",
        doc="Opacity override for the element.",
    )
    color = Setting(
        _validate.color,
        "element",
        doc="Uniform color replacing the IFC appearance.",
    )
    background = Setting(
        _validate.color,
        "view",
        default=_FALLBACK_BACKGROUND,
        doc="Background color for the view.",
    )
    material = Setting(
        _validate.material,
        "element",
        doc="Mesh material or surface interpreter.",
        volatile=True,
    )

    def __init__(
        self,
        *sources,
        name=None,
        description=None,
        visible=None,
        selectable=None,
        opacity=None,
        color=None,
        background=None,
        material=None,
        **extra,
    ):
        super().__init__(
            *sources,
            name=name,
            description=description,
            visible=visible,
            selectable=selectable,
            opacity=opacity,
            color=color,
            background=background,
            material=material,
            **extra,
        )

    def _context_for(self, element=None, surface=None):
        if isinstance(element, _Context):
            return element
        if element is None:
            return None
        return _Context(element, surface)

    def _notify(self, setting):
        if setting.name == "material" and self._users:
            for view in tuple(self._users):
                view._bind_layers()
        super()._notify(setting)

    def resolve(self, element=None, *, surface=None):
        """Resolve view-wide declarations or those for one element."""
        return self._resolve_from((self,), self._context_for(element, surface))


Style._source_type = Style

Contribution = Style | Restriction


def _applicable(sources, element=None, *, paths=False, snapshots=None):
    """Yield declared styles highest priority first."""
    context = None if element is None else _Context(element)
    return _definition._applicable(
        sources, context, paths=paths, snapshots=snapshots
    )


def resolve(sources, element=None, *, snapshots=None):
    """Resolve view-wide declarations or those for one element."""
    context = None if element is None else _Context(element)
    return _definition.resolve(sources, context, snapshots=snapshots)
