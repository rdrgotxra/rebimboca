# Rebimboca — experimento de Styles

Nesta branch, `Style` define a representação e `View` guarda a vista,
mesmo quando não há janela aberta. Por enquanto, só o fundo é desenhado.
`visible` e `opacity` são resolvidos sobre chaves fictícias, sem modelos
ou IFC. Os exemplos históricos e benchmarks se referem à `dev`.

## Duas vistas no shell

Com Python 3.15, execute `poetry install` e `poetry run rebimboca`.
O console `asyncio` já importa `rebimboca as bim`. Com GLFW disponível,
execute uma linha de cada vez para observar as mudanças:

```python
papel = bim.Style(background="white")
noite = bim.Style(background="#202020")
planta = bim.View(style=papel)
corte = bim.View(style=papel + noite)
planta.show()
corte.show()
papel.background = "tomato"  # Only the plan changes.
del noite.background          # Both views now use the same color.
planta.close()
papel.background = "lightblue"
planta.show()                 # Reopens with the current color.
corte.close()
planta.close()
```

`show()` reutiliza a apresentação aberta. `close()` e o fechamento
pela janela conservam a definição da vista. `view.style = outro_style`
troca a composição. `background` é declarado no Style, nunca na View.
Aceita uma string, uma tupla ou um `pygfx.Color` válido. Se não houver
fundo declarado, a apresentação usa branco.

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

## Composição e resolução

```python
import rebimboca as bim

walls = {"wall"}
doors = {"door"}
paper = bim.Style(background="white")
ghost = bim.Style(opacity=0.3)
study = paper + ghost @ (walls | doors)
assert study() == {"background": "white"}
assert study("wall") == {"opacity": 0.3}
assert study("slab") == {}
```

`ghost @ walls` cria um Style restrito, como `ghost.on(walls)`.
`study()` e `study("wall")` consultam os efeitos, como `study.resolve()`
e `study.resolve("wall")`. Cada consulta devolve um novo dicionário.

O Python avalia `@` antes de `+`. Em `paper + ghost @ walls`, só `ghost`
fica restrito às paredes. Em `(paper + ghost) @ walls`, a restrição vale
para a composição inteira, que deixa de contribuir com o fundo.

Use `|` para unir conjuntos Python e `+` para sobrepor Styles. O antigo
`a | b` entre Styles não é mais aceito. `+` não soma valores: a última
declaração aplicável vence por propriedade, e as declarações locais vêm
depois das fontes. `resolve()` devolve as declarações para a vista inteira;
`resolve(element)` devolve as do elemento. Nenhum inclui valores padrão.

Tanto `+` quanto `.on()` criam um novo Style editável. `+` dá ao resultado
alcance próprio irrestrito, mesmo quando todas as fontes são restritas.
`.on()` limita as contribuições das fontes e as declarações locais do
resultado, sem limitar a edição das fontes:

```python
maquette = bim.Style(background="black", opacity=0.3)
detail = maquette.on(walls)
maquette.background = "white"
detail.opacity = 0.5
assert detail.resolve() == {}
assert detail.resolve("wall") == {"opacity": 0.5}
assert detail.resolve("door") == {}
```

`detail.background = "red"` gera `ValueError`: o fundo só pode ser
declarado em um Style de alcance próprio irrestrito.

`study += extra` equivale a `study = study + extra`: as vistas que já
usavam `study` continuam com a composição anterior. Para trocar apenas a
composição da planta, use `planta.style += extra`. Para alterar todas as
vistas que compartilham um Style, edite as declarações desse objeto.

### Restringir não é isolar

```python
from rebimboca.styles import hidden, visible

walls = {"wall_1", "wall_2"}
doors = {"door_1", "door_2"}
first_floor = {"wall_1", "door_1", "slab_1"}

hide = hidden()
show = visible()
review = hide + show.on(walls) + show.on(doors)
study = hide + review.on(first_floor)

for element in ("wall_1", "door_1", "slab_1", "wall_2"):
    print(element, study.resolve(element).get("visible", True))
```

O exemplo imprime `True` para a parede e a porta do primeiro
pavimento e `False` para os outros dois elementos. O `True` de
fallback fica fora da resolução de declarações. Em
`review.on(first_floor)` sozinho, `wall_2` não recebe declaração
alguma e aparece pelo fallback.

A leitura de `style.visible` devolve a declaração local, ou `None`.
`del style.visible` remove essa declaração. O operador `+` fixa a
ordem dos componentes e mantém suas referências. `.on()` captura
a seleção e acumula a interseção das restrições daquele Style,
abrangendo inclusive suas futuras declarações locais.

`opacity` aceita `int` ou `float` de 0 a 1, inclusive, com os
booleanos excluídos. A leitura e a remoção seguem o mesmo contrato
local de `visible`. A resolução aplica precedência por efeito.

```python
from rebimboca import Style

base = Style(visible=False, opacity=0.3)
study = base + visible().on(walls) + Style(opacity=0.7).on(first_floor)
assert study.resolve("wall_1") == {"visible": True, "opacity": 0.7}
assert study.resolve("wall_2") == {"visible": True, "opacity": 0.3}
assert study.resolve("slab_1") == {"visible": False, "opacity": 0.7}
```
