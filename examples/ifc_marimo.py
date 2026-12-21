"""Compare two views with a shared IFC selection."""

import marimo

__generated_with = "0.26.0"
app = marimo.App()


@app.cell
def _():
    import ifcopenshell as ifc
    import marimo as mo
    from rendercanvas import anywidget

    import rebimboca as bim
    from rebimboca import presets

    return anywidget, bim, ifc, mo, presets


@app.cell
def _(ifc, mo):
    path = mo.notebook_dir() / "ifcs" / "C20-Institute-Var-2.ifc"
    model = ifc.open(str(path))
    return (model,)


@app.cell
def _(bim, mo, model, presets):
    picked, set_picked = mo.state(frozenset())
    cursor = bim.ActiveSelection(on_change=set_picked)
    paper = bim.Style(background="#f5f2ec", color="#afbaca")
    walls = model.by_type("IfcWall")
    left = bim.View(
        source=model,
        style=paper,
        selection=cursor,
        overlay=presets.alert @ walls,
    )
    right = bim.View(source=model, style=paper, selection=cursor)
    return cursor, left, picked, right, walls


@app.cell
def _(anywidget, left, mo, right):
    a = left.present(anywidget.AnywidgetRenderCanvas(size=(480, 360)))
    b = right.present(anywidget.AnywidgetRenderCanvas(size=(480, 360)))
    mo.hstack([a.canvas, b.canvas])
    return a, b


@app.cell
def _(mo):
    opacity = mo.ui.slider(0, 1, step=0.1, value=0.4, label="Paredes")
    clear = mo.ui.run_button(label="Limpar seleção")
    refresh = mo.ui.run_button(label="Atualizar IFC")
    close = mo.ui.run_button(label="Fechar vistas")
    mo.hstack([opacity, clear, refresh, close])
    return clear, close, opacity, refresh


@app.cell
def _(bim, opacity, right, walls):
    right.overlay = bim.Style(opacity=opacity.value) @ walls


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
        cursor.select()


@app.cell
def _(bim, model, refresh):
    if refresh.value:
        bim.session.update(model)


@app.cell
def _(a, b, close):
    if close.value:
        a.close()
        b.close()


if __name__ == "__main__":
    app.run()
