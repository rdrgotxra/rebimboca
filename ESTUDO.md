# Rebimboca por dentro

Roteiro do núcleo de `experiment/overlays` adaptado à experiência IFC

**Como uma linha como `del faint.opacity` pode mudar o resultado de
duas vistas sem escrever em nenhuma delas?** Ao terminar o percurso,
tente explicar isso com os arquivos fechados. Depois abra o código e
confira quais objetos você esqueceu de mencionar.

## Como estudar

Abra o projeto no editor e, ao lado, um terminal na raiz do repositório.
Com o ambiente do projeto instalado, execute:

```sh
poetry run rebimboca
```

O shell já conhece `bim`, `ghost`, `visible` e `hidden`. Execute uma
linha por vez. Antes de pressionar Enter, anote sua previsão. Se a
resposta surpreender, procure a primeira linha do código que explica
a diferença. Em cada encontro, os exemplos recomeçam com objetos novos.
Pode sair com Ctrl+D e retomar em outro dia.

Use papel para desenhar objetos. Um retângulo para cada instância,
uma seta para cada referência. Escreva os nomes das variáveis **fora**
dos retângulos. Essa convenção vai fazer diferença já no primeiro dia.

| Encontro | Pergunta | Conceito de Python |
|---|---|---|
| 1 | Quantos objetos eu criei? | Módulos, nomes e identidade |
| 2 | Quem recebe uma atribuição? | Descritores e armazenamento |
| 3 | De quem é a opacidade? | Objetos chamáveis e geradores |
| 4 | O que fica congelado? | Operadores, iteráveis e conjuntos |
| 5 | Quem decide o que pertence à planta? | Normalização e sentinelas |
| 6 | Qual declaração vence? | Composição de dicionários |
| 7 | Quem avisa as janelas? | Observação e referências fracas |
| 8 | Quem mantém uma janela viva? | Callbacks, recursos e loop de eventos |

Reserve cerca de meia hora por encontro. Os seis primeiros independem
de uma janela. Nos dois últimos, use o shell em um desktop com GLFW.
Nos exemplos com identificadores abstratos, só o fundo é desenhado. As paredes e portas são
identificadores com os quais podemos investigar a representação.

## 1 · Quantos objetos eu criei?

Abra [a fachada do pacote](src/rebimboca/__init__.py) e
[os presets](src/rebimboca/styles.py). Localize a linha que cria
`ghost`. Agora conte quantas vezes o nome aparece nos dois arquivos.

```python
ghost is bim.ghost
bim.ghost is bim.styles.ghost
a = ghost
b = ghost()
c = bim.Style(opacity=0.3)
print(a, b, c)
print(a is ghost, b is ghost, c is ghost)
print(a.declared, b.declared, c.declared)
```

Os três aparecem como `Style(opacity=0.3)`. Apenas `a` é o próprio
preset. O desenho deve ter três retângulos. Ligue `a` e `ghost` ao
mesmo retângulo. Desenhe uma seta de `b` para ele. Deixe `c` separado.

O módulo `styles` cria o preset quando seu código é executado pela
primeira vez. Os imports em `__init__.py` tornam o objeto acessível por
outros nomes. `__all__` indica os nomes exportados por `import *`.
Procure qual instrução efetivamente coloca `ghost` na fachada.

**Experimento.** Mude apenas o nome local.

```python
a = c
print(a is c, ghost is bim.ghost)
```

Ambos são verdadeiros. Redirecione a seta de `a`. Como o desenho seria
diferente se você tivesse escrito `a.opacity = 0.7` antes de `a = c`?
Com presets compartilhados, vale responder no papel primeiro.

## 2 · Onde mora uma propriedade?

Abra [`_style.py`](src/rebimboca/_style.py). Comece pelo corpo de
`class Style` e encontre `opacity = Setting(...)`. Aquela linha roda
durante a criação da classe. Agora investigue dois momentos distintos.

```python
paper = bim.Style()
print(bim.Style.opacity.name)
print(paper.opacity)
paper.opacity = 0.6
print(paper.opacity, paper.declared)
print(vars(bim.Style)["opacity"] is bim.Style.opacity)
```

No acesso pela classe, você recebe o próprio objeto `Setting`. No acesso
por `paper`, recebe primeiro `None` e depois `0.6`. Procure o desvio em
`Setting.__get__`. Um **descritor** é um objeto que participa do acesso
a atributos quando está definido na classe.

| O que você escreveu | Onde acompanhar |
|---|---|
| `opacity = Setting(...)` no corpo da classe | `Setting.__init__` e depois `__set_name__` |
| `paper.opacity = 0.6` | `Setting.__set__` |
| `paper.opacity` | `Setting.__get__` |
| `del paper.opacity` | `Setting.__delete__` |

Abra `Style.__slots__`. Não há um slot chamado `opacity`. O descritor
guarda seu nome e as regras de validação, compartilhadas por todas as
instâncias. Cada instância guarda seus próprios valores em `_declared`.

```python
notes = paper.declared
notes["opacity"] = 0.2
print(notes, paper.declared)
print(isinstance(True, int))
```

Você verá `0.2` na cópia e `0.6` na declaração. A última expressão
devolve `True`. Agora leia `_validate_opacity`. Por que o autor precisou
tratar `bool` explicitamente?

**Desafio.** Execute isoladamente `paper.opacity = True`. Espere um
`TypeError`. Leia o traceback de baixo para cima e consulte
`paper.opacity` outra vez. Identifique por que o valor anterior sobrevive.

## 3 · Ler, escrever e apagar têm alcances diferentes

Continue em [`_style.py`](src/rebimboca/_style.py). Leia nesta ordem:
`Style.__call__`, `_lineage`, `Setting.__get__` e `__delete__`.

```python
paper = bim.Style(opacity=0.8)
faint = paper(opacity=0.3)
detail = faint()
print(detail.source is faint, faint.source is paper)
print([node.declared for node in detail._lineage()])
paper.opacity = 0.6
print(detail.opacity)
del faint.opacity
print(detail.opacity)
```

`bim.Style(...)` chama a classe. `paper(...)` chama uma instância
porque sua classe define `__call__`. Marque no desenho o objeto criado
em cada chamada.

```text
detail {}  ──source──▶  faint {opacity: 0.3}  ──source──▶  paper {opacity: 0.8}
```

Após editar `paper`, a leitura ainda encontra `0.3` em `faint`.
Apagar essa declaração permite chegar ao `0.6` atual de `paper`.
Nenhuma cópia precisou ser sincronizada.

**Observe o gerador em movimento.** Aqui vamos inspecionar um método
privado para estudar a implementação. O sublinhado indica que ele pode
mudar entre versões.

```python
path = detail._lineage()
print(next(path) is detail)
print(next(path) is faint)
print(next(path) is paper)
print(next(path, "fim"))
```

A cada `yield`, Python suspende a execução e conserva a variável
`node`. Encontre a linha que será executada quando você pedir o próximo
item. Por que a leitura de uma propriedade declarada em `detail` pode
terminar sem visitar `paper`?

**Segunda leitura.** Compare `__repr__` e `resolve`. Ambos percorrem
`_settings()` e usam `getattr`. Volte ao encontro 2 e explique por que
isso faz o descritor entrar em ação. Em `_settings`, `cls.__mro__`
contém as classes na ordem de busca de atributos. Compare com
`_lineage()`, que percorre instâncias escolhidas pelo usuário.

## 4 · Uma seleção congelada pode ter uma aparência viva?

Leia `element_set`, `_elements` e `Style.__matmul__` em
[`_style.py`](src/rebimboca/_style.py). O último método implementa `@`.

```python
walls = {"w1", "w2"}
floor = {"w1", "door"}
paper = bim.Style(background="ivory", opacity=0.8)
facade = paper @ walls
detail = facade @ floor
walls.add("w3")
facade.opacity = 0.4
print(facade.scope, detail.scope)
print(detail.resolve("w1"), detail.resolve("w2"))
print(detail.background, detail.resolve())
```

A fachada continua abrangendo as duas paredes originais. O detalhe
abrange apenas `w1`, a interseção. Sua opacidade passou a `0.4`.
A seleção foi capturada em um `frozenset`, enquanto a seta para
`facade` continua permitindo consultar suas declarações.

O fundo pertence à vista inteira. Ao restringir o Style, a leitura
de `background` devolve `None` e a resolução global devolve `{}`.
Localize em `__get__` e `__set__` como o código trata, respectivamente,
ler um fundo herdado e tentar declarar um fundo local sob restrição.

**União ou interseção?** Compare as duas formas de usar a vírgula e
o operador `@` com as seleções atuais. Lembre que `walls` ganhou `w3`.

```python
print((paper @ (walls, floor)).scope)
print((paper @ walls @ floor).scope)
```

Na primeira linha, siga o `yield from` de `_elements` até o `frozenset`
de `element_set`. As duas coleções fornecem elementos à mesma seleção.
Na segunda, localize em `__matmul__` onde a nova restrição reduz a
seleção anterior a `w1`.

**Compare os extremos.**

```python
print(paper.scope, (paper @ None).scope)
print((paper @ "wall").scope)
print((paper @ ["wall"]).scope)
```

`None` em `paper.scope` significa ausência de restrição. Como argumento
de `@`, seleciona o conjunto vazio. Por que converter diretamente
`"wall"` em `frozenset` produziria outro resultado? Experimente.
O mesmo problema surge com entidades IFC, que permitem iterar pelos
atributos. Procure como o código reconhece essas entidades sem carregar
o IfcOpenShell para uma simples lista de nomes.

## 5 · Uma porta escondida pertence à planta?

Abra [`_view.py`](src/rebimboca/_view.py). Comece por `View.resolve`.
Antes de executar, procure as condições que permitem sair do método
sem consultar nenhum Style.

```python
plan = bim.View(source=["wall", "door"], style=hidden)
print(plan.source, plan.style)
print("door" in plan, plan.resolve("door"))
plan.exclude = "door"
print("door" in plan, plan.resolve("door"))
plan.overlay = visible
print(plan.resolve("wall"), plan.resolve("door"))
del plan.exclude
print(plan.resolve("door"))
```

A resolução da porta é igual nas duas linhas, mas o pertencimento
muda de `True` para `False`. Siga `in` até `View.__contains__` e procure
onde `resolve` usa a mesma pergunta.
O overlay torna a parede visível imediatamente. A porta só volta a
responder aos Styles quando você remove a exclusão.

Agora siga `plan.exclude = "door"` de volta ao corpo da classe.
`Component(element_set)` guarda a função de normalização. Compare
o que ela produz ao receber uma porta e ao receber uma coleção vazia.

```python
print(bim.View.exclude._name)
print(bim.View.exclude.normalize("door"))
print(bim.View.exclude.normalize(()))
```

Você encontrará `_exclude`, um conjunto congelado com um elemento e
um conjunto congelado vazio. `__set_name__` calcula o nome privado.
Se `__set__` escrevesse de volta em `exclude` em vez de `_exclude`,
qual método seria chamado de novo?

Siga `Component.__delete__`. Ele entrega `()` ao mesmo método de
atribuição usado na escrita. Compare `bim.View.style.normalize(())`
com `bim.View.exclude.normalize(())`. Quem decide o tipo do resultado?

Compare os dois descritores. `Setting` procura a primeira declaração
na linhagem. `Component` lê um atributo já normalizado na própria vista.
Compare também `del plan.exclude` com `del faint.opacity` do encontro 3.

**Uma sutileza de Python.** Procure `_MISSING = object()` em
[`_style.py`](src/rebimboca/_style.py) e observe como `_view.py`
importa esse mesmo objeto.

```python
print(plan.resolve())
print(plan.resolve(None))
```

O primeiro resultado é `{}`, pois não há fundo. O segundo é
`{"visible": False}`, pois `None` foi passado explicitamente e está
fora do conteúdo da planta. O objeto sentinela permite reconhecer a
omissão do argumento por identidade, com `is`.

## 6 · A última edição vence?

Volte a `View.resolve` e siga a chamada até `resolve_sequence`, no fim
de [`_style.py`](src/rebimboca/_style.py). Copie a tabela abaixo para o
papel e cubra a coluna da direita antes de executar.

```python
paper = bim.Style(opacity=0.8, visible=True)
accent = bim.Style(opacity=0.5)
faint = paper(opacity=0.3)
plan = bim.View(source="wall", style=(paper, accent), overlay=faint)
print(plan.resolve("wall"))
accent.opacity = 0.1
print(plan.resolve("wall"))
del faint.opacity
print(plan.resolve("wall"))
del plan.overlay
print(plan.resolve("wall"))
```

| Momento | Opacidade da parede |
|---|---|
| Composição inicial | 0.3 |
| Edição de accent | 0.3 |
| Remoção da declaração de faint | 0.8 |
| Remoção do overlay | 0.1 |

A visibilidade permanece verdadeira. As propriedades são combinadas
individualmente. A terceira linha costuma ser a mais interessante.
Reconstrua esse momento e faça à mão o trabalho de `resolve_sequence`.

```python
plan.overlay = faint
result = {}
result.update(paper.resolve("wall"))
print(result)
result.update(accent.resolve("wall"))
print(result)
print(faint.declared, faint.resolve("wall"))
result.update(faint.resolve("wall"))
print(result == plan.resolve("wall"))
```

`faint.declared` está vazio, mas `faint.resolve("wall")` traz os valores
de `paper`. Eles entram novamente na composição, agora depois de
`accent`. A pergunta sobre a precedência tem duas partes:

1. Qual valor cada Style consegue fornecer, considerando sua linhagem?
2. Em que posição cada contribuição entra no dicionário da vista?

**Exercício.** Inverta `paper` e `accent` em `plan.style`. Preveja o
resultado com e sem overlay. Depois leia `style_sequence` e explique por
que um conjunto serve para as paredes e é rejeitado nessa composição.

## 7 · Duas janelas, uma edição

Abra [`_view.py`](src/rebimboca/_view.py) e
[`_viewport.py`](src/rebimboca/_viewport.py) lado a lado.
Deixe as janelas separadas no desktop. Pare a cada mudança de cor.

```python
paper = bim.Style(background="ivory")
review = paper()
plan = bim.View(style=review)
section = bim.View(style=paper)
print(len(paper._observers))
plan.show()
section.show()
print(len(paper._observers), len(review._observers))
```

As duas janelas devem abrir em marfim. A contagem de observadores de
`paper` passa de zero para dois. Apenas a planta observa `review`.
Desenhe as setas e explique como `_dependencies()` encontra `paper`
partindo de `review`.

```python
plan.overlay = bim.Style(background="black")
paper.background = "tomato"
print(plan.resolve(), section.resolve())
del plan.overlay
```

A planta fica preta. Ao editar `paper`, o corte muda para tomate e a
planta continua preta. Ao remover o overlay, a planta também muda para
tomate. **A planta foi avisada enquanto estava preta?**

Siga a edição de `paper.background` com o dedo no código:

```text
Setting.__set__       valida e grava a declaração
  Style._notify       percorre as vistas inscritas
    View._refresh     encaminha a vista à apresentação
      View.resolve    combina as contribuições
      Viewport.update compara a cor resolvida com a do material
        request_draw  solicita desenho se a cor mudou
```

Sim. A planta recalculou o fundo. A comparação em `Viewport.update`
evitou solicitar outro desenho. Procure em `_notify` o que acontece se
uma vista falhar. Por que guardar as exceções até terminar o percurso?

**Mude o caminho da execução.**

```python
plan.source = "wall"
plan.source = ["wall"]
plan.overlay = (review, review)
print(len(review._observers))
plan.close()
print(len(paper._observers), len(review._observers))
section.close()
```

Localize `instance._on_change(self)` em `Component.__set__`. Aqui,
`instance` é a planta e `self` é o descritor. Em `View._on_change`,
o mesmo descritor chega como `component`. Volte a `Component.__get__`
para explicar por que `View.style` e `View.overlay` permitem identificar
o atributo que mudou.

A primeira atribuição atualiza a apresentação sem rever inscrições.
A segunda produz o mesmo conjunto e termina cedo em `Component.__set__`.
A terceira revê as inscrições. `review` aparece três vezes na composição
e observa-se uma única inscrição. Após fechar a planta, as contagens
são um e zero.

Leia as duas diferenças de conjuntos em `_observe`. Escreva em português
quem sai e quem entra. Por que a composição usa uma tupla enquanto as
dependências usam um conjunto?

## 8 · O que termina quando fecho uma janela?

Comece por `View.show`. Localize o import de `Viewport` dentro do método.
Em seguida acompanhe a criação da cena, do fundo, da câmera, do canvas
e do renderer em [`_viewport.py`](src/rebimboca/_viewport.py).

```python
plan = bim.View()
print(plan, plan.resolve())
plan.show()
print(plan, plan.resolve())
plan.style = bim.Style(background="lightblue")
plan.close()
print(plan, plan.resolve())
plan.show()
```

A primeira janela deve ser branca, embora `resolve()` devolva `{}`.
Localize `_DEFAULT_BACKGROUND`. Depois do fechamento, a vista conserva
o azul-claro e pode abrir outra janela com essa cor.

Agora feche **pelo botão da janela**. Volte ao shell e execute:

```python
print(plan)
plan.close()
```

Procure `open=False`. Compare os caminhos de fechamento no código.
O evento nativo chama `_release`. O método `Viewport.close` também
chama `_release` em um bloco `finally`. Leia devagar a atribuição:

```python
callback, self._on_close = self._on_close, None
```

Esse é um trecho para ler no editor. Python avalia o lado direito antes
das atribuições. A variável local conserva a função e o atributo fica
vazio. Explique por que uma segunda chamada não volta a avisar a vista.

### Desenhe a duração dos objetos

- `Style._observers` é um `WeakSet`. Uma inscrição sozinha não mantém
  a vista viva. Procure `__weakref__` nos slots de `View`.
- `_open_viewports` mantém referências fortes às apresentações abertas.
  Isso permite escrever `bim.View().show()` sem guardar a vista numa
  variável. O callback `self._closed` é um método ligado à vista.
- `View._closed` desfaz as inscrições e limpa `_viewport`. Encontre
  quais atributos permanecem intactos.

### Volte ao começo do programa

Localize `[project.scripts]` em [pyproject.toml](pyproject.toml).
Siga o comando `rebimboca` até [`__main__.py`](src/rebimboca/__main__.py).
Por que o mesmo arquivo aparece como ponto de entrada e como valor
de `PYTHONSTARTUP`?

Na primeira função, `main()` prepara o ambiente e inicia o console
`asyncio`. No caminho POSIX, `os.execv` substitui o processo atual.
No Windows, `subprocess.call` aguarda o console. Quando o arquivo é
executado como inicialização do console, o ramo com `__spec__ is None`
disponibiliza os nomes usados desde o primeiro encontro.

```python
import asyncio

print(asyncio.get_running_loop())
```

Procure essa mesma chamada em `Viewport.show`. No shell o loop já
está ativo. Em um script síncrono comum, a chamada levanta
`RuntimeError` e o código inicia `loop.run()`. Isso explica por que
um script pode ficar aguardando o fechamento da primeira janela antes
de chegar à linha que abriria a segunda. Localize também o retorno
antecipado para o widget de notebook.

## Síntese · Explique uma alteração sem abrir o editor

Volte à pergunta inicial. Use uma folha em branco e um shell novo.

```python
paper = bim.Style(opacity=0.8)
faint = paper(opacity=0.3)
walls = faint @ {"w1", "w2"}
plan = bim.View(source={"w1", "w2"}, style=walls)
section = bim.View(source="w1", overlay=walls)
plan.overlay = bim.Style(opacity=0) @ "w2"
paper.opacity = 0.6
del faint.opacity
```

Antes de consultar o resultado, escreva quatro respostas. Marque em
cada uma onde a busca terminou e qual declaração, se houver, decidiu
a opacidade.

```python
print(plan.resolve("w1"), plan.resolve("w2"))
print(section.resolve("w1"), section.resolve("w2"))
```

<details>
<summary>Conferir o raciocínio</summary>

| Vista | Parede | Resultado | Motivo |
|---|---|---|---|
| Planta | w1 | `{"opacity": 0.6}` | A linhagem alcança paper |
| Planta | w2 | `{"opacity": 0}` | O overlay posterior fornece zero |
| Corte | w1 | `{"opacity": 0.6}` | O mesmo Style restrito é compartilhado |
| Corte | w2 | `{"visible": False}` | A parede está fora do conteúdo |

A remoção alterou um único dicionário, o de `faint`. Ambas as vistas
estavam fechadas. Nenhum observador precisou executar para que a próxima
consulta encontrasse o valor atualizado. O vínculo existe mesmo com as
janelas fechadas. As inscrições permitem atualizar automaticamente as
apresentações abertas.

</details>

**Último exercício.** Escreva uma versão de `resolve_sequence` em uma
folha, usando apenas um laço e um dicionário. Depois explique por que
essa pequena função pode ignorar janelas, seleções e linhagens.
Para cada responsabilidade ausente, encontre o trecho que a assume.
Esse mapa de responsabilidades é o produto final do estudo.
