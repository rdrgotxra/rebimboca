# Rebimboca

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.

## Primeira vista

Com Python 3.15 e Poetry, na raiz do repositório da branch `dev`, execute

```sh
poetry install
poetry run rebimboca
```

No console, substitua o caminho pelo do seu arquivo IFC.

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo, style=bim.Style(background="ivory"))
vista.show()

paredes = modelo.by_type("IfcWall")
vista.overlay = bim.ghost @ paredes
```

As paredes ficam translúcidas. Experimente trocar o destaque com a
janela aberta.

```python
vista.overlay = bim.Style(color="tomato") @ paredes
del vista.overlay
```

## Recursos

- **Vistas** combinam modelos e elementos. Use `exclude` para retirar partes da vista.
- **Estilos** controlam cor, opacidade, visibilidade e materiais [pygfx](https://pygfx.org/) por elemento ou superfície IFC.
- **Consultas vinculadas** permitem passar uma função em vez de uma lista de elementos. `bim.update()` refaz as consultas após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os [exemplos em marimo](examples/) para explorar a API.
