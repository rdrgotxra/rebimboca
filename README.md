# Rebimboca — Styles e overlays numerados

Nesta branch, `Style` define a representação e `View` guarda a vista,
mesmo quando não há janela aberta. Por enquanto, só o fundo é desenhado.
`visible` e `opacity` são resolvidos sobre chaves fictícias, sem modelos
ou IFC. Os exemplos históricos e benchmarks se referem à `dev`.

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

plan.overlays[20] = bim.Style(background="black")
plan.overlays[10] = bim.Style(background="lightblue")
paper.background = "tomato"
plan.overlays.enabled = False
plan.overlays.enabled = True
del plan.overlays[20]
plan.overlays.clear()

plan.close()
section.close()
```

As vistas começam em marfim. A planta fica preta e continua assim quando
você insere o azul-claro na prioridade 10. Ao editar `paper`, só o corte
muda para tomate. Desligar e religar os overlays alterna a planta entre
tomate e preto. Remover a prioridade 20 revela o azul-claro. Limpar a
coleção devolve à planta o mesmo fundo tomate do corte.

## Base e investigação

Cada `bim.View()` começa com um Style próprio vazio e uma coleção de
overlays vazia e habilitada. Atribuir `plan.style = night` troca a base
da planta e conserva suas intervenções. Editar um Style compartilhado
afeta todas as vistas que ainda o utilizam.

A vista resolve a base e depois percorre os overlays habilitados em
ordem numérica crescente. Para cada propriedade, vale a última
declaração aplicável, inclusive `False` ou `0`. As prioridades aceitam
inteiros negativos, zero e positivos, excluindo booleanos.

```python
import rebimboca as bim

walls = {"w1", "w2"}
paper = bim.Style(background="ivory", opacity=0.8)
night = bim.Style(background="#263648", opacity=0.6)
plan = bim.View(style=paper)
plan.overlays[10] = bim.ghost @ walls
plan.overlays[20] = bim.Style(opacity=0.5) @ "w1"
plan.overlays[15] = bim.hidden @ walls

assert list(plan.overlays) == [10, 15, 20]
assert plan.resolve() == {"background": "ivory"}
assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
assert plan.resolve("w2") == {"opacity": 0.3, "visible": False}
assert plan.resolve("door") == {"opacity": 0.8}

saved = plan.overlays.pop(20)
plan.overlays[10].opacity = 0.1
assert plan.resolve("w1")["opacity"] == 0.1
del plan.overlays[10].opacity
plan.overlays.enabled = False
plan.style = night
plan.overlays[20] = saved
assert plan.resolve("w1") == {"opacity": 0.6}
plan.overlays.enabled = True
assert plan.resolve("w1") == {"opacity": 0.5, "visible": False}
```

Use `list(plan.overlays.items())` para consultar prioridades e Styles.
Atribuir numa chave existente substitui só aquela entrada. Ler, apagar
ou retirar com `pop` uma chave ausente gera `KeyError`. A coleção aceita
edições enquanto desligada. `clear()` preserva a base e o valor de
`enabled`.

Cada entrada guarda o próprio objeto recebido. Duas avaliações de
`bim.ghost @ walls` criam especializações distintas. Se você guardar o
resultado e inseri-lo em duas vistas, as edições serão compartilhadas.

`view.resolve()` e `view.resolve(element)` devolvem dicionários novos,
mesmo sem janela. `view.style.resolve(element)` consulta só a base.
`show()` reutiliza a apresentação aberta. Fechar a janela ou chamar
`close()` conserva a base e os overlays para a próxima abertura.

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

## Gramática dos Styles

| Expressão | Operação |
|---|---|
| `bim.Style(...)` | Criar |
| `a @ walls` | Restringir |
| `a(...)` | Especializar |
| `a.resolve(wall)` | Consultar |
| `a.opacity = 0.5` | Declarar |
| `del a.opacity` | Remover uma declaração local |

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

study = bim.View(style=hidden)
study.overlays[10] = visible @ (walls | doors) @ first_floor
assert study.resolve("wall_1") == {"visible": True}
assert study.resolve("door_1") == {"visible": True}
assert study.resolve("wall_2") == {"visible": False}
assert study.resolve("slab_1") == {"visible": False}
```

Aqui `walls | doors` une conjuntos Python. A base oculta todos os
elementos. A intervenção torna visíveis as paredes e portas do primeiro
pavimento. Com uma base vazia, os demais elementos ficariam sem
declaração de visibilidade.

A leitura de `style.visible` devolve a declaração local ou `None`.
`del style.visible` remove essa declaração. O mesmo vale para `opacity`,
que aceita `int` ou `float` de 0 a 1, inclusive, excluindo booleanos.
