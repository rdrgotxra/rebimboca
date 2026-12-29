"""Compare two views with a shared IFC selection."""

import marimo

__generated_with = "0.26.0"
app = marimo.App()


@app.cell
def _():
    import ifcopenshell as ifc
    import marimo as mo

    import rebimboca as bim

    return bim, ifc, mo


@app.cell
def _(ifc, mo):
    path = mo.notebook_dir() / "ifcs" / "C20-Institute-Var-2.ifc"
    model = ifc.open(str(path))
    return (model,)


@app.cell
def _(bim, mo, model):
    picked, set_picked = mo.state(frozenset())
    cursor = bim.Selection(on_change=set_picked)
    surfaces = model.by_type("IfcSurfaceStyle")
    glazing = [
        s
        for s in surfaces
        if any(key in (s.Name or "").lower() for key in ("glas", "vidro"))
    ]
    clay = bim.Material(color="#afbaca", shading="flat")
    glass = bim.Material(color="lightblue", opacity=0.3)
    scene = bim.Environment(background="#f5f2ec")
    paper = bim.Style(material=(clay, glass @ glazing), environment=scene)
    walls = model.by_type("IfcWall")
    left = bim.View(
        source=model,
        style=paper,
        material=bim.presets.alert @ walls,
        selection=cursor,
    )
    finish = bim.Material()
    interaction = bim.Behavior()
    right = bim.View(
        source=model,
        style=paper,
        material=finish @ walls,
        behavior=interaction @ walls,
        selection=cursor,
    )
    return cursor, finish, interaction, left, paper, picked, right, scene


@app.cell
def _(left, mo, right):
    a = left.show(size=(480, 360))
    b = right.show(size=(480, 360))
    mo.hstack([a, b])
    return a, b


@app.cell
def _(mo):
    opacity = mo.ui.slider(0, 1, step=0.1, value=0.4, label="Opacidade")
    visible = mo.ui.checkbox(value=True, label="Mostrar paredes")
    selectable = mo.ui.checkbox(
        value=True, label="Permitir clique nas paredes"
    )
    highlight = mo.ui.checkbox(value=True, label="Realçar seleção")
    wire = mo.ui.checkbox(label="Triangulação")
    unlit = mo.ui.checkbox(label="Cor sem iluminação")
    sun = mo.ui.slider(0, 5, step=0.1, value=2, label="Sol nas duas vistas")
    shadows = mo.ui.checkbox(label="Sombras nas duas vistas")
    cast = mo.ui.dropdown(
        ["Automático", "Sim", "Não"],
        value="Automático",
        label="Projetar sombra",
    )
    receive = mo.ui.checkbox(value=True, label="Receber sombra")
    clear = mo.ui.run_button(label="Limpar seleção")
    refresh = mo.ui.run_button(label="Atualizar IFC")
    close = mo.ui.run_button(label="Fechar vistas")
    mo.vstack(
        [
            mo.md("**Paredes na vista da direita**"),
            mo.hstack([opacity, wire, unlit]),
            mo.hstack([visible, selectable, highlight]),
            mo.hstack([cast, receive]),
            mo.hstack([sun, shadows]),
            mo.hstack([clear, refresh, close]),
        ]
    )
    return (
        cast,
        clear,
        close,
        highlight,
        opacity,
        receive,
        refresh,
        selectable,
        shadows,
        sun,
        unlit,
        visible,
        wire,
    )


@app.cell
def _(finish, opacity, unlit, wire):
    finish.opacity = opacity.value
    finish.wireframe = wire.value
    finish.model = "unlit" if unlit.value else None


@app.cell
def _(cast, highlight, interaction, receive, selectable, visible):
    interaction.visible = visible.value
    interaction.selectable = selectable.value
    interaction.highlightable = highlight.value
    interaction.cast_shadow = {"Sim": True, "Não": False}.get(cast.value)
    interaction.receive_shadow = receive.value


@app.cell
def _(scene, shadows, sun):
    scene.sun_intensity = sun.value
    scene.shadows = shadows.value


@app.cell
def _(mo, picked):
    mo.ui.table(
        [
            {"Classe": e.is_a(), "Nome": e.Name, "GlobalId": e.GlobalId}
            for e in picked()
        ],
        selection=None,
    )


@app.cell
def _(clear, cursor):
    if clear.value:
        cursor.set()


@app.cell
def _(bim, left, refresh, right):
    if refresh.value:
        bim.update(left, right)


@app.cell
def _(a, b, close):
    if close.value:
        a.close()
        b.close()


if __name__ == "__main__":
    app.run()
