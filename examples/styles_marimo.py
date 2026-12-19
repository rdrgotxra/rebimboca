# [Estudo] Cada célula do Marimo recebe suas dependências como
# [Estudo] argumentos. Acompanhe quais objetos são compartilhados entre
# [Estudo] as células.
import marimo

__generated_with = "0.26.0"
app = marimo.App()


@app.cell
def _():
    import marimo as mo

    import rebimboca as bim

    return bim, mo


@app.cell
def _(bim):
    paper = bim.Style(background="white")
    plan = bim.View(style=paper)
    plan.show()
    return paper, plan


@app.cell
def _(mo):
    color = mo.ui.dropdown(
        ["white", "tomato", "lightblue", "#202020"],
        value="white",
        label="Background",
    )
    color  # noqa: B018 - display the widget as the cell output
    return (color,)


@app.cell
def _(color, paper):
    paper.background = color.value


if __name__ == "__main__":
    app.run()
