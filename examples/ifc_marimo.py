"""Compare two views with a shared IFC selection."""

import marimo

__generated_with = "0.26.0"
app = marimo.App()


@app.cell
def _():
    import os
    import pathlib

    os.environ.setdefault("RENDERCANVAS_BACKEND", "anywidget")

    import ifcopenshell as ifc
    import marimo as mo

    import rebimboca as bim
    from rebimboca import presets

    return pathlib, bim, ifc, mo, presets


@app.cell
def _(pathlib, ifc):
    path = (
        pathlib.Path.home() / "Documents/examples_ifc/C20-Institute-Var-2.ifc"
    )
    model = ifc.open(str(path))
    return (model,)


@app.cell
def _(bim, mo, model, presets):
    paper = bim.Style(background="#f5f2ec", color="#afbaca")
    study = bim.Style(opacity=0.4)
    walls = model.by_type("IfcWall")
    left = bim.View(source=model, style=paper, overlay=presets.alert @ walls)
    right = bim.View(source=model, style=paper, overlay=study @ walls)
    mo.hstack([left.show(), right.show()])
    return left, right, study


@app.cell
def _(mo):
    opacity = mo.ui.slider(0, 1, step=0.1, value=0.4, label="Paredes")
    inspect_selection = mo.ui.run_button(label="Consultar seleção")
    refresh = mo.ui.run_button(label="Atualizar IFC")
    close = mo.ui.run_button(label="Fechar vistas")
    mo.hstack([opacity, inspect_selection, refresh, close])
    return close, inspect_selection, opacity, refresh


@app.cell
def _(opacity, study):
    study.opacity = opacity.value


@app.cell
def _(bim, inspect_selection, left):
    _ = inspect_selection.value
    [(str(_e), _e in left, left.resolve(_e)) for _e in bim.session.selection()]


@app.cell
def _(bim, model, refresh):
    if refresh.value:
        bim.session.update(model)


@app.cell
def _(bim, close, left, right):
    if close.value:
        bim.session.select()
        left.close()
        right.close()


if __name__ == "__main__":
    app.run()
