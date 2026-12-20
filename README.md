# Rebimboca

**Keep BIM simple, stupid!**

*An open-source Python library for exploring the beauty and complexity of BIM.*

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.

## Primeira vista

Com Python 3.15 e Poetry, na raiz do repositório, execute

```sh
poetry install
poetry run rebimboca
```

No console, substitua o caminho pelo do seu arquivo IFC.

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo)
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

## Aparência inicial

As vistas usam `bim.styles.default` como base, com fundo cinza-azulado
claro e as aparências do IFC. Cada vista começa com um `overlay` vazio.

```python
vista.overlay.background = "ivory"  # Altera apenas esta vista
bim.styles.default.background = "gray"  # Altera o padrão
del vista.overlay.background  # Volta a acompanhar o padrão
```

Ao passar `overlay=papel`, a vista usa o próprio objeto `papel`. Para
personalizá-lo sem alterar outras vistas, use `overlay=bim.Style(papel)`.

## Composição

`vista.overlay` recebe um único `Style`. Combine fontes com
`bim.Style(a, b)`. A última fonte vence por propriedade e declarações
locais têm prioridade. A posição de `@` determina o alcance.

```python
azul = bim.Style(color="blue")
geral = bim.Style(azul @ paredes, opacity=0.5)  # Opacidade geral
local = bim.Style(azul, opacity=0.5) @ paredes  # Só nas paredes
vista.overlay = local
```

Para acrescentar uma intervenção, use `vista.overlay = bim.Style(vista.overlay, estudo)`.
Use `del vista.overlay` para voltar ao padrão e `vista.resolve(elemento)`
para consultar as propriedades sem o realce do cursor.

## Seleção

Clique para selecionar, use Shift + clique para adicionar ou retirar
elementos e clique no fundo para limpar. A seleção e seu realce são
globais. A cor de seleção prevalece sobre a do overlay.

```python
bim.selected.color = "cyan"
vista.overlay = bim.Style(color="tomato") @ bim.selection()
bim.select()  # Limpa a seleção e revela a cor do estudo
```

`@ bim.selection()` fixa o conjunto atual. Use `@ bim.selection` para
acompanhar os próximos cliques.

## Recursos

- **Vistas** combinam modelos e elementos. Use `exclude` para retirar partes da vista.
- **Estilos** controlam cor, opacidade, visibilidade e materiais [pygfx](https://pygfx.org/) por elemento ou superfície IFC.
- **Consultas vinculadas** permitem passar uma função em vez de uma lista de elementos. `bim.update()` refaz as consultas após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os [exemplos em marimo](examples/) para explorar a API.
