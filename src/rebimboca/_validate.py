"""Check style declarations without converting their values."""


# [Estudo] bool herda de int em Python. Uma opacidade numérica
# [Estudo] precisa rejeitar True mesmo que ele se compare a 1.
def opacity(value):
    """Accept numbers in the unit interval, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("opacity expects int or float, excluding bool")
    if not 0 <= value <= 1:
        raise ValueError("opacity must be between 0 and 1")


# [Estudo] O pygfx verifica a cor. O Style conserva a declaração
# [Estudo] original, como a palavra "ivory" escrita no console.
def color(value):
    """Check a color declaration using pygfx's parser."""
    from pygfx import Color

    if not isinstance(value, (str, tuple, Color)):
        raise TypeError("Expected a color string, tuple or Color")
    Color(value)


# [Estudo] Só teremos uma superfície para testar o retorno de uma
# [Estudo] função durante a apresentação. Aceitar a função aqui
# [Estudo] também permite adiar a importação do pygfx.
def material(value):
    """Accept a mesh material or a surface interpreter."""
    if callable(value):
        return
    from pygfx import MeshAbstractMaterial

    if not isinstance(value, MeshAbstractMaterial):
        raise TypeError("Expected a mesh material or surface interpreter")
