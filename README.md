# Rebimboca — Styles e overlays em sequência

Nesta branch, `Style` define a representação e `View` guarda a vista,
mesmo quando não há janela aberta. A geometria entra como um `Model`
convencional (sem conversão de IFC por enquanto); `visible` e `opacity`
atuam sobre os elementos desse modelo.

## Duas vistas no shell

Com Python 3.15, execute `poetry install` e `poetry run rebimboca`.
O console `asyncio` disponibiliza `rebimboca as bim` e os presets
`ghost`, `hidden` e `visible`. Com GLFW disponível, execute uma linha de
cada vez para observar as mudanças:

```python
paper = bim.Style(background="ivory")
plan = bim.View(base=paper)
section = bim.View(base=paper)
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

## Base e investigação

Cada `bim.View()` começa com `base` e `overlay` vazios. Atribuir
`plan.base = night` troca a base da planta e conserva suas
investigações. Editar um Style compartilhado afeta todas as vistas que
ainda o utilizam.

A vista resolve a base e depois o overlay, na ordem da sequência.
Para cada propriedade, vale a última declaração aplicável, inclusive
`False` ou `0`.

```python
import rebimboca as bim

walls = {"w1", "w2"}
paper = bim.Style(background="ivory", opacity=0.8)
night = bim.Style(background="#263648", opacity=0.6)
plan = bim.View(base=paper)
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
assert plan.resolve("w1")["opacity"] == 0.1
del plan.overlay[0].opacity
plan.overlay = ()
plan.base = night
assert plan.resolve("w1") == {"opacity": 0.6}
plan.overlay = saved
assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
```

`base` e `overlay` aceitam um Style ou uma sequência de Styles,
normalizados internamente para tuplas. `del plan.overlay` zera as
investigações e conserva a base. Para desligá-las sem perder, guarde a
tupla e reatribua depois. A tupla guarda referências: duas avaliações
de `bim.ghost @ walls` criam especializações distintas, mas se você
guardar o resultado e inseri-lo em duas vistas, as edições serão
compartilhadas.

`view.resolve()` e `view.resolve(element)` devolvem dicionários novos,
mesmo sem janela. `show()` reutiliza a apresentação aberta. Fechar a
janela ou chamar `close()` conserva a base e o overlay para a próxima
abertura.

`background` é declarado no Style, nunca na View. Aceita uma string, uma
tupla ou um `pygfx.Color` válido. Se não houver fundo declarado, a
apresentação usa branco; `view.resolve()` não inclui esse valor padrão.

## Modelos e geometria

Um `Model` é a estrutura que um conversor produz e a apresentação
consome: triângulos e, por triângulo, o id do elemento. Ainda não há
conversão de IFC; você o constrói diretamente.

```python
import numpy as np
import rebimboca as bim

model = bim.Model(
    positions=np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32
    ),
    indices=np.array([[0, 1, 2]], dtype=np.uint32),
    element_ids=np.array([0], dtype=np.int32),
)

bim.models.add(model)

plan = bim.View(base=bim.ghost @ {0})
plan.show()
```

`bim.models` é um registro forte compartilhado por todas as Views:
`models.add(*models)`, `models.remove(*models)` e `models.clear()`.
Adicionar ou remover um modelo atualiza as vistas abertas.

`View.overlay` investiga por elemento, usando os ids de `element_ids`:

```python
plan.overlay = bim.hidden @ {0}
del plan.overlay
```

`visible=False` não desenha os triângulos do elemento; `opacity` agrupa
os triângulos por transparência. `bim.Model` valida formas, tipos e
limites dos índices.

## Marimo, Jupyter e scripts

Abra `poetry run marimo edit examples/styles_marimo.py` e troque a cor
no seletor. Em um notebook Marimo ou Jupyter, deixe `show()` como última
expressão da célula para exibir o canvas nativo:

```python
import rebimboca as bim

paper = bim.Style(background="white")
plan = bim.View(base=paper)
plan.show()
```

Em outra célula, execute `paper.background = "tomato"`. Use `plan.close()`
para liberar a apresentação. O RenderCanvas escolhe o backend ao abrir a
primeira vista. O shell e os notebooks já têm um loop de eventos. Em um
script desktop síncrono, `show()` inicia o loop e bloqueia até fechar as
janelas. Para abrir várias em sequência, use o shell ou uma função
assíncrona com `asyncio`.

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

`@` captura uma seleção no momento da operação. Uma nova restrição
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

### Restringir não é isolar

```python
from rebimboca.styles import hidden, visible

walls = {"wall_1", "wall_2"}
doors = {"door_1", "door_2"}
first_floor = {"wall_1", "door_1", "slab_1"}

study = bim.View(base=hidden)
study.overlay = visible @ (walls | doors) @ first_floor
assert study.resolve("wall_1") == {"visible": True}
assert study.resolve("door_1") == {"visible": True}
assert study.resolve("wall_2") == {"visible": False}
assert study.resolve("slab_1") == {"visible": False}
```

Aqui `walls | doors` une conjuntos Python. A base oculta todos os
elementos. O overlay torna visíveis as paredes e portas do primeiro
pavimento. Com uma base vazia, os demais elementos ficariam sem
declaração de visibilidade.

A leitura de `style.visible` devolve o valor efetivo, herdado da origem
quando não há declaração local. `del style.visible` remove a declaração
local e volta a valer a contribuição da origem. O mesmo vale para
`opacity`, que aceita `int` ou `float` de 0 a 1, inclusive, excluindo
booleanos.
