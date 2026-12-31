# Rebimboca por dentro

Guia de leitura da Rebimboca.
O [tutorial](TUTORIAL.md) ensina a usar a biblioteca. O [contexto](CONTEXT.md)
registra decisões e alternativas. Aqui vamos seguir os objetos que uma
expressão Python cria, descobrir quem os conserva e acompanhar o que muda
até o próximo quadro.

- [1. O mapa geral](#1-o-mapa-geral)
- [2. Um estudo de mesa](#2-um-estudo-de-mesa)
- [3. Declaração e composição](#3-declaração-e-composição)
- [4. Conteúdo e consulta](#4-conteúdo-e-consulta)
- [5. Atualização e reatividade](#5-atualização-e-reatividade)
- [6. Do IFC ao quadro](#6-do-ifc-ao-quadro)
- [7. Materiais e contexto](#7-materiais-e-contexto)
- [8. Câmera e apresentação](#8-câmera-e-apresentação)
- [9. Do clique ao próximo quadro](#9-do-clique-ao-próximo-quadro)
- [10. Onde procurar no código](#10-onde-procurar-no-código)

## 1. O mapa geral

Uma vista pode responder “como devo representar esta parede?” antes de
calcular um único triângulo. O ponto em que a resposta vira uma imagem
é a fronteira mais útil para começar a leitura.

```text
                         DEFINIÇÕES
  arquivo, elementos, função ──► View.source
  Style ► View.style; Material ► View.material; Behavior ► View.behavior
  Selection ───────────────────► View.selection ◄──────────┐
  Camera opcional ─────────────► View.camera              │
                                  │                       │
                  resolve() / explain()                   │
                                  │                       │
                        show() / present()                │
                                  ▼                       │
                         UMA APRESENTAÇÃO                 │
       View._representation() ────────┐                    │
              │                      ▼                    │
       GeometrySource.shapes() ─► Palette.resolve()       │
                                     │                    │
                              Layout.update()             │
                                     ▼                    │
                           meshes + câmera local          │
                                     ▼                    │
                              renderer / canvas ──clique──┘
```

O diagrama mostra relações de uso. `resolve()` e `explain()` são vias de
inspeção. A renderização obtém o conteúdo por `View._representation()`.
Cada consulta a `View.resolve` produz um dicionário novo. A preparação
do desenho pode compartilhar `_frame` entre apresentações até a invalidação
ou o fechamento da última apresentação. Consultas pontuais dispensam o quadro.
Alterações de fundo preservam o quadro.

### A superfície pública inteira

O ponto de entrada é [__init__.py](src/rebimboca/__init__.py). Há treze
nomes em `__all__`. Alguns outros objetos chegam ao usuário como resultados.

| Nome | Pergunta do usuário | Estado ou operação correspondente |
|---|---|---|
| `View` | O que estou estudando? | Fonte, estilo, ambiente, cursor e câmera opcional |
| `Style` | Como organizar o conteúdo? | Fontes ordenadas, sem Settings |
| `Environment` | Em que ambiente? | Fundo e outras condições globais |
| `Behavior` | Como o conteúdo participa? | Visibilidade, clique e realce automático |
| `Setting` | Como declarar uma propriedade numa subclasse? | Descriptor com validação e notificação |
| `Selection` | Quais elementos podem mudar por interação? | Cursor mutável e callback opcional |
| `selection` | Qual cursor as vistas usam por padrão? | Uma instância compartilhada de Selection |
| `update` | Quando reler consultas e invalidar geometria? | Um ciclo síncrono com arquivos opcionais |
| `Material` | Como pintar o conteúdo? | Materiais irrestritos e declarações locais |
| `Camera` | Como compartilhar um ponto de vista? | Projeção e enquadramento declarativos |
| `presets` | Como começar com uma intenção conhecida? | Módulo com sete presets compartilhados |
| `element` | Como consultar um produto? | Caminho IFC ou função por elemento |
| `surface` | Como consultar um acabamento? | Caminho IFC ou função por superfície |

`style @ alvo` e `material @ alvo` devolvem uma `_Restriction`.
Operações entre seleções devolvem conjuntos vinculados.
`view.present(canvas)` devolve uma
`Presentation`. Nenhum desses tipos precisa ser importado para usar o
resultado.

## 2. Um estudo de mesa

O exemplo usa identificadores fictícios. Execute-o inteiro ou pare a cada
`assert`. Objetos Python simples bastam para investigar a resolução. A
extração geométrica desta versão reconhece entidades IFC.

```python
import rebimboca as bim

base = bim.Material(color="gray", opacity=0.6)
red = bim.Material(color="red")
walls = red @ {"wall"}
cursor = bim.Selection()
rules = base, walls
plan = bim.View(source=["wall", "door"], material=rules, selection=cursor)
detail = bim.View(source=cursor, material=base, selection=cursor)

assert plan.material is rules
assert plan.resolve("wall") == {"color": "red", "opacity": 0.6}
assert plan.resolve("door") == {"color": "gray", "opacity": 0.6}
assert detail.source() == frozenset()

cursor.set("wall")
assert detail.source() == {"wall"}
assert plan.resolve("wall")["color"] == "red"
report = plan.explain("wall")
assert report["presented"]["color"] == bim.presets.selected.material[0].color
assert [d["layer"] for d in report["decisions"]["color"]] == [
    "selection",
    "material",
    "material",
]

cursor.set()
del red.color
assert plan.resolve("wall")["color"] == "gray"
assert detail.resolve("wall") == {"visible": False}
```

Desenhe **uma** caixa para cada objeto. A mesma caixa pode receber várias
setas. Ao terminar o exemplo, apague somente a entrada `color` de `red`.
O vínculo entre a restrição e o estilo continua existindo.

```text
plan.material ─► (base, walls) ─► walls.source ─► red
                │              walls.selection() = {"wall"}
detail.material ───┘
plan.selection ───┐
detail.selection ─┼─► cursor ─► frozenset atual
_ViewSource ──────┘  (detail.source)
```

| Momento | Estado declarado | Estado resolvido para a parede | Estado apresentado |
|---|---|---|---|
| Inicial | Cinza na base, vermelho na regra | Vermelho, 0,6 | Igual ao resolvido |
| Após selecionar | Inalterado | Vermelho, 0,6 | Laranja, 1 |
| Após limpar e apagar a cor | Cinza na base, regra vazia | Cinza, 0,6 | Igual ao resolvido |

Aqui “apresentado” é o dicionário após o realce. Ainda faltam a aparência
IFC, o material gráfico, a iluminação e a composição dos pixels. Nenhuma
janela foi criada.

## 3. Declaração e composição

### Composição e declarações

Em [_definition.py](src/rebimboca/_definition.py), `_Node` guarda nome,
descrição e fontes fixas. `_Definition` acrescenta as declarações editáveis
por `Setting`. `Material`, `Behavior`, `Camera` e `Environment` só herdam fontes
irrestritas da própria família. `_Content` oferece `@` e consultas por alvo
a `Material`, `Behavior`, `Style` e `_Restriction`.

`Style` é um `_Node` sem Settings. `composition` guarda apenas os estilos
posicionais, inclusive os restritos. Os canais `material`, `behavior`, `camera` e
`environment` guardam as tuplas locais, aplicadas após as bases. Em `Style`,
as cinco sequências são fixas. Na vista, `view.style` guarda as bases e os
quatro canais locais podem ser substituídos independentemente delas.

### O contrato de `Composition`

O descritor interno `Composition` valida tanto as bases posicionais quanto
os canais nomeados. Sem família explícita, a classe que declara o descritor
define a família das bases. `Material`, `Behavior`, `Camera` e `Environment` usam
`composition = Composition()`. Em `Style` e `View`, leia os contratos assim:

| Entrada | `Style` (fixa) | `View` (substituível) |
|---|---|---|
| Estilos | `composition = Composition(restrictions=True)` | `style = Composition(Style, restrictions=True, replaceable=True)` |
| Acabamento | `material = Composition(Material, restrictions=True)` | `material = Composition(Material, restrictions=True, replaceable=True)` |
| Participação | `behavior = Composition(Behavior, restrictions=True)` | `behavior = Composition(Behavior, restrictions=True, replaceable=True)` |
| Ambiente | `environment = Composition(Environment)` | `environment = Composition(Environment, replaceable=True)` |

`channels()` valida as entradas dos construtores sem notificar observadores.
Na edição de uma vista, o descritor valida a sequência inteira antes da
troca. Reatribuir as mesmas referências na mesma ordem preserva os vínculos.
`del` equivale a atribuir `None`. A vista recebe `_composition_changed` uma
vez por troca, refaz os vínculos e escolhe o caminho da atualização gráfica.
O descritor não conhece a janela nem o renderizador.

Os canais descrevem quais fontes a composição aceita. A precedência e a
distinção entre conteúdo e ambiente permanecem em `Style` e `View`. Declarar
um descritor adicional por si só não inclui a família na resolução.

### Resolução de conteúdo e ambiente

O mesmo `_walk` segue as fontes de conteúdo, câmera ou ambiente de cada `Style`,
preservando caminhos em `explain`. A consulta global começa em `presets.default`,
segue os estilos e termina em `view.environment`. Um estilo com ambiente ou câmera,
mesmo aninhado, rejeita `@`. As fontes fixas permitem verificar isso na criação.

```python
study = bim.Style(material=(base, walls), name="Study")
scene = bim.Environment(background="ivory")
plan.environment = scene
assert study.composition == ()
assert study.material == (base, walls)
assert plan.resolve() == scene.declared == {"background": "ivory"}
assert study.resolve() == base.resolve()
assert study.resolve("wall") == base.resolve()
assert study.resolve("wall")["color"] == "gray"
```

Este trecho continua o exemplo anterior, depois de `del red.color`.

| Expressão | Onde o dado está | O que significa |
|---|---|---|
| `style.composition`, `material.composition` | `_composition` | Tupla de referências em ordem de aplicação |
| `style.name`, `style.description` | `_name`, `_description` | Rótulo editável e descrição editável |
| `scene.background` | `_declared` | Declaração para a vista inteira |
| `visible`, `selectable`, `color`, `opacity` | `_declared` | Declarações de conteúdo, aplicáveis também por superfície |
| `material.declared` | `_declared.copy()` | Uma cópia rasa das declarações locais |
| `style.resolve()` | Resultado transitório | Conteúdo irrestrito |
| `material.resolve()` | Resultado transitório | Propriedades gráficas locais e herdadas |
| `style.resolve(element, surface=s)` | Resultado transitório | Conteúdo conjunto de estilos e materiais para o par |
| `rule = style @ elements` | `rule.source`, `rule.selection` | Par imutável com referências vivas |
| `rule @ other` | Nova restrição | Mesma definição e todos os vínculos em `selections` |
| `rule.resolve(element)` | Mesmo resolvedor | Fora do alcance, devolve um dicionário vazio |

O alcance de `@` importa. Em `Style(material=(base @ walls_set, Material(opacity=0.4)))`, a
opacidade vale para todos. Em `Material(base, opacity=0.4) @ walls_set`,
toda a intervenção fica restrita. O ambiente não aceita `@`.

**Como ler um descriptor.** Em `Material.opacity`, Python chama
`Setting.__get__` sem instância e devolve o descriptor. Em `base.opacity`,
o mesmo método consulta somente o dicionário local. `__set_name__` registra
o nome na criação da classe. `__set__` valida e armazena antes de notificar.
`None` e `del` passam por `__delete__`. Zero e falso são declarações reais.

```python
class Drawing(bim.Material):
    line_weight = bim.Setting(
        int,
        default=1,
        doc="Line weight for the drawing exporter.",
    )


drawing = Drawing(line_weight=2)
assert drawing.resolve("wall") == {"line_weight": 2}
del drawing.line_weight
assert Drawing.line_weight.has_default
assert Drawing.line_weight.default == 1
assert drawing.resolve("wall") == {}
```

`Setting(rule, *, default=..., doc=None)` aceita
um tipo ou uma função de validação e transformação. Cada definição armazena
as declarações locais em `_declared`. `_walk` atravessa os agrupamentos e
entrega ao resolvedor apenas as definições com capacidade de declarar.

Use `Material` para aparência, `Behavior` para participação no desenho e
no picking e `Environment` para condições da cena. O resultado de conteúdo
é um dicionário plano: Settings de conteúdo com o mesmo nome disputam a
mesma chave. Geração de geometria, transformações e anotações
exigem examinar suas próprias dependências antes de escolher uma família.
Mantenha os parâmetros nativos explícitos nos construtores para preservar
as sugestões do editor e `help()`. As dicas de erro consultam os próprios
descriptors das famílias.

Omissão do default e default explícito igual a
None são distinguíveis por `has_default`. O default é metadado para quem
consome o resultado. A apresentação precisa saber usar uma nova propriedade.
O exemplo acima, por si só, não desenha linhas.

### A ordem de leitura do resolvedor

Leia a composição da esquerda para a direita, com os valores locais de
cada definição depois de suas fontes. A última declaração aplicável vence
**por propriedade** entre as duas famílias. Editar uma fonte preserva sua
posição. Para calcular o mesmo resultado em ordem de prioridade, basta
visitar as contribuições da direita para a esquerda, consultar os valores
locais antes das fontes e guardar o primeiro valor de cada propriedade.

Há dois percursos com finalidades distintas:

- `_definition.dependencies` segue a composição inteira, inclusive fontes
  vazias e regras fora do alcance atual. Cada definição entra uma vez nas
  dependências da vista. Todos os alvos de `@` contam para a invalidação.
- `_walk` visita apenas as contribuições aplicáveis. Teste o alcance
  antes de descartar uma definição repetida: em `Style(material=(red, red @ doors))`,
  uma parede recebe a primeira contribuição mesmo se falhar na segunda.

`explain` registra em `decisions` cada caminho completo, inclusive os de
uma fonte repetida ou de uma declaração que perdeu prioridade. O percurso
mantém a prioridade decrescente. `_values` informa o `status` ao registrar
cada entrada. Se o realce vencer, `explain` marca a contribuição anterior
como `overridden` e a da seleção como `winner`. `definition` identifica o objeto que
declarou o valor. Se uma consulta pendente puder impedir o realce, a
propriedade afetada fica em `waiting` e fora de `presented` até a decisão.
`resolved` continua indicando o resultado antes do realce.

### View como ponto de encontro

A assinatura é `View(*sources, name=None, description=None, selection=None,
source=None, style=None, material=None, behavior=None, environment=None, camera=None)`. Consulte
[_view.py](src/rebimboca/_view.py) e [_inspect.py](src/rebimboca/_inspect.py).

| Operação | Consequência |
|---|---|
| `view.source = value` | Vincula uma definição e, se o conjunto mudou, refaz a ligação geométrica |
| `view.source` | Expressão da vista. Os operadores aumentados substituem essa expressão sem editar o cursor |
| `view.source()`, `element in view` | Leem o conjunto atual antes da visibilidade. `del view.source` esvazia a vista |
| `view.style = a, b` | Compõe estilos de referência em ordem, preservando ajustes locais |
| `view.material`, `view.behavior` | Ajustes locais de aparência e participação por alvo |
| `view.environment = scene` | Sobrepõe o ambiente aos estilos sem reconstruir o conteúdo |
| `del view.environment` | Volta ao ambiente herdado dos estilos e de `presets.default` |
| `del view.style` | Remove só os estilos de referência |
| `view.selection` | Cursor escolhido na criação. Pode ser modificado, mas não substituído |
| `view.camera` | Tupla de ajustes locais; limpar restaura a câmera herdada ou a navegação livre |
| `view.name`, `view.description` | Rótulo editável usado no título e descrição editável |
| `view.resolve(element, surface=s)` | Fora da fonte devolve `{"visible": False}`. Dentro, reúne materiais e comportamentos sem realce. Omita `surface` para testar só o elemento |
| `view.explain(element, surface=s)` | Expõe `content`, `resolved`, `presented` e `decisions`, com `layer`, `definition`, `path`, `value` e `status` |
| `view.resolve()`, `view.explain()` | Consultam decisões globais, como o fundo |

`visible=False` ou `opacity=0` podem ocultar apenas uma superfície.
Uma regra posterior pode também revelar o vidro de uma janela oculta.
Por isso, antes de dispensar a geometria inteira, é preciso excluir a
possibilidade de uma exceção por superfície. `selectable=False` preserva
o desenho e permite que o clique atravesse a parte atingida. A seleção
programática continua atuando sobre o elemento.

## 4. Conteúdo e consulta

Em [_query.py](src/rebimboca/_query.py), `element` e `surface` criam
consultas adiadas. Uma restrição pode combinar conjuntos e predicados.
Só os conjuntos entram nas dependências de seleção. `_walk` verifica
os predicados no alvo corrente e `_values` valida os valores calculados
com o `Setting` de origem. Uma consulta sem dado cede a vez à próxima
declaração (`missing`). Uma consulta sem o alvo necessário mantém a decisão
pendente (`pending`). Valores concretos de prioridade menor ficam em
`waiting` enquanto a decisão está pendente e em `overridden` quando já
há uma vencedora. Consultas encobertas permanecem em `query` com
`status="unevaluated"` e `value=None`, sem executar a função.

`Evaluation` compartilha resultados por identidade da consulta e entidade
durante uma leitura pontual ou quadro. Quando a única consulta é um
predicado de elemento que abre uma restrição direta da vista, `_visible`
agrupa pelo resultado. A seleção e os demais alvos continuam na chave.
Consultas de valor e predicados protegidos por outras condições preservam
a avaliação por elemento. Antes da triangulação, uma condição que ainda
depende da superfície adia os predicados seguintes. Com consultas de
superfície, `_ResolutionGroup` distingue cada acabamento. `_ifc.selector_value`
reutiliza a análise de cada caminho durante essa leitura. O adaptador usa
o parser e o avaliador do IfcOpenShell 0.9 e recorre a `get_element_value`
se esses componentes internos não estiverem disponíveis.
A paleta continua reunindo
aparências iguais. Consultas executam durante a resolução; funções que
dependem de geometria podem antecipar custo antes da tesselação e devem
ser usadas com critério. Veja [os exemplos](README.md#consultar-atributos-nos-estilos).

Cada vista cria uma `_ViewSource` mesmo ao receber um cursor. Assim
`view.source -= terreno` usa a diferença de expressões e o setter da
vista. O cursor mantém seu próprio `__isub__` para edições compartilhadas.

A raiz usa uma referência fraca à vista para devolver `_content` em
leituras diretas. Durante consultas provisórias, depois da troca da
fonte ou quando a vista já foi liberada, a expressão calcula seu resultado
pelos operandos. O desenho usa `_content` diretamente. A leitura interna
`_snapshot` continua calculando os novos membros antes da publicação.

Em [_selection.py](src/rebimboca/_selection.py), `bind`
reutiliza um conjunto vinculado ou cria uma definição. `_elements` trata
entidades IFC, arquivos, textos e funções como unidades antes de percorrer
coleções. Isso evita decompor uma parede em seus atributos IFC.

| Entrada para `source=` ou `@` | Vínculo | Quando muda |
|---|---|---|
| Lista, conjunto ou gerador de elementos | Membros capturados em `_fixed` | Nova atribuição |
| Arquivo aberto | Arquivo em `_files` | Atualização explícita dos produtos |
| Função sem argumentos | Referência em `_queries` | Avaliação inicial e ciclos de atualização |
| Cursor ou conjunto derivado | Reutilização ou ligação por `_links` | Leitura da expressão com os membros atuais |
| `cursor()` ou `query()` produzindo elementos | Resultado fixo | Nova captura |

```text
_Expression     leitura, pertencimento e operadores
├─ _Source      membros fixos, arquivos, consultas e vínculos
│  └─ _ViewSource   raiz da vista, com acesso ao conteúdo confirmado
├─ Selection    cursor que o usuário modifica
└─ _Operation   função e dois operandos
```

`_mutable` indica se o próprio nó pode mudar. Uma operação pode produzir
outro resultado porque uma entrada mudou. Por isso `inputs` percorre
os vínculos mesmo quando o nó atual tem `_mutable = False`.

O cursor guarda seus membros em `_local`. Nas entradas que misturam
elementos, arquivos, consultas e grupos vinculados, `_local` reúne apenas
a parte capturada ou confirmada. As ligações de `_links` entram na leitura.
Uma operação binária guarda só a função e as duas referências.

`_Expression` e `_Elements` compartilham os operadores de `_Algebra`.
`_Elements` é um `frozenset` de membros capturados. Duas entradas fixas
produzem outro conjunto capturado. Uma expressão, um arquivo ou uma
consulta em qualquer lado preserva o vínculo através de `_Operation`.
Em `modelo - cursor()`, apenas o modelo segue vinculado. A avaliação
interna usa os métodos de `frozenset` diretamente para evitar construir
uma nova expressão ao calcular outra.

`_snapshot` adapta o resultado final e preserva a identidade quando
ele já é um `_Elements`. As projeções de diferenças de cursor, os
resultados intermediários e as chaves de lotes gráficos podem continuar
usando conjuntos nativos.

`group()` devolve um frozenset. A pilha de `_read` visita os operandos
antes da operação. Um dicionário temporário de resultados evita repetir
subexpressões compartilhadas. Ele dura uma leitura ou uma passagem de
resolução. Dois usos independentes de `group()` podem refazer as contas.

Para `element in group` e consultas pontuais de `resolve` ou `explain`,
`_matches` limita cada entrada aos candidatos da consulta antes de
executar as operações. A interseção com o mesmo conjunto de candidatos
distribui-se sobre união, interseção e diferença. É preciso preservar
a identidade de cada candidato. Se um lado contém só a janela e o outro
só o vidro, ambos têm uma correspondência, mas sua interseção é vazia.
Durante a avaliação de consultas externas ou o desenho, o resolvedor
usa os conjuntos completos do ciclo ou da passagem.

Uma função que lê o cursor só verá mudanças na próxima avaliação. Para reagir
imediatamente ao clique, forneça o próprio cursor ou componha conjuntos.

```python
changes = []
focus = bim.Selection(on_change=changes.append)
live = focus & {"wall", "door"}
snapshot = focus()
focus.set("wall", "roof")
assert live() == {"wall"}
assert not snapshot
focus |= {"door"}
focus -= {"wall"}
focus &= {"door"}
assert focus() == {"door"}
focus.set()
assert changes[-1] == frozenset()
```

`|`, `&` e `-` criam união, interseção e diferença vinculadas.
A classe privada `_Operation` aplica a função de `operator` sob demanda,
preservando a ordem dos operandos. As versões
`|=`, `&=` e `-=` alteram o cursor com os membros atuais e devolvem o
mesmo objeto. Por isso o setter de `view.selection` aceita a reatribuição
da própria referência que Python executa ao fim de `view.selection |= ...`.
A união de conjuntos continua disponível após a remoção de `|` entre estilos.

## 5. Atualização e reatividade

Há três caminhos. Observe **quem é notificado** em cada caso.

```text
Setting.__set__ / __delete__
    └─ _runtime.notify ─► _runtime.refresh ─► Presentation.update

Selection.set ─► cursor._local ─────┐
bim.update ────► refresh_inputs ────┴─► _affected_views ─► refresh

Camera._notify
    └─ apresentações inscritas ─► câmera local
```

O construtor usa `Setting._store` para validar e gravar sem procurar
consumidores. Depois da construção, o descriptor também chama
`notify` se algo mudou. Apagar equivale a atribuir `None`.
`refresh` invalida todas as vistas afetadas antes de avisar o primeiro
canvas, tanto para edições visuais quanto para atualizações explícitas.

### Uma alteração visual

Em `scene.background = "ivory"`, as vistas que usam `scene` recebem a notificação
mesmo se outra contribuição vencer. `Presentation.update(view_only=True)`
compara o fundo e a iluminação efetivos com os já aplicados. Se mudaram,
atualiza os mesmos objetos da cena e solicita desenho sem reconstruir
meshes. Uma edição de conteúdo invalida a vista e marca as
apresentações como pendentes. No próximo desenho, o primeiro canvas
recalcula a representação. Os demais reutilizam o resultado. Cada apresentação
usa sua paleta para os recursos gráficos por superfície.
`bim.update()` explícito mantém a sincronização imediata para comunicar
erros de extração ao chamador.

**Limite de `view_only`.** Edições e substituições de `Camera` e `Environment`
preservam `View._representation()`. Em cada apresentação, alternar `shadows`
agenda `_sync` para reagrupar as ocorrências conforme `cast_shadow` e
`receive_shadow`. Os flags pertencem à malha e ficam fora da chave de
material. Proxies de picking não projetam sombras. Desligar sombras permite
voltar a agrupar superfícies com a mesma aparência. Luz e bias
dispensam o reagrupamento.

A câmera ortográfica do sol cobre uma esfera em torno dos limites visíveis.
O alvo acompanha a origem local e o deslocamento temporário da câmera.
Sem projetores, receptores Phong ou intensidade solar, o passe fica inativo.
O mapa é o nativo do pygfx 0.18, de 1024 pixels por lado. A apresentação
reutiliza os limites enquanto o conjunto de `Occurrence` visíveis for
o mesmo. A nova tesselação substitui essas referências, mesmo quando
os identificadores IFC permanecem iguais.

Em cada preparação, `Palette` reutiliza a variante por grupo de regras e
superfície. O grupo preserva as declarações antes e depois do realce.
A decisão de projetar vem da primeira: `cast_shadow` explícito prevalece;
na ausência, a opacidade do material ou IFC e o alfa da cor devem ser 1.
Assim a opacidade do realce não muda a insolação ao selecionar um vidro.
Veja [os testes de sombras](tests/test_shadows.py).

Uma atribuição idêntica de material dispensa o redesenho.

Cada vista mantém dois conjuntos em `_dependencies`. Para descobrir quem
usa um material, `_runtime.notify` percorre o conjunto fraco `_live_views`
e verifica se o objeto pertence a `view._dependencies.definitions`.
A busca cresce com a quantidade de vistas vivas, inclusive fechadas.
Ela dispensa um percurso pelos elementos do modelo.

Ao trocar ou remover `view.style`, a vista executa `_bind_layers` antes
do primeiro redesenho. Isso substitui os conjuntos de definições e
seleções. Como as fontes são fixas, editar settings preserva os conjuntos.
Para uma consulta ou seleção alterada, `_affected_views` compara as
entradas modificadas com `view._groups()`. A distinção importante é
entre **quem pode mudar** e **qual conjunto se aplica**. Considere
`regra = bim.presets.hidden @ (cursor & paredes)`.

- `view._dependencies.scopes` conserva as expressões completas, inclusive
  as parcelas fixas. `inputs` extrai as entradas mutáveis para
  `_style_inputs`. `_source_inputs` acompanha a fonte independentemente.
- Em `cursor.set`, `select` calcula a diferença simétrica dos membros.
  Se o cursor passa de parede e porta para parede e janela, apenas porta
  e janela podem mudar de pertinência. A interseção com paredes dá vazio
  antes e depois nesse recorte. O quadro pode ser reaproveitado.
- `scope_changed` compara conjuntos, inclusive quando ambos são
  não vazios. Os dois dicionários de resultados parciais são comuns às
  vistas durante essa edição. O cálculo usa a mesma álgebra de `_read`.
  A restrição pode mencionar uma superfície ou seu nome, portanto o
  recorte não é limitado aos elementos que compõem a vista.
- O realce do cursor e a mudança da fonte podem exigir o redesenho por
  conta própria. Vistas sem quadro nem apresentação dispensam o teste
  dos alcances. Consultas externas seguem a invalidação conservadora.
- A representação precisa dos alcances completos das duas famílias.
  Compartilhar resultados entre elementos exige levar em conta a pertinência
  a cada alvo, a superfície consultada e o realce da seleção.
- Se a expressão for a fonte de uma vista, seus membros precisam estar
  disponíveis antes do desenho. `_affected_views` compartilha uma leitura
  entre vistas. `_rebind` mantém `_content` e a ligação geométrica em
  acordo antes de notificar os canvases. Se os membros permanecerem
  iguais, a fonte por si só não invalida o quadro.

### Uma edição no modelo ou na consulta

Em [_runtime.py](src/rebimboca/_runtime.py), `update` usa o registro de
entradas externas vivas, inclusive as de estilos sem vista. `update_view`
usa os vínculos da vista. Ambos entregam a `_update` as vistas, as entradas
e o recorte de arquivos para o mesmo ciclo de publicação.

| Chamada | Entradas reavaliadas | Invalidação geométrica |
|---|---|---|
| `bim.update()` | Todas as vistas e definições dinâmicas vivas | Arquivos das vistas atingidas |
| `bim.update(model)` | Todas as consultas vivas, pois podem cruzar arquivos | Só o arquivo indicado |
| `view.update()` | Fonte, cursor e dependências da vista | Arquivos das vistas explícitas e das fontes cujos membros mudaram |

Nenhuma chamada reabre o arquivo em disco.

1. `refresh_inputs` cria um `_Cycle`. Ele compartilha o resultado de uma
   função dentro do ciclo e detecta dependências cíclicas. As criações
   iniciais de vínculos independentes podem executar a função separadamente.
2. Uma consulta pode ler outra fonte durante o ciclo. `pending` contém
   os valores locais provisórios e `snapshots` as expressões já lidas.
   Só após todas as avaliações terem sucesso, `refresh_inputs` publica
   os novos valores locais e devolve as entradas que mudaram.
3. `_affected_views` revincula fontes alteradas, inclui consumidores dos
   arquivos verificados e invalida os stores alterados. Uma vista que
   compartilha apenas uma regra pode precisar redesenhar sem invalidar
   os arquivos dela. Se o IFC dessa vista mudou, inclua-o explicitamente.
4. `View._apply_update` decide redesenho e reenquadramento. Uma mudança de
   aparência preserva a câmera. Uma fonte disjunta pode pedir novo ajuste.
5. `refresh` tenta atualizar todas as apresentações atingidas. Erros de
   apresentação podem ser agrupados. Uma falha gráfica depois da publicação
   não desfaz a mudança lógica.

### Quem conserva quem

| Referência forte | Caminho inverso ou tempo de vida |
|---|---|
| View → fonte, estilo, cursor, câmera e `_dependencies` | `_live_views` mantém apenas referências fracas às vistas |
| Composições → fontes. Restriction → definição e seleções | O vínculo continua enquanto a composição existir |
| Expressão → operandos | Só as entradas com arquivos ou consultas entram no registro fraco `_external` |
| GeometrySource → stores dos arquivos | `_stores` mantém valores fracos |
| Presentation → View, materiais utilizados e layout | `View._presentations` mantém referências fracas |
| `_windows` → janelas desktop | Fechar a janela remove a entrada. `_panels` usa chaves e referências fracas |

Fechar uma vista encerra suas apresentações. Se uma variável conservar
a definição, ela mantém as entradas e os stores. O cursor global também
pode conservar entidades selecionadas. Para liberá-las, limpe o cursor
quando apropriado. A coleta de referências Python não mede memória nativa.

## 6. Do IFC ao quadro

Para repetir o percurso com um arquivo próprio, abra-o pelo IfcOpenShell.
O exemplo requer um modelo com paredes representadas.

```python
import ifcopenshell as ifc

model = ifc.open("architecture.ifc")
walls = model.by_type("IfcWall")
facade = bim.View(source=walls, name="Fachada")
facade.material = bim.Material(color="ivory")
image = facade.render(size=(640, 480))
assert image.shape == (480, 640, 4)
```

**Ao construir a vista**, `_ViewSource` captura a lista. A vista cria
`GeometrySource`, agrupa entidades por `element.file` e liga cada arquivo
ao seu `GeometryStore`. Nesse ponto não foi preciso triangular as paredes.
Se a entrada for o arquivo inteiro, `_ifc.products` busca candidatos
IfcProduct com representação e exclui espaços, aberturas e certas
representações 2D. Uma lista explícita segue a seleção do usuário.

**Ao pedir a imagem**, `render` abre uma apresentação temporária.
A mesma sequência central serve para um canvas persistente.

```text
Presentation._sync(view)
    visible, shapes = view._representation()     preparação compartilhada
    parts = palette.resolve(visible, shapes)     (elemento, superfície) → Part
    layout.update(parts)                         grupo → mesh e endereços
renderer.render(scene, camera)                   cena + câmera → quadro
```

`_draw` roda quando o canvas desenha. Solicitar um redesenho e receber
um quadro pronto são momentos diferentes.

### Três formas da mesma parede

Considere uma parede com acabamento A e acabamento B.

```text
GeometryStore.shapes[parede]
    A → Occurrence(geometria A, matriz)
    B → Occurrence(geometria B, matriz)

Palette.resolve(...)
    (parede, A) → Part(ocorrência A, material gráfico 1)
    (parede, B) → Part(ocorrência B, material gráfico 2)

Layout
    vários pares podem compartilhar um mesh
    a parede pode participar de vários meshes
```

Em [_ifc.py](src/rebimboca/_ifc.py), `prepare` calcula os elementos
ainda ausentes. A ausência da chave significa “ainda não solicitado”.
O valor None significa “solicitado sem forma utilizável”. O store guarda
o SHA-256 da serialização STEP do modelo em memória. `update()` compara
esse valor antes de descartar `shapes` e `pool`. Assim também detecta
edições diretas fora de transações. Se faltar uma assinatura confiável,
ou se o store tiver recebido formas de versões diferentes, a próxima
atualização descarta tudo, inclusive os resultados negativos.

Em [_ifc.py](src/rebimboca/_ifc.py), `triangulate` usa o iterador do
IfcOpenShell com coordenadas locais, vértices sem soldagem e até seis threads.
Durante `update()`, o iterador devolve o controle ao Python entre formas.
Nesses intervalos, a janela GLFW pode processar eventos, desenhar o quadro
anterior e mostrar quantas formas foram recebidas em relação aos produtos
solicitados. O processamento continua síncrono. A serialização, a espera por
uma forma complexa e o envio final à GPU podem interromper a interação.
O mapa por STEP id existe dentro do arquivo em processamento. Os índices
de `geometry.material_ids` apontam para a tabela local de estilos daquela
triangulação. `_surface_parts` encontra as entidades IfcSurfaceStyle,
agrupa faces e compacta vértices quando há várias superfícies. Uma
superfície sem identificação utilizável recebe a chave None.

### Dados de referência e precisão

Em [_geometry.py](src/rebimboca/_geometry.py), uma `Triangulation` descreve
a forma local. Uma `Occurrence` posiciona a forma. São dataclasses congeladas
com igualdade por identidade. Congelar os campos não protege o conteúdo
dos arrays contra escrita.

| Dado | Forma e tipo no caminho IFC | Produção e uso |
|---|---|---|
| Pontos de entrada | V × 3, float64 | Buffer do IfcOpenShell, em metros. A extração calcula o centro antes de reduzir a precisão |
| `positions` | V × 3, float32 | Coordenadas locais recentradas, usadas em instâncias ou na combinação |
| `indices` | F × 3, uint32 | Cada linha contém três índices de vértices locais de um triângulo |
| `normals` | V × 3, float32 ou None | Normais por vértice quando o buffer tem tamanho compatível |
| `transform` | 4 × 4, float64 | Matriz de posicionamento com compensação pelo centro retirado dos vértices |
| `Layout.origin` | 3 componentes em precisão dupla | Centro de referência da apresentação, recalculado quando necessário |
| `ends` | Lista de inteiros ou None | Fins exclusivos dos intervalos de faces de um mesh combinado. Instâncias usam outro caminho |

V e F dizem respeito à forma armazenada, depois de uma possível divisão.
`share` usa hashes dos buffers para procurar candidatos no pool do arquivo
e confirma a igualdade com NumPy. Duas ocorrências podem apontar para a
mesma triangulação e conservar matrizes distintas.

Para um vértice local `p`, a posição relativa à origem `o` equivale a
`R @ p + (t - o)`. A subtração em precisão dupla evita perder detalhes ao
converter posições grandes. A combinação transforma normais com a inversa
da parte linear para vetores-linha e renormaliza. A estratégia cuida da
precisão de desenho. Não realiza conversão cartográfica entre modelos.

### O que obriga a reconstruir um mesh?

Em [_meshes.py](src/rebimboca/_meshes.py), `plan` decide o particionamento
antes de criar objetos pygfx. `Layout.update` reconcilia o plano.

1. `bounds` transforma caixas locais. `_regions` separa posicionamentos
   distantes em células de 1.024 m em torno da origem.
2. `_instanced_geometries` conta repetições por região. Com pelo menos duas
   ocorrências, instancia se a região tem uma única forma, se há pelo menos
   32 repetições ou se a economia calculada chega a 65.536 bytes. São
   heurísticas internas, independentes da API pública.
3. `by_surface`, padrão, agrupa pela superfície original e pelo material.
   `by_material` permite reunir superfícies diferentes. Região e eventual
   forma instanciada também delimitam os lotes.
4. A chave `GroupKey` guarda membros, geometria repetida e célula.
   Se a origem e as ocorrências permanecem iguais, é possível trocar
   somente o material. Se membros deixam de formar um lote, o mesh e seus
   endereços antigos são removidos.
5. `_combine` transforma e concatena vértices, desloca índices e registra
   intervalos. Só inclui normais se todos os membros as possuem.
   `_instances` usa uma geometria local compartilhada e uma matriz por
   ocorrência em `gfx.InstancedMesh`.

**Limite do compartilhamento.** O arquivo pode compartilhar triângulos
na CPU entre vistas. O dicionário `Layout._shared` pertence a uma única
apresentação. Duas apresentações não têm garantia de compartilhar
`gfx.Geometry`, buffers ou alocações de GPU.

## 7. Materiais e contexto

Há duas perguntas no código. Qual declaração venceu para a parede?
Qual material vai desenhar cada superfície dessa parede?

| Objeto | Verbo | Implementação |
|---|---|---|
| `IfcMaterial` | Descrever uma associação construtiva | Consultado pelo usuário no modelo |
| `IfcSurfaceStyle` | Identificar um acabamento visual de origem | `_ifc._surface_parts` e `surface_appearance` |
| `Style.composition` | Distribuir acabamentos e intervenções | Estilos de referência em ordem |
| `bim.Material` | Compor propriedades parciais | Aparência |
| `bim.Behavior` | Controlar a participação | Visibilidade e seleção por clique |
| `gfx.MeshAbstractMaterial` | Desenhar a superfície | Material nativo criado ou reutilizado por `Palette` |

### Percorra uma janela com dois acabamentos

```python
clay = bim.Material(shading="flat", color="ivory")
glass = bim.Material(color="blue", opacity=0.3)
rule = glass @ {"window"} @ {"glazing"}
paper = bim.Style(material=(clay, rule))
analysis = bim.Material(color="orange", opacity=0.6)
example = bim.View(
    source=["window"], style=(bim.Style(material=analysis), paper)
)
report = example.explain("window", surface="glazing")
assert report["appearance"]["resolved"] == {
    "color": "blue",
    "opacity": 0.3,
    "shading": "flat",
}
assert report["presented"] == example.resolve("window", surface="glazing")
assert report["decisions"]["color"][0]["definition"] is glass
example.style = bim.Style(paper, material=analysis)
assert example.resolve("window", surface="glazing") == {
    "color": "orange",
    "opacity": 0.6,
    "shading": "flat",
}
frame = paper.explain("window", surface="frame")["appearance"]
door = paper.explain("door", surface="glazing")["appearance"]
assert frame["resolved"] == door["resolved"] == clay.declared
```

`rule.source` aponta para `glass`. Os alcances ficam em `rule.selections`.
Com um único conjunto, `rule.selection` dá acesso direto a ele. Com vários
alvos, o acesso singular levanta `AttributeError`. Para `Style`, `Behavior` e
`Material`, cada alvo deve conter o elemento, a superfície ou o nome exato
de um `IfcSurfaceStyle`. A janela satisfaz o primeiro alvo e o vidro o
segundo. A interseção dos conjuntos seria vazia. O nome distingue maiúsculas
e pode atingir superfícies de arquivos diferentes.

Em `@`, uma string pode corresponder à classe IFC (incluindo subclasses,
sem distinguir maiúsculas), ao `GlobalId`, `Tag`, número STEP (`"#42"` ou
`"42"`), nome do tipo ou nome de um material associado, inclusive herdado.
Nomes e identificadores exigem correspondência exata. O nome do produto
não entra na busca. Uma correspondência de produto vale para todas as suas
faces; `IfcSurfaceStyle.Name` também pode corresponder só à superfície.
Se houver coincidência entre nomes ou arquivos, passe a entidade desejada
ou encadeie outra condição, como `vidro @ "ifcwindow" @ acabamento`.

Em um IFC, substitua os nomes pelas entidades do arquivo. A malha já é
separada por `IfcSurfaceStyle` em `_ifc._surface_parts`. `Palette` recebe
as chaves reais `(elemento, superfície)`, inclusive superfície `None`.
Dois arquivos podem reutilizar números STEP. Nenhum índice novo usa
esses números isoladamente. Selecionar um `IfcMaterial` construtivo não
identifica automaticamente as faces que ele reveste.

Aplicar `(analysis, paper)` ou `(analysis, clay, rule)` dá o mesmo desenho.
No primeiro caso, `report["decisions"]["color"]` registra o azul do vidro,
o marfim da argila e o laranja do estudo, nessa ordem de prioridade. Inverter
as fontes muda a cor e a opacidade, preservando `shading`. A consulta aceita
o par informado sem verificar se ele existe na geometria.

### Da propriedade ao recurso gráfico

`View._visible` delega a [visible_groups](src/rebimboca/_representation.py)
o agrupamento dos elementos pelos alvos que satisfazem e pela presença
na seleção. Quando uma superfície pode mudar a decisão, `may_be_visible`
consulta apenas as declarações de `visible` e `opacity`. Uma decisão
pendente adia a leitura dos valores de menor prioridade. O quadro contém
candidatos à triangulação, inclusive elementos com exceções possíveis.

Para cada par, `Palette.resolve` consulta `_ResolutionGroup.for_surface`. O grupo
acrescenta os alvos satisfeitos pela superfície ou pelo nome e guarda o
resultado por superfície durante a vida do quadro. Uma parte oculta ou
com opacidade declarada zero fica fora do desenho antes do realce. Cada
apresentação conserva as variantes gráficas do quadro atual e até 1.024
variantes inativas para reutilização.
Uma edição visual pode reutilizar os triângulos de `GeometryStore`.

Em [_material.py](src/rebimboca/_material.py), `appearance` usa a cor e
`1 - Transparency` do IFC onde faltarem declarações, com cinza opaco na
ausência de dados. O resultado inclui a participação no picking. Em
`explain`, `appearance["resolved"]` reúne as propriedades de estilos e
materiais. Na vista, esse campo acompanha `presented`, inclusive o realce;
o `resolved` da raiz continua sem realce automático.
Com um `IfcSurfaceStyle`, `original` mostra os valores IFC e
`effective` mostra a aparência enviada ao renderer antes da iluminação.
`_Appearance` também é a chave da paleta. Campos inativos recebem `None`:
os parâmetros Phong em `model="unlit"`, a espessura fora do wireframe e
a cor de emissão inativa. O Phong usa intensidade padrão 1, com preto
como cor inicial. Preto em qualquer formato aceito e intensidade zero
compartilham a mesma chave de emissão `(None, 0)`. As declarações ficam disponíveis
para a próxima edição. `ghost` declara `model="unlit"`; `screen_bayer`
é uma política de cobertura interna, independente do modelo de luz.
`_make` constrói o material nativo somente se a variante faltar no cache.

O preset `ghost` agrupa `Behavior(selectable=False, cast_shadow=False)` e uma especialização
privada de `Material` com `screen_mask=True`. `MeshBasicMaterial` desenha
o modelo sem iluminação e `MeshPhongMaterial` o modelo padrão. `clay.pygfx`
constrói uma prévia independente sem IFC. Atribuir funções e
materiais nativos ao estilo deixou de ser suportado. Isso eliminou
a introspecção de construtores e as dependências descobertas no desenho.

`bim.Material(model="pbr", roughness=0.35, metallic=0.8)` usa o modelo
metallic-roughness do `MeshStandardMaterial` do pygfx. Os dois fatores
aceitam valores de 0 a 1, com padrões 0,5 e 0. `metallic` corresponde a
`metalness` no pygfx. Phong continua sendo o padrão. Os três modelos
preservam os valores declarados mesmo quando estão inativos.

### Presets são objetos compartilhados

Os módulos públicos `material`, `behavior`, `environment` e `camera`
constroem instâncias das respectivas famílias. `style` compõe essas mesmas
referências. `presets` reexporta os sete estilos originais por compatibilidade.
O console importa as cinco bibliotecas. A resolução usa os mesmos canais,
restrições e regras de precedência que as declarações do usuário.

`style.maquette` combina `material.cardboard` e `material.acrylic` com uma
consulta de superfície. A câmera e o ambiente são independentes, portanto
é possível restringir a maquete com `@`.

`presets.default` compõe um ambiente com `selected @ bim.selection`.
Cada vista usa seu próprio cursor para o realce automático. Quando a regra
vencedora de uma propriedade depende desse cursor, a declaração explícita
prevalece. Por exemplo, `bim.Material(color="red") @ vista.selection`
mantém a cor vermelha e recebe opacidade 1. Uma cor geral ou aplicada a uma
captura `vista.selection()` continua sujeita ao realce.


| Em [style.py](src/rebimboca/style.py) | Declaração inicial |
|---|---|
| `default` | Fundo `#e3e9ee` |
| `visible`, `hidden` | Visibilidade verdadeira ou falsa |
| `highlight`, `alert` | Cor `#ffb000` ou `#ff6347` |
| `selected` | Realce automático `#ff9d00`, opacidade 1 |
| `ghost` | Material uniforme sem iluminação, opacidade 0,25, clique atravessável |

`Style(presets.ghost, behavior=Behavior(selectable=True))` cria uma variação. Editar o próprio
preset afeta todos os usos. Aplicar apenas uma cor por cima de ghost
preserva as outras propriedades, inclusive a passagem do clique.

A transparência dos materiais padrão abaixo de opacidade 1 usa
`weighted_blend`. Já o contexto usa um MeshBasicMaterial criado sob demanda,
com máscara Bayer compartilhada em coordenadas de tela. Com a mesma cor
e cobertura, múltiplas superfícies cobrem as mesmas amostras. O padrão
pode ficar visível e divisões internas perdem contraste. O contexto testa
profundidade, mas não a escreve. O [teste offscreen](tests/test_presentation.py)
compara uma e doze paredes alinhadas, a oclusão por um primeiro plano
opaco e o clique com e sem seleção habilitada.

## 8. Câmera e apresentação

### O ponto de vista compartilhado

`Camera` segue as mesmas regras de herança e edição de `Material`.
A apresentação enquadra a geometria visível e usa o centro dos limites como
pivô quando faltam posição e alvo. `direction` aponta do observador para a cena.
Com `position` e `target`, esses dois pontos definem a direção.

```python
base = bim.Camera(projection="perspective", fov=45)
orbita = bim.Camera(base, target=vista.selection)
vista.style = bim.Style(camera=orbita)
vista.camera = bim.Camera(zoom=1.2)  # Ajuste local sobre o estilo
base.projection = "orthographic"  # Preserva fov para a próxima perspectiva
orbita.direction = (0, 0, -1)
orbita.up = (0, 1, 0)
del vista.camera  # Restaura a câmera do estilo
```

`target` aceita coordenadas de mundo, um produto, um conjunto, `vista.source`,
a seleção viva ou `vista.selection()` para congelar os membros. O alvo usa o
centro dos limites das partes visíveis do conjunto. Se ele ficar vazio, cada
apresentação conserva o último centro válido durante o vínculo. `width` e
`height` dimensionam a projeção; `depth_range` define os planos de recorte.

A navegação por mouse preserva as declarações. Câmeras de estilo permitem
navegação independente. Para sincronizar a navegação entre vistas abertas,
atribua a mesma câmera diretamente às duas, com as mesmas propriedades
efetivas. `render()` cria outra apresentação a partir da declaração.
Sem câmera local ou herdada, cada apresentação usa sua câmera livre.
`vista.explain()["camera"]` mostra os valores declarados efetivos e suas origens.

### Escolha do ambiente

| API de View | O que é criado e quem controla a duração |
|---|---|
| `show(size=(720, 540))` | Desktop reutiliza uma Viewport por vista. Sem loop asyncio ativo, entra no loop da janela. Em host de widget devolve o canvas |
| `present(canvas)` | Uma Presentation independente. O anfitrião controla o canvas e o loop |
| `render(size=(800, 600))` | Apresentação offscreen temporária, resultado NumPy RGBA em altura × largura × 4 |
| `save(path, size=(800, 600))` | Renderização temporária e escrita de PNG. Não captura a janela aberta |
| `close()` | Fecha todas as apresentações daquela vista e conserva a definição |

Em [_presentation.py](src/rebimboca/_presentation.py), `panel.canvas`
dá acesso ao canvas fornecido. Atribuir `panel.view = outra` tenta
revincular a apresentação e recuperar a anterior em caso de erro.
`panel.reset_framing()` marca o próximo ajuste. `panel.update(view)`
reconcilia o conteúdo da vista e solicita desenho quando necessário.
Esses dois últimos métodos servem à integração interna. Para reavaliar
consultas, use `bim.update`. `panel.close()` encerra só aquela apresentação.

```text
View.show ─► _viewport.show ─┬─ desktop ─► Viewport(Presentation)
                            └─ widget ──► View.present(canvas)
View.render ─► canvas offscreen ────────► Presentation ─► close no finally
View.present(canvas) ───────────────────► Presentation
```

Em [_viewport.py](src/rebimboca/_viewport.py), o host é detectado pela
capacidade do canvas de exibir um widget. No Marimo, conserve a vista em
uma célula estável e mostre o widget em outra. Reexecutar Python pode
substituir a variável por um objeto novo. As vistas que guardavam o objeto
anterior continuam apontando para ele. No console,
[__main__.py](src/rebimboca/__main__.py) inicia o REPL asyncio e expõe
`bim` e `ifc` pelo mecanismo PYTHONSTARTUP.

## 9. Do clique ao próximo quadro

1. `Presentation._pointer` acompanha pressionar e soltar o botão esquerdo.
   Deslocamentos maiores que quatro unidades do evento são tratados como
   arrasto. O evento traz objeto gráfico, índice de face e às vezes instância.
2. `Layout.pick` consulta `_ranges[mesh]`. Em um lote combinado com duas
   faces de A e três de B, os fins exclusivos são `[2, 5]`. A busca
   `bisect_right` associa 0 e 1 a A, 2 a 4 a B. A face 5 é inválida.
   No caminho instanciado, o índice da instância escolhe o par.
3. O resultado é `(elemento, superfície)`. A interação atual usa o elemento.
   Clique simples substitui o cursor. Shift alterna o membro. Fundo limpa.
4. `Selection.set` calcula a diferença simétrica em `_runtime.select`.
   Sem mudança, não há callback. Com mudança, o cursor publica o novo
   conjunto e o runtime procura vistas que observam essa entrada.
   O clique preserva o último resultado das consultas externas.
5. As vistas interessadas atualizam a aparência ou o próprio conteúdo.
   O callback `on_change` recebe o frozenset publicado, inclusive quando
   uma apresentação falha durante a atualização.

**Por que há um segundo grupo gráfico?** Um mesh selecionável que não
escreve profundidade pode deixar o picking sujeito à ordem do desenho.
`Layout._sync_proxy` espelha a geometria com material invisível que escreve
profundidade e picking. O proxy usa os mesmos endereços e acompanha as
matrizes de instância. É dispensado se a peça não for selecionável ou já
escrever profundidade. A regra de clique é independente da possibilidade
de selecionar pelo código com `cursor.set(element)`.

## 10. Onde procurar no código

As setas abaixo resumem as principais **dependências de módulos**. Algumas
importações são locais aos métodos, por exemplo para adiar a inicialização
gráfica ou evitar ciclos durante a importação. O sentido das notificações
em execução pode ser inverso.

```text
__init__ → _definition, _view, _style, _selection, _runtime, _camera, _material, _behavior, _environment, presets
presets → style, _selection, _definition
style → material, behavior, environment, _style, _query, _selection, _ifc
_style → _definition, _material, _behavior
_behavior → _definition
_environment → _definition, _validate
_material → _definition, _behavior, _ifc, _validate, pygfx (sob demanda)
_definition → _ifc, _selection, _validate; sob demanda: _runtime, _inspect, _material, _behavior e _environment
_view → _definition, _behavior, _environment, _style, _selection, _camera, _ifc, _runtime, _validate, presets, _representation
      → _inspect, _viewport, _presentation  (sob demanda)
_runtime → _camera, _environment, _selection, _ifc
_selection → _ifc, _definition, _runtime
_representation → _behavior, _definition, _ifc, _query
_inspect → _definition, _material, _ifc, _query, _representation
_ifc → _geometry
_viewport → _presentation → _material, _meshes, _environment, _view
_meshes → _geometry
```

### Percurso de leitura para reconstruir o sistema

| Leia primeiro | Experimento ou pergunta de controle | Testes para consultar |
|---|---|---|
| [Setting](src/rebimboca/_definition.py), [Style](src/rebimboca/_style.py) e [Material](src/rebimboca/_material.py) | Como um valor local ausente ainda permite uma resposta efetiva? | [Definições](tests/test_definitions.py) e [estilos](tests/test_styles.py) |
| [View](src/rebimboca/_view.py) e [inspeção](src/rebimboca/_inspect.py) | Desenhe duas vistas com uma única fonte de cor. Apague a contribuição vencedora | [Vistas](tests/test_view.py) e [decisões](tests/test_inspect.py) |
| [Seleções](src/rebimboca/_selection.py) | Compare uma lista, uma função, um cursor e o resultado de chamar o cursor | [Álgebra](tests/test_selection_algebra.py) |
| [Atualização](src/rebimboca/_runtime.py) | Qual ação muda membros sem limpar triângulos? | [Ciclos](tests/test_update.py) |
| [IFC e cache](src/rebimboca/_ifc.py) e [formas](src/rebimboca/_geometry.py) | Desenhe duas portas iguais em posições diferentes | [IFC](tests/test_ifc.py) e [geometria](tests/test_geometry.py) |
| [Materiais](src/rebimboca/_material.py) e [lotes](src/rebimboca/_meshes.py) | Quando trocar uma cor altera a composição de um mesh? | [Materiais](tests/test_material.py) e [meshes](tests/test_meshes.py) |
| [Câmera](src/rebimboca/_camera.py) e [apresentação](src/rebimboca/_presentation.py) | O que duas janelas podem compartilhar sem compartilhar o canvas? | [Câmera](tests/test_camera.py) e [apresentações](tests/test_presentation.py) |
| [Host](src/rebimboca/_viewport.py) | Feche uma janela. O que continua vivo? | [Hosts](tests/test_hosts.py) e [viewport](tests/test_viewport.py) |

Para uma revisão crítica, tente explicar três escolhas antes de mudar o
código. Por que manter dois percursos pela composição? Por que a identidade
de um lote dispensa o material na chave final? Em qual ponto um objeto
de apresentação passa a ser responsável por um estado que deveria ser
compartilhado? As respostas exigem seguir tanto as referências quanto os
efeitos observáveis.
