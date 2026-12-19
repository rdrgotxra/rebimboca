# Rebimboca — experiência com IFC

No [guia do shell ao desenho](GUIA.md), acompanhe duas paredes IFC
desde a declaração dos estilos até os pixels e a seleção por clique.

## Materiais e superfícies

`Style.material` aceita um material de malha do pygfx ou uma função que
recebe a superfície de origem. Ambos podem ser restritos com `@`.
O exemplo pressupõe um arquivo IFC aberto em `arch`.

```python
import pygfx as gfx
import rebimboca as bim

white = gfx.MeshPhongMaterial(color="ivory")
metal = gfx.MeshStandardMaterial(color="silver", metalness=0.9)
paper = bim.Style(material=white)
view = bim.View(source=arch, style=paper)
view.show()

columns = arch.by_type("IfcColumn")
view.overlay = bim.Style(material=metal) @ columns
del view.overlay

palette = {
    s: metal
    for s in arch.by_type("IfcSurfaceStyle")
    if "aço" in (s.Name or "").lower()
}
paper.material = palette.get
del paper.material
```

No shell, o edifício começa em marfim. O overlay metaliza apenas os
pilares, mesmo quando compartilham uma superfície com outros elementos.
Remover o overlay recupera o marfim. A função `palette.get` metaliza o
aço e devolve às outras superfícies a aparência do IFC. A última linha
recupera o IFC inteiro.

A última declaração aplicável de `material` vence por elemento.
A apresentação chama a função uma vez por superfície distinta usada
por ela em cada atualização. O argumento é a entidade `IfcSurfaceStyle`
ou `None` se a superfície não foi identificada. O retorno deve ser um
material de malha ou `None`. Este último pede a cor e a transparência
do IFC, mesmo que um Style anterior tenha definido outro material.
Sem sombreamento IFC, a apresentação usa cinza azulado.

Para manter o resto da maquete em marfim, explicite o padrão em Python.

```python
paper.material = lambda surface: palette.get(surface, white)
```

A API experimental anterior `materials=palette` passa a ser
`material=palette.get`. Editar a paleta ou o próprio objeto pygfx não
notifica a vista. Reatribua a função após uma edição ou atribua uma
nova instância de material. Guarde os arquivos enquanto usar as entidades.

`color` e `opacity` explícitos prevalecem sobre o material. O realce de
seleção é temporário. Para aplicar efeitos e habilitar o clique, o
visualizador pode reconstruir uma variante pelos parâmetros públicos
do material. Subclasses com construtores especiais podem exigir ajustes.
A importação não traz texturas, UVs ou canais de shaders especializados.

## Experimentos anteriores

Os [resultados da convergência](MATERIAIS.md) mostram o custo da
primeira apresentação e da reabertura com a API atual.

Compare o [preparo da geometria](RELATÓRIO.md) e as
[duas estratégias de malhas](RELATORIO.md) ou abra o
[roteiro de estudo](ESTUDO.md) para acompanhar os conceitos de Python.

Com o ambiente Poetry preparado, experimente duas vistas no Marimo:

```sh
poetry run marimo edit examples/ifc_marimo.py
```

Ajuste o caminho do C20 na segunda célula. As paredes ficam em tomate
na primeira vista e translúcidas na segunda. Use o controle de opacidade.
Clique em uma superfície para realçá-la em laranja nas vistas onde
estiver visível. Shift + clique alterna um item, clique no fundo limpa.
Clique em **Consultar seleção** para ler a procedência na primeira vista.
Feche as vistas antes de recriar a célula que as abriu.

No shell `poetry run rebimboca`, execute uma linha por vez:

```python
from pathlib import Path
import ifcopenshell as ifc
import rebimboca as bim
from rebimboca import styles

folder = Path.home() / "Documents/examples_ifc"
arch = ifc.open(str(folder / "C20-Institute-Var-2.ifc"))
walls = arch.by_type("IfcWall")
paper = bim.Style(background="ivory", color="#afbaca")
view = bim.View(source=arch, style=paper)
view.overlay = styles.alert @ walls
view.show()
```

Atribuir `source` a uma vista fechada registra os produtos. A primeira
chamada a `show()` ou `render()` triangula de forma síncrona os produtos
incluídos, descontando `exclude`. Ao mudar o conteúdo de uma vista aberta,
somente a geometria ausente é solicitada. Vistas do mesmo arquivo aberto
compartilham os triângulos. Fechar a janela conserva esses dados enquanto
alguma vista mantiver o arquivo entre suas fontes.

Após clicar em uma parede, experimente:

```python
selected = bim.selection()
[view.explain(item) for item in selected]
bim.select()
view.overlay = styles.ghost @ selected
image = view.render(size=(800, 600))
view.close()
```

`render` devolve pixels RGBA com novo enquadramento ortográfico.
Para reunir arquivos já abertos, use `view.source = arch, struct`.
## Atualizar modelos e seleções

Depois de editar os arquivos IFC em memória, use `bim.update()`.
A chamada recalcula as seleções vinculadas e invalida a geometria de
todos os arquivos usados pelas vistas. Se souber quais arquivos editou,
use `bim.update(arch)` ou `bim.update(arch, struct)` para restringir
a invalidação geométrica. Inclua todos os arquivos modificados.
O comando trabalha com os objetos abertos em memória, sem reler o disco.

Com `arch` aberto, compare uma função com o resultado de chamá-la.

```python
def walls():
    return arch.by_type("IfcWall")


fixed = bim.ghost @ walls()
linked = bim.ghost @ walls
view = bim.View(source=arch, overlay=linked)
detail = bim.View(source=walls)
context = bim.View(source=arch, exclude=walls)

# [Estudo] Depois de criar outra parede no arquivo em memória,
# [Estudo] confira os alcances dos dois estudos.
bim.update()
print(len(fixed.scope), len(linked.scope))
```

- `walls()` entrega os elementos escolhidos naquele momento. Listas,
  tuplas e geradores fornecidos diretamente também ficam congelados.
- `walls` entrega a função. A Rebimboca a chama ao receber a definição
  e uma vez por atualização, mesmo se várias vistas a compartilharem.
  Uma parede nova passa a integrar `linked`, `detail.source` e
  `context.exclude`. O estudo `fixed` conserva os elementos originais.
- Arquivos inteiros em `source`, `exclude` ou `@` acompanham seus produtos.
  Restrições sucessivas recalculam a interseção. Um estudo guardado
  separadamente também acompanha as atualizações.
- `bim.select(...)` mantém a escolha manual. `bim.ghost @ bim.selection`
  consulta essa escolha na atribuição e a cada atualização explícita.

As vistas e os estudos compartilham um contexto por interpretador Python.
Mesmo `bim.update(arch)` executa consultas ligadas a outros arquivos.
Uma falha em qualquer delas interrompe a atualização antes de invalidar
a geometria de `arch`.

As funções devem ser síncronas, sem argumentos e sem efeitos colaterais.
Devolva elementos, arquivos ou coleções deles. Evite consultar resultados
de outras vistas esperando que já estejam atualizados. Todas as seleções
vinculadas são avaliadas antes de publicar os resultados, inclusive numa
atualização direcionada. Se uma consulta falhar, as seleções anteriores
permanecem e a exceção chega ao chamador. Corrija a causa e repita a
atualização. Alterações feitas no próprio IFC permanecem.

Vistas fechadas adiam a triangulação até a próxima apresentação.
Remover fisicamente entidades ainda referenciadas ou reabrir arquivos
exige refazer as referências. Veja o [escopo](RELATORIO.md).

## Duas vistas no shell

Com Python 3.15, execute `poetry install` e `poetry run rebimboca`.
O console `asyncio` disponibiliza `rebimboca as bim` e os presets
`ghost`, `hidden` e `visible`. Com GLFW disponível, execute uma linha de
cada vez para observar as mudanças:

```python
paper = bim.Style(background="ivory")
plan = bim.View(style=paper)
section = bim.View(style=paper)
plan.show()
section.show()

plan.overlay = bim.Style(background="black")
plan.overlay = (
    bim.Style(background="lightblue"),
    bim.Style(background="black"),
)
paper.background = "tomato"
del plan.overlay

plan.close()
section.close()
```

As vistas começam em marfim. A planta fica preta ao atribuir um overlay;
acrescentar o azul-claro antes mantém o preto por cima (a última
declaração vence). Ao editar `paper`, só o corte muda para tomate,
porque a planta ainda tem o overlay preto. Remover `plan.overlay`
devolve à planta o mesmo fundo tomate do corte.

## Conteúdo e representação

Cada `bim.View()` começa vazia. A `View` reúne dois domínios:

- **Conteúdo** (`source`, `exclude`): quais elementos a vista representa.
- **Representação** (`style`, `overlay`): como eles aparecem. O `style`
  é a representação principal; o `overlay` é investigação transitória,
  aplicada depois, sem alterar o `style`.

O conteúdo é processado antes da representação. Sem `source`, nenhum
elemento aparece; `exclude` é exclusão absoluta e nenhum Style a reverte.

```python
import rebimboca as bim

walls = {"w1", "w2"}
paper = bim.Style(background="ivory", opacity=0.8)
night = bim.Style(background="#263648", opacity=0.6)
plan = bim.View(source={"w1", "w2", "door"}, style=paper)
plan.overlay = (
    bim.ghost @ walls,
    bim.Style(opacity=0.5) @ "w1",
    bim.hidden @ walls,
)

assert plan.resolve() == {"background": "ivory"}
assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
assert plan.resolve("w2") == {"opacity": 0.3, "visible": False}
assert plan.resolve("door") == {"opacity": 0.8}

saved = plan.overlay
plan.overlay[0].opacity = 0.1
assert plan.resolve("w1")["opacity"] == 0.5
assert plan.resolve("w2")["opacity"] == 0.1
del plan.overlay[0].opacity
plan.overlay = ()
plan.style = night
assert plan.resolve("w1") == {"opacity": 0.6}
plan.overlay = saved
assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
```

Editar um Style conserva sua posição. O segundo overlay continua
definindo a opacidade de `w1`. Em `w2`, vale a edição do primeiro.

### Combinar seleções

`source`, `exclude` e `@` aceitam elementos e coleções na mesma expressão.
Cada operação captura a união em um `frozenset`, sem repetições.

```python
walls = ["w1", "w2"]
doors = ("d1", "d2")
plan = bim.View()
plan.source = walls, doors
plan.exclude = "w2", ["d2"]
plan.overlay = bim.ghost @ (walls, doors)

assert plan.source == frozenset({"w1", "w2", "d1", "d2"})
assert plan.resolve("d1") == {"opacity": 0.3}
assert plan.resolve("w2") == {"visible": False}
```

Uma única restrição `ghost @ (walls, doors)` alcança a união. Duas
restrições sucessivas `ghost @ walls @ doors` calculam a interseção.

Strings, bytes e entidades IFC são elementos individuais. `None` representa
uma seleção vazia. Outros iteráveis são percorridos recursivamente.
Assim, mesmo dentro de uma lista, uma tupla como `("wall", 1)` fornece
dois elementos. Para uma chave indivisível, use um identificador como
`"wall:1"`. Um Style é inválido em qualquer nível da seleção.

Um elemento fora de `source` ou em `exclude` resolve para
`{"visible": False}`.

`style` e `overlay` aceitam um Style ou um iterável ordenado de Styles,
como uma lista, tupla ou gerador. A vista guarda uma tupla e rejeita
`set` e `frozenset`, pois a ordem define a precedência.

Para suspender uma investigação, guarde a tupla e use `del plan.overlay`.
O `style` permanece ativo. Para retomá-la, reatribua a tupla. Ela guarda
referências aos Styles, que continuam editáveis. Duas avaliações de
`bim.ghost @ walls` criam especializações distintas. Se você guardar o
resultado de uma avaliação e usá-lo em duas vistas, ambas acompanharão
as edições.

`view.resolve()` e `view.resolve(element)` devolvem dicionários novos,
mesmo sem janela. `show()` reutiliza a apresentação aberta. Fechar a
janela ou chamar `close()` conserva conteúdo e representação para a
próxima abertura.

`background` é declarado no Style, nunca na View. Aceita uma string, uma
tupla ou um `pygfx.Color` válido. Se não houver fundo declarado, a
apresentação usa branco; `view.resolve()` não inclui esse valor padrão.

## Marimo, Jupyter e scripts

Abra `poetry run marimo edit examples/styles_marimo.py` e troque a cor
no seletor. Em um notebook Marimo ou Jupyter, deixe `show()` como última
expressão da célula para exibir o canvas nativo:

```python
import rebimboca as bim

paper = bim.Style(background="white")
plan = bim.View(style=paper)
plan.show()
```

Em outra célula, execute `paper.background = "tomato"`. Use `plan.close()`
para liberar a apresentação. O RenderCanvas escolhe o backend ao abrir a
primeira vista. O shell e os notebooks já têm um loop de eventos. Em um
script desktop síncrono, `show()` inicia o loop e bloqueia até fechar as
janelas. Para abrir várias em sequência, use o shell ou uma função
assíncrona com `asyncio`.

## Gramática da View

| Expressão | Operação |
|---|---|
| `bim.View(source=..., exclude=..., style=..., overlay=...)` | Criar |
| `element in view` | Consultar pertencimento, independentemente da visibilidade |
| `view.source = ...` | Definir o universo |
| `view.exclude = ...` | Excluir elementos |
| `view.style = ...` | Representação principal |
| `view.overlay = ...` | Investigação |
| `del view.source` | Esvaziar o universo de elementos |
| `del view.exclude` | Remover todas as exclusões |
| `del view.style` | Remover a representação principal e manter os overlays |
| `del view.overlay` | Remover os overlays e manter a representação principal |
| `view.resolve()` / `view.resolve(element)` | Resolver |

## Gramática dos Styles

| Expressão | Operação |
|---|---|
| `bim.Style(...)` | Criar |
| `a @ walls` | Restringir |
| `a(...)` | Especializar |
| `a.opacity` | Ler o valor efetivo |
| `a.declared` | Ver as declarações locais |
| `a.source` / `a.scope` | Inspecionar vínculo e alcance |
| `a.opacity = 0.5` | Declarar localmente |
| `del a.opacity` | Remover a declaração local |
| `a.resolve(wall)` | Resolver por elemento |

A leitura de um setting devolve o valor **efetivo**: ele percorre a
linhagem e retorna a primeira declaração encontrada. `a.declared`
devolve uma cópia das declarações **locais**. `resolve(element)` resolve
por elemento, aplicando o alcance. Propriedades globais como
`background` não atravessam uma restrição: um Style restrito devolve
`None` ao ler `background`, mesmo que a origem o declare.

As três primeiras operações produzem Styles editáveis. `a()` cria uma
especialização sem declarações locais, ainda vinculada a `a`. Para
consultar, use `a.resolve()` ou `a.resolve(wall)`: `a()` não devolve mais
um dicionário e `a(wall)` não aceita argumentos posicionais.

### Presets compartilhados

`hidden`, `visible` e `ghost` são Styles comuns, com declarações locais
`visible=False`, `visible=True` e `opacity=0.3`, respectivamente.
Em scripts e notebooks, use `bim.ghost` ou importe os nomes:

```python
import rebimboca as bim
from rebimboca.styles import ghost, hidden, visible

assert ghost is bim.ghost is bim.styles.ghost
assert ghost.opacity == 0.3
faint = ghost(opacity=0.1)
ghost.opacity = 0.5
assert faint.resolve("wall") == {"opacity": 0.1}
del faint.opacity
assert faint.resolve("wall") == {"opacity": 0.5}
del ghost.opacity
assert ghost.opacity is None
assert faint.resolve("wall") == {}
ghost.opacity = 0.3
```

Editar um preset afeta seus consumidores no mesmo interpretador.
`del ghost.opacity` remove a declaração sem restaurar o valor inicial.
Para uma variação local, use `ghost()` ou `ghost(opacity=0.1)`. Para uma
definição sem vínculo com o preset, use `bim.Style(opacity=0.1)`.

### Restringir o alcance

`@` captura os elementos explícitos e vincula arquivos e consultas. Uma nova restrição
calcula a interseção com a anterior. Uma seleção vazia não atinge
nenhum elemento. O alcance se aplica inclusive às edições posteriores.

```python
walls = {"wall_1", "wall_2"}
floor = {"wall_1", "door_1"}
maquette = bim.Style(background="black", opacity=0.3)
detail = maquette @ walls @ floor
maquette.background = "white"
detail.opacity = 0.5
assert detail.resolve() == {}
assert detail.resolve("wall_1") == {"opacity": 0.5}
assert detail.resolve("wall_2") == {}
assert detail.resolve("door_1") == {}
```

Um Style restrito ignora o fundo da origem. Atribuir diretamente
`detail.background = "red"` gera `ValueError`.

### Especializar sem perder o alcance

`a(opacity=0.1)` declara a opacidade na especialização, não na fonte.
Ao remover a declaração, volta a valer a contribuição atual da fonte:

```python
wall_style = bim.ghost @ {"wall"}
faint = wall_style(opacity=0.1)
wall_style.opacity = 0.6
assert faint.resolve("wall") == {"opacity": 0.1}
assert faint.resolve("door") == {}
del faint.opacity
assert faint.resolve("wall") == {"opacity": 0.6}
```

O alcance é preservado inclusive para edições posteriores. Assim como
`wall_style`, `faint` não aceita uma declaração local de `background`.

### Remover uma declaração ou um overlay

Cada Style contribui com seus valores efetivos na posição em que aparece.
Por isso, remover uma declaração local pode revelar um valor herdado
que ainda tem precedência sobre outro Style da vista.

```python
paper = bim.Style(opacity=0.8)
accent = bim.Style(opacity=0.5)
faint = paper(opacity=0.3)
plan = bim.View(source="wall", style=(paper, accent), overlay=faint)

assert plan.resolve("wall") == {"opacity": 0.3}
del faint.opacity
assert plan.resolve("wall") == {"opacity": 0.8}
del plan.overlay
assert plan.resolve("wall") == {"opacity": 0.5}
```

Enquanto `faint` está no overlay, ele pode trazer de volta o valor de
`paper`. Ao retirar o overlay, `accent` volta a ter a última palavra.

### Restringir não é isolar

```python
from rebimboca.styles import hidden, visible

walls = {"wall_1", "wall_2"}
doors = {"door_1", "door_2"}
first_floor = {"wall_1", "door_1", "slab_1"}

study = bim.View(
    source=walls | doors | {"slab_1"},
    style=hidden,
)
study.overlay = visible @ (walls | doors) @ first_floor
assert study.resolve("wall_1") == {"visible": True}
assert study.resolve("door_1") == {"visible": True}
assert study.resolve("wall_2") == {"visible": False}
assert study.resolve("slab_1") == {"visible": False}
```

Aqui `walls | doors` une conjuntos Python. O `style` oculta todos os
elementos; o `overlay` torna visíveis as paredes e portas do primeiro
pavimento. Com um `style` vazio, os demais elementos ficariam sem
declaração de visibilidade.

A leitura de `style.visible` devolve o valor efetivo, herdado da origem
quando não há declaração local. `del style.visible` remove a declaração
local e volta a valer a contribuição da origem. O mesmo vale para
`opacity`, que aceita `int` ou `float` de 0 a 1, inclusive, excluindo
booleanos.
