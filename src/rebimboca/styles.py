"""Shared visual presets with editable local declarations."""

from ._style import Style

__all__ = ["alert", "ghost", "hidden", "highlight", "visible"]  # noqa: F822

# [Estudo] Cada preset é uma instância compartilhada. ghost() cria uma
# [Estudo] especialização para experimentar sem editar o preset de
# [Estudo] todos.
hidden = Style(visible=False)
visible = Style(visible=True)
ghost = Style(opacity=0.3)


# [Estudo] O Python consulta esta função quando falta um atributo do
# [Estudo] módulo. Guardar o preset em globals faz as próximas leituras
# [Estudo] devolverem o mesmo objeto.
def __getattr__(name):
    # Defer importing pygfx until the first color preset is used.
    colors = {"highlight": "#ffb000", "alert": "tomato"}
    if name not in colors:
        raise AttributeError(name)
    preset = Style(color=colors[name])
    globals()[name] = preset
    return preset
