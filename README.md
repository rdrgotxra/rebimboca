# Rebimboca

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.

## Experimento de composição

Nesta branch, cada camada da vista devolve um único `Style`.

```python
import rebimboca as bim

vidro = bim.Style(opacity=0.4)
estudo = bim.Style(vidro @ "janela", bim.hidden @ "laje")
vista = bim.View(source=["janela", "laje"], style=estudo)
assert vista.style is estudo
assert vista.resolve("janela") == {"opacity": 0.4}
vidro.opacity = 0.6
assert vista.resolve("janela") == {"opacity": 0.6}
```

Cada camada aceita um único Style. A atribuição preserva a identidade.
Use `bim.Style(a)` para criar uma variação ligada a uma fonte ou
`bim.Style(a, b)` para combinar várias. A última fonte vence por
propriedade e as declarações locais têm prioridade. Consulte as fontes
em `.sources`. Uma leitura como `estudo.opacity` ignora fontes restritas.
Use `estudo.resolve(elemento)` para considerar as restrições.

A posição de `@` determina o alcance. Compare as duas formas.

```python
azul = bim.Style(color="blue")
geral = bim.Style(azul @ "janela", opacity=0.5)
local = bim.Style(azul, opacity=0.5) @ "janela"
assert geral.resolve("porta") == {"opacity": 0.5}
assert local.resolve("porta") == {}
```

Use `vista.overlay = bim.Style(vista.overlay, estudo)` para acrescentar
uma contribuição e `del vista.overlay` para instalar um estilo vazio.

## Primeira vista

Com Python 3.15 e Poetry, na raiz do repositório da branch `experiment/composite-styles`, execute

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

Por padrão, as vistas compartilham `bim.styles.default`, com fundo
cinza-azulado claro e as aparências originais do IFC. O destaque da
seleção é laranja. Para mudar o fundo em apenas uma vista, especialize
o estilo.

```python
vista.style = bim.Style(bim.styles.default, background="ivory")
```

Passar `style=` substitui o padrão. Use `style=bim.Style()` para começar sem
estilos ou `vista.style = bim.styles.default` para restaurar o padrão.

## Seleção

Clique para selecionar, use Shift + clique para adicionar ou retirar
elementos e clique no fundo para limpar. A seleção é comum às vistas.

```python
bim.selected.color = "cyan"
vista.overlay = bim.Style(color="tomato") @ bim.selection
```

O destaque fica ciano nas demais vistas e vermelho nesta. Use
`@ bim.selection()` para fixar os elementos selecionados naquele instante.

## Recursos

- **Vistas** combinam modelos e elementos. Use `exclude` para retirar partes da vista.
- **Estilos** controlam cor, opacidade, visibilidade e materiais [pygfx](https://pygfx.org/) por elemento ou superfície IFC.
- **Consultas vinculadas** permitem passar uma função em vez de uma lista de elementos. `bim.update()` refaz as consultas após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os [exemplos em marimo](examples/) para explorar a API.
