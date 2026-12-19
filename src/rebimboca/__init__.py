"""Compose declarative styles for architectural representation."""

# [Estudo] Este módulo define a fachada de import rebimboca as bim. Os
# [Estudo] nomes públicos vêm dos módulos que implementam cada
# [Estudo] responsabilidade.
from . import styles
from ._style import Style
from ._view import View, select, selection, update
from .styles import ghost, hidden, visible

# [Estudo] A lista define quais nomes uma importação com asterisco
# [Estudo] exporta.
__all__ = [
    "Style",
    "View",
    "ghost",
    "hidden",
    "select",
    "selection",
    "styles",
    "update",
    "visible",
]
