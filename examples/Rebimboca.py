import marimo

__generated_with = "0.26.0"
app = marimo.App(width="full", app_title="Rebimboca")


@app.cell
def _():
    import rebimboca as bim

    return (bim,)


@app.cell
def _(bim):
    scene = bim.Scene()
    scene.show()
    return (scene,)


@app.cell
def _(scene):
    scene2 = scene.derive(background='blue')
    scene2.show()
    return (scene2,)


@app.cell
def _(scene2):
    scene2.background='red'


@app.cell
def _(scene):
    scene.close()


@app.cell
def _(scene2):
    scene2.close()


if __name__ == "__main__":
    app.run()
