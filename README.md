# Rebimboca — experimento de Styles

Nesta branch, `Style` define a representação e `View` guarda a vista,
mesmo quando não há janela aberta. Por enquanto, só o fundo é desenhado.
`visible` e `opacity` são resolvidos sobre chaves fictícias, sem modelos
ou IFC. Os exemplos históricos e benchmarks se referem à `dev`.

## Rebimboca Studio (opcional)

Com Python 3.15, instale o extra Qt e abra o Studio:

```bash
poetry install -E studio
poetry run rebimboca studio
```

Também é possível iniciar com `poetry run python -m rebimboca.studio`.
Sem o extra, `poetry run rebimboca` continua abrindo o shell convencional.

O editor e o console compartilham uma sessão com `bim`, `ghost`, `hidden`
e `visible`. O exemplo inicial não é executado automaticamente. Pressione
**Ctrl+R** para ver a planta em marfim. Pressione **F6** e experimente no
console, uma linha por vez:

```pycon
>>> corte.show()
>>> paper.background = "tomato"
>>> planta.show()
>>> planta.overlay = paper(background="lightblue")
>>> del planta.overlay
```

O corte permanece azul-escuro durante a edição de `paper`. A planta
reaparece em vermelho-tomate, passa a azul-claro e volta ao vermelho.
Cada `show()` ativa uma vista no mesmo painel; `planta.close()` desativa
apenas a planta, sem fechar o Studio.

| Atalho | Ação |
|---|---|
| `Ctrl+Enter` | Executar a seleção ou a instrução de nível superior sob o cursor |
| `Shift+Enter` | Executar e avançar |
| `Ctrl+R` | Executar o documento inteiro na sessão atual |
| `Ctrl+O` / `Ctrl+S` | Abrir / salvar um arquivo Python em UTF-8 |
| `F6` | Alternar o foco entre editor e console |
| `Enter` no console | Enviar a linha; uma linha vazia conclui um bloco indentado |
| `↑` / `↓` no console | Navegar pelo histórico |
| `Ctrl+L` | Limpar a saída sem apagar os objetos da sessão |

Abrir, editar ou salvar não executa código. Reexecutar o documento não
reinicia o interpretador: `paper = bim.Style()` muda o nome `paper`, não
as referências que as vistas já guardavam. Salvar grava apenas o editor,
não as experiências do console. Execute apenas código de confiança: ele
roda no processo e na thread da interface, que fica ocupada até o retorno.

## Duas vistas no shell

Com Python 3.15, execute `poetry install` e `poetry run rebimboca`.
O console `asyncio` disponibiliza `rebimboca as bim` e os presets
`ghost`, `hidden` e `visible`. Com GLFW disponível, execute uma linha de
cada vez para observar as mudanças:

```python
papel = bim.Style(background="white")
noite = papel(background="#202020")
planta = bim.View(style=papel)
corte = bim.View(style=papel)
planta.show()
corte.show()
corte.overlay = noite
papel.background = "tomato"  # Only the plan changes.
assert corte.resolve() == {"background": "#202020"}
del corte.overlay            # Both views now use the same color.
planta.close()
papel.background = "lightblue"
planta.show()                 # Reopens with the current color.
corte.close()
planta.close()
```

`view.style` é a representação principal. `view.overlay` recebe um Style
opcional, que prevalece apenas nas propriedades e nos elementos em que
atua. Também é possível começar com `bim.View(style=papel, overlay=noite)`.
Para remover o Overlay, use `del view.overlay`. A leitura passa a devolver
`None`, mas atribuir `None` não é permitido. Remover ou trocar o Overlay
não altera a base nem desfaz edições feitas nos Styles compartilhados.

`view.resolve()` e `view.resolve(element)` consultam a composição completa,
mesmo sem janela. `view.style.resolve(element)` consulta só a base.
`show()` reutiliza a apresentação aberta. `close()` e o fechamento pela
janela conservam as duas definições para a próxima abertura.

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
| `a \| b` | Compor |
| `a @ walls` | Restringir |
| `a(...)` | Especializar |
| `a.resolve(wall)` | Consultar |
| `a.opacity = 0.5` | Declarar |
| `del a.opacity` | Remover uma declaração local |

As quatro primeiras operações produzem Styles editáveis. `a()` cria uma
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

### Composição e resolução

```python
import rebimboca as bim

walls = {"wall"}
doors = {"door"}
paper = bim.Style(background="white")
study = paper | bim.ghost @ (walls | doors)
assert study.resolve() == {"background": "white"}
assert study.resolve("wall") == {"opacity": 0.3}
assert study.resolve("slab") == {}
```

O Python avalia `@` antes de `|`. Em `paper | ghost @ walls`, só `ghost`
fica restrito às paredes. Em `(paper | ghost) @ walls`, a restrição vale
para a composição inteira, que deixa de contribuir com o fundo.

`|` une conjuntos Python ou sobrepõe Styles. A última declaração aplicável
vence por propriedade, e as declarações locais vêm depois das fontes.
`resolve()` consulta a vista inteira; `resolve(element)` consulta o elemento.
Cada consulta devolve um novo dicionário, sem valores padrão.

A seleção pertence ao Style, tanto na base quanto no Overlay. Para variar
uma propriedade entre seleções, componha Styles com alcances diferentes:

```python
from rebimboca import ghost

review = (
    bim.Style(opacity=0.8)
    | ghost @ walls
    | ghost(opacity=0.5) @ doors
)
assert review.resolve("wall") == {"opacity": 0.3}
assert review.resolve("door") == {"opacity": 0.5}
assert review.resolve("slab") == {"opacity": 0.8}
```

`a | b` tem alcance próprio irrestrito, mesmo com fontes restritas.
`@` limita as contribuições das fontes e as declarações locais do
resultado, sem limitar a edição das fontes:

```python
maquette = bim.Style(background="black", opacity=0.3)
detail = maquette @ walls
maquette.background = "white"
detail.opacity = 0.5
assert detail.resolve() == {}
assert detail.resolve("wall") == {"opacity": 0.5}
assert detail.resolve("door") == {}
```

`detail.background = "red"` gera `ValueError`: o fundo só pode ser
declarado em um Style de alcance próprio irrestrito.

`study |= extra` equivale a `study = study | extra`: as vistas que já
usavam `study` continuam com a composição anterior. O mesmo vale para
`@=`. Para trocar apenas a composição da planta, use `planta.style |= extra`.
Para combinar intervenções, primeiro atribua `planta.overlay = ghost @ walls`
e depois `planta.overlay |= hidden @ doors`.

### Especializar sem perder o alcance

`a(opacity=0.1)` declara a opacidade na especialização, não na fonte.
Ao remover a declaração, volta a valer a contribuição atual da fonte:

```python
wall_style = bim.ghost @ walls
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

review = hidden | visible @ walls | visible @ doors
study = hidden | review @ first_floor

for element in ("wall_1", "door_1", "slab_1", "wall_2"):
    print(element, study.resolve(element).get("visible", True))
```

O exemplo imprime `True` para a parede e a porta do primeiro
pavimento e `False` para os outros dois elementos. O `True` de
fallback fica fora da resolução de declarações. Em
`review @ first_floor` sozinho, `wall_2` não recebe declaração
alguma e aparece pelo fallback.

A leitura de `style.visible` devolve a declaração local, ou `None`.
`del style.visible` remove essa declaração. O operador `|` fixa a
ordem dos componentes e mantém suas referências. `@` captura
a seleção e acumula a interseção das restrições daquele Style,
abrangendo inclusive suas futuras declarações locais.

`opacity` aceita `int` ou `float` de 0 a 1, inclusive, com os
booleanos excluídos. A leitura e a remoção seguem o mesmo contrato
local de `visible`. A resolução aplica precedência por propriedade.

```python
from rebimboca import Style

base = Style(visible=False, opacity=0.3)
study = base | visible @ walls | Style(opacity=0.7) @ first_floor
assert study.resolve("wall_1") == {"visible": True, "opacity": 0.7}
assert study.resolve("wall_2") == {"visible": True, "opacity": 0.3}
assert study.resolve("slab_1") == {"visible": False, "opacity": 0.7}
```
