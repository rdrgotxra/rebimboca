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
claro e as aparências do IFC. Use `vista.style` para a representação de
trabalho e `vista.overlay` para estudos temporários.

```python
vista.style.background = "ivory"  # Altera apenas esta vista
bim.styles.default.background = "gray"  # Altera o padrão
vista.overlay = bim.Style(color="tomato") @ paredes
del vista.overlay  # Remove o estudo e preserva o fundo marfim
del vista.style  # Volta ao padrão cinza
```

Cada camada começa vazia e independente. Ao passar `style=papel`, a vista
usa o próprio objeto `papel`. Para personalizá-lo sem alterar outras
vistas, use `style=bim.Style(papel)`.

## Composição

Cada camada aceita um `Style` ou uma restrição criada com `@`. Combine fontes com
`bim.Style(a, b)`. A última fonte vence por propriedade e declarações
locais têm prioridade. A posição de `@` determina o alcance.

```python
azul = bim.Style(color="blue")
geral = bim.Style(azul @ paredes, opacity=0.5)  # Opacidade geral
local = bim.Style(azul, opacity=0.5) @ paredes  # Só nas paredes
vista.overlay = local
```

`local` é uma restrição. Consulte `local.selection()` para ver os elementos atuais.
Edite `local.style.opacity` para mudar a variação. Em `regra = azul @ paredes`,
`regra.style` aponta para o próprio `azul`. Editá-lo afeta todos os seus usos.

Para acrescentar uma intervenção, use `vista.overlay = bim.Style(vista.overlay, estudo)`.
Use `vista.resolve(elemento)` para consultar as propriedades do padrão,
do estilo de trabalho e do estudo, sem o realce do cursor.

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

## Compartilhar uma consulta

Passe uma função diretamente a `@`, `source` ou `exclude`. Se várias vistas
e estudos usarem o mesmo resultado, `bim.Selection` evita repetir a
consulta inicial.

```python
alvenaria = bim.Selection(lambda: modelo.by_type("IfcWall"))
detalhe = bim.View(source=alvenaria)
geral = bim.View(source=modelo, overlay=bim.ghost @ alvenaria)
atuais = alvenaria()  # Lê o resultado sem consultar o IFC novamente
```

Após editar o IFC, `bim.update()` atualiza as duas vistas com uma única
consulta. O conjunto `atuais` permanece fixo. Se já tiver uma restrição
como `regra = azul @ consulta`, reutilize `regra.selection` diretamente.

## Recursos

- **Vistas** combinam modelos e elementos. Use `exclude` para retirar partes da vista.
- **Estilos** controlam cor, opacidade, visibilidade e materiais [pygfx](https://pygfx.org/) por elemento ou superfície IFC.
- **Consultas vinculadas** permitem passar uma função em vez de uma lista de elementos. `bim.update()` refaz as consultas após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os [exemplos em marimo](examples/) para explorar a API.
