# Rebimboca por dentro

Guia de leitura da Rebimboca, a partir da arquitetura de
[`e2b9b02`](https://github.com/rdrgotxra/rebimboca/tree/e2b9b02).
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
  Style, definição, regra, tupla ► View.layers
  Selection ───────────────────► View.selection ◄──────────┐
  Camera opcional ─────────────► View.camera              │
                                  │                       │
                  resolve() / explain()                   │
                                  │                       │
                        show() / present()                │
                                  ▼                       │
                         UMA APRESENTAÇÃO                 │
       View._visible() ───────────────┐                    │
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
Cada consulta a `View.resolve` produz um dicionário novo. Somente a
preparação do desenho cria `_frame`, com os elementos visíveis após o
realce e as formas solicitadas. As apresentações compartilham esse
resultado até a invalidação ou o fechamento da última apresentação.
Alterações de fundo preservam o quadro.

### A superfície pública inteira

O ponto de entrada é [__init__.py](src/rebimboca/__init__.py). Há nove
nomes em `__all__`. Alguns outros objetos chegam ao usuário como resultados.

| Nome | Pergunta do usuário | Estado ou operação correspondente |
|---|---|---|
| `View` | O que estou estudando? | Fonte, contribuições, cursor e câmera opcional |
| `Style` | Que composição quero reutilizar? | Tupla fixa de camadas |
| `Display` | Como intervir nos elementos? | Visibilidade, seleção, cor e opacidade |
| `Environment` | Que fundo usar? | Declaração global |
| `Setting` | Como declarar uma propriedade numa subclasse? | Descriptor com validação, domínio e notificação |
| `Selection` | Quais elementos podem mudar por interação? | Cursor mutável e callback opcional |
| `selection` | Qual cursor as vistas usam por padrão? | Uma instância compartilhada de Selection |
| `update` | Quando reler consultas e invalidar geometria? | Um ciclo síncrono com alvos opcionais |
| `Material` | Que aparência cabe a cada superfície? | Fontes, restrições e declarações |
| `Camera` | Como compartilhar um ponto de vista? | Estado em coordenadas de mundo e observadores |
| `presets` | Como começar com uma intenção conhecida? | Sete objetos compartilhados |

`style @ elementos` devolve uma `Restriction`. Operações entre seleções
devolvem conjuntos vinculados. `view.present(canvas)` devolve uma
`Presentation`. Nenhum desses tipos precisa ser importado para usar o
resultado.

## 2. Um estudo de mesa

O exemplo usa identificadores fictícios. Execute-o inteiro ou pare a cada
`assert`. Objetos Python simples bastam para investigar a resolução. A
extração geométrica desta versão reconhece entidades IFC.

```python
import rebimboca as bim

base = bim.Display(color="gray", opacity=0.6)
red = bim.Display(color="red")
walls = red @ {"wall"}
cursor = bim.Selection()
rules = base, walls
plan = bim.View(source=["wall", "door"], layers=rules, selection=cursor)
detail = bim.View(source=cursor, layers=base, selection=cursor)

assert plan.layers is rules
assert plan.resolve("wall") == {"color": "red", "opacity": 0.6}
assert plan.resolve("door") == {"color": "gray", "opacity": 0.6}
assert detail.source() == frozenset()

cursor.set("wall")
assert detail.source() == {"wall"}
assert plan.resolve("wall")["color"] == "red"
report = plan.explain("wall")
assert report["presented"]["color"] == bim.presets.selected.color
assert [d["layer"] for d in report["decisions"]["color"]] == [
    "selection",
    "style",
    "style",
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
plan.layers ─► (base, walls) ─► walls.style ─► red
                │              walls.selection() = {"wall"}
detail.layers ───┘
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

### Composição e herança

Em [_definition.py](src/rebimboca/_definition.py), `_Contribution` é o
ancestral comum de `Style` e `_Definition`. Ambos guardam referências em
`_sources`, privado, e oferecem `resolve` e `explain`. Há duas formas
de construir a árvore:

- `Style(*layers, name=None, description=None)` agrupa as mesmas camadas
  aceitas por `View.layers`: estilos, definições e restrições. A tupla
  `style.layers` é fixa. `Style` não possui settings nem `declared`.
- `_Definition` acrescenta declarações locais validadas por `Setting`.
  `Display`, `Environment` e `Material` expõem `bases` e `declared`.
  Cada uma aceita apenas bases da própria família. A validação considera
  a origem das restrições. `Environment` é global e rejeita `@`.

Compare [_style.py](src/rebimboca/_style.py) e
[_material.py](src/rebimboca/_material.py) com os validadores de
[_validate.py](src/rebimboca/_validate.py).

```python
paper = bim.Environment(background="ivory")
display = bim.Display(base, walls)
study = bim.Style(paper, display, name="Study")
assert study.layers == (paper, display)
assert display.bases == (base, walls)
assert display.color is None
assert paper.declared == {"background": "ivory"}
assert study.resolve() == {
    "background": "ivory",
    "color": "gray",
    "opacity": 0.6,
}
assert study.resolve("wall")["color"] == "gray"
```

Este trecho continua o exemplo anterior, depois de `del red.color`.

| Expressão | Onde o dado está | O que significa |
|---|---|---|
| `Style(*layers, ...)` | `_sources` | `style.layers` expõe a tupla em ordem de aplicação |
| `style.name`, `style.description` | `_name`, `_description` | Rótulo somente leitura e descrição editável |
| `paper.background` | `_view` | Declaração para a vista inteira |
| `visible`, `selectable`, `color`, `opacity` | `_element` | Declarações por elemento |
| `display.declared` | União dos dois dicionários | Uma cópia rasa das declarações locais |
| `style.resolve()` | Resultado transitório | Todas as declarações irrestritas, inclusive o fundo |
| `style.resolve(element)` | Resultado transitório | Propriedades aplicáveis ao elemento |
| `rule = style @ elements` | `rule.source`, `rule.selection` | Restrição imutável; `rule.style` também aponta para a origem |
| `rule @ other` | Nova restrição | Mesmo estilo e interseção vinculada dos alcances |
| `rule.resolve(element)` | Mesmo resolvedor | Fora do alcance, devolve um dicionário vazio |

O alcance de `@` importa. Em `Display(base @ walls_set, opacity=0.4)`, a
opacidade local vale para todos. Em `Display(base, opacity=0.4) @ walls_set`,
toda a intervenção fica restrita. Um fundo sob uma restrição é ignorado
na resolução global. Restringir uma regra preserva o restante do conteúdo.

**Como ler um descriptor.** Em `Display.opacity`, Python chama
`Setting.__get__` sem instância e devolve o descriptor. Em `display.opacity`,
o mesmo método consulta somente o dicionário local. `__set_name__` registra
o nome na criação da classe. `__set__` valida e armazena antes de notificar.
`None` e `del` passam por `__delete__`. Zero e falso são declarações reais.

```python
class Drawing(bim.Display):
    line_weight = bim.Setting(
        int,
        "element",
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

`Setting(rule, scope, *, default=..., doc=None)` aceita
um tipo ou uma função de validação e transformação. Os domínios são
`"element"` e `"view"`. Omissão do default e default explícito igual a
None são distinguíveis por `has_default`. O default é metadado para quem
consome o resultado. A apresentação precisa saber usar uma nova propriedade.
O exemplo acima, por si só, não desenha linhas.

### A ordem de leitura do resolvedor

`resolve` usa uma pilha. Começa pela última contribuição, testa o
alcance, visita as declarações locais antes das fontes e só então desce
para elas. `resolve` usa `setdefault` para guardar o primeiro valor
encontrado de cada propriedade. Portanto a última intervenção aplicável
vence **por propriedade**. Editar uma fonte antiga preserva sua posição.

Para explicar o resultado, `_inspect._trace` passa a função local
`record` ao mesmo resolvedor. Ela recebe o índice da camada, o caminho,
a definição e os valores aplicáveis. Assim, uma fonte usada duas vezes
pode aparecer em dois caminhos sem duplicar a contribuição material.
O desenho comum dispensa o registro dos caminhos.
No relatório da vista, `layer="style"` continua identificando as camadas
atribuídas. As chaves `style` e `definition` apontam para a mesma origem,
inclusive quando a declaração vem de um `Display`.

Há duas caminhadas com finalidades distintas.

- `_definition.dependencies` segue `_sources` (`layers` nos estilos e
  `bases` nas definições), inclusive as contribuições que
  ainda não contribuem. Um diamante inclui cada definição uma única vez
  por vista. O percurso reúne todas as seleções em `scopes` e separa em
  `style_scopes` as que restringem estilos ou intervenções de `Display`.
- `resolve` calcula o que vale agora. A verificação de pertencimento
  vem antes da deduplicação. Em `Style(red, red @ doors)`, uma parede
  pode receber a primeira contribuição mesmo quando falha na segunda.

Ao resolver estilos, `resolve` separa as contribuições materiais antes
de testar seus alcances. A chave de resultado `material` conserva uma
fonte ou tupla de fontes na ordem de aplicação. `declared` continua
limitado aos settings locais. A paleta e a inspeção resolvem as regras
materiais com `material_scope=True` quando conhecem a superfície,
inclusive quando a superfície é `None`. Consulte o capítulo 7.

### View como ponto de encontro

A assinatura é `View(*, name=None, description=None, selection=None,
source=None, layers=None, camera=None)`. Consulte
[_view.py](src/rebimboca/_view.py) e [_inspect.py](src/rebimboca/_inspect.py).

| Operação | Consequência |
|---|---|
| `view.source = value` | Vincula uma definição e, se o conjunto mudou, refaz a ligação geométrica |
| `view.source` | Expressão da vista. Os operadores aumentados substituem essa expressão sem editar o cursor |
| `view.source()`, `element in view` | Leem o conjunto atual antes da visibilidade. `del view.source` esvazia a vista |
| `view.layers = a` | Guarda a referência ao estilo, definição ou restrição. Editar uma definição afeta seus demais usos |
| `view.layers = a, b` | Guarda a própria tupla plana, inclusive se houver uma única camada. Listas e tuplas aninhadas são rejeitadas |
| `view.layers = None`, `del view.layers` | Revelam `presets.default`. A tupla vazia também deixa valer a base |
| `view.selection` | Cursor escolhido na criação. Pode ser modificado, mas não substituído |
| `view.camera` | Câmera explícita ou None. Atribuir None ou apagar restaura a câmera livre de cada apresentação |
| `view.name`, `view.description` | Rótulo fixo usado no título e descrição editável |
| `view.resolve(element)` | Fora da fonte devolve `{"visible": False}`. Dentro, resolve base e estilo sem realce |
| `view.explain(element)` | Expõe `content`, `resolved`, `presented` e `decisions`, com camada, estilo, caminho e valor |
| `view.resolve()`, `view.explain()` | Consultam decisões globais, como o fundo |

A apresentação considera o elemento visível por padrão. `visible=False`
ou `opacity=0` o retiram antes da solicitação de triângulos. A transparência
que só aparece no material ou na superfície IFC será conhecida mais tarde.
Uma consulta a `resolve` não antecipa essa etapa.

## 4. Conteúdo e consulta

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
bim.update ────► renew_models ──────┴─► _affected_views ─► refresh

Camera._notify
    └─ apresentações inscritas ─► câmera local
```

O construtor usa `Setting._store` para validar e gravar sem procurar
consumidores. Depois da construção, o descriptor também chama
`notify` se algo mudou. Apagar equivale a atribuir `None`.
`refresh` invalida todas as vistas afetadas antes de avisar o primeiro
canvas, tanto para edições visuais quanto para atualizações explícitas.

### Uma alteração visual

Em `paper.background = "white"`, as vistas que usam `paper` recebem a notificação
mesmo se outra contribuição vencer. `Presentation.update(view_only=True)`
compara o fundo efetivo com o já aplicado. Esse caminho dispensa a
reconstrução de meshes. Uma edição visual invalida a vista e marca as
apresentações como pendentes. No próximo desenho, o primeiro canvas
recalcula a representação. Os demais reutilizam o resultado. A paleta
de cada apresentação ainda resolve os materiais por superfície.
`bim.update()` explícito mantém a sincronização imediata para comunicar
erros de extração ao chamador.

Uma atribuição idêntica de material dispensa o redesenho.

Cada vista mantém dois conjuntos em `_dependencies`. Para descobrir quem
usa um material, `_runtime.notify` percorre o conjunto fraco `_live_views`
e verifica se o objeto pertence a `view._dependencies.definitions`.
A busca cresce com a quantidade de vistas vivas, inclusive fechadas.
Ela dispensa um percurso pelos elementos do modelo.

Ao trocar ou remover `view.layers`, a vista executa `_bind_layers` antes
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
- A representação resolve o alcance completo. Em cada quadro, `_visible`
  compartilha resultados entre elementos que pertencem aos mesmos
  alcances de estilo, separando a base do realce. As restrições de
  material ficam para a paleta, que compartilha resultados em sua passagem,
  inclusive ao decidir se pode reutilizar acabamentos por superfície.
- Se a expressão for a fonte de uma vista, seus membros precisam estar
  disponíveis antes do desenho. `_affected_views` compartilha uma leitura
  entre vistas. `_rebind` mantém `_content` e a ligação geométrica em
  acordo antes de notificar os canvases. Se os membros permanecerem
  iguais, a fonte por si só não invalida o quadro.

### Uma edição no modelo ou na consulta

Em [_runtime.py](src/rebimboca/_runtime.py), `update(*targets)` separa
arquivos dos demais alvos. A escolha tem dois efeitos independentes.

| Chamada | Entradas reavaliadas | Invalidação geométrica |
|---|---|---|
| `bim.update()` | Todas as vistas e definições dinâmicas vivas | Arquivos das vistas atingidas |
| `bim.update(model)` | Todas as consultas vivas, pois podem cruzar arquivos | Só o arquivo indicado |
| `bim.update(view)` | Fonte, cursor e dependências da vista | Arquivos das vistas explícitas e das fontes cujos membros mudaram |
| `bim.update(query)` | Entradas que usam a função e seus dependentes | Sem limpeza explícita do cache |
| `bim.update(style)`, `bim.update(material)`, `bim.update(rule)` | Seleções ligadas às contribuições | Sem limpeza explícita do cache |
| `bim.update(view, model)` | Entradas da vista | Só o arquivo indicado |

Também é possível passar um conjunto vinculado ou vários alvos. Uma
tupla guardada em `view.layers` pode ser desempacotada com
`bim.update(*rules)` se contiver regras. Atenção ao caso vazio, que equivale
à chamada global. Nenhuma chamada reabre o arquivo em disco.

1. `renew_models` cria um `_Cycle`. Ele compartilha o resultado de uma
   função dentro do ciclo e detecta dependências cíclicas. As criações
   iniciais de vínculos independentes podem executar a função separadamente.
2. Uma consulta pode ler outra fonte durante o ciclo. `pending` contém
   os valores locais provisórios e `snapshots` as expressões já lidas.
   Só após todas as avaliações terem sucesso, `renew_models` publica
   os novos valores locais e devolve as entradas que mudaram.
3. `_affected_views` revincula fontes alteradas, inclui consumidores dos
   arquivos invalidados e limpa os respectivos stores. Uma vista que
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
| Style → camadas. Definição → bases. Restriction → origem e seleções | O vínculo continua enquanto a composição existir |
| Expressão → operandos | Só as entradas com arquivos ou consultas entram no registro fraco `_external` |
| GeometrySource → stores dos arquivos | `_stores` mantém valores fracos |
| Presentation → View, materiais utilizados e layout | `View._presentations` e ouvintes de Camera são fracos |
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
facade.layers = bim.Display(color="ivory")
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
    visible, shapes = view._representation()     compartilhados por vista
    parts   = palette.resolve(visible, shapes)    (elemento, superfície) → Part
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
O valor None significa “solicitado sem forma utilizável”. Invalidação
limpa tanto `shapes` quanto `pool`, inclusive esses resultados negativos.

Em [_ifc.py](src/rebimboca/_ifc.py), `triangulate` usa o iterador do
IfcOpenShell com coordenadas locais, vértices sem soldagem e duas threads.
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
| `View.layers`, `Style.layers` | Distribuir acabamentos e intervenções | Estilos, definições e restrições em ordem |
| `bim.Material` | Compor propriedades parciais | Cor, opacidade, sombreamento, composição e lados |
| `gfx.MeshAbstractMaterial` | Desenhar a superfície | Material nativo criado ou reutilizado por `Palette` |

### Percorra uma janela com dois acabamentos

```python
clay = bim.Material(shading="flat", color="ivory")
glass = bim.Material(color="blue", opacity=0.3)
rule = glass @ {"window"} @ {"glazing"}
finishes = bim.Material(clay, rule)
paper = bim.Style(finishes)
analysis = bim.Display(color="orange", opacity=0.6)
example = bim.View(source=["window"], layers=(analysis, paper))
report = example.explain("window", surface="glazing")
assert report["appearance"]["resolved"] == {
    "color": "blue",
    "opacity": 0.3,
    "shading": "flat",
}
assert report["presented"]["color"] == "orange"
assert report["presented"]["opacity"] == 0.6
assert finishes.resolve("window", surface="frame") == clay.declared
assert finishes.resolve("door", surface="glazing") == clay.declared
```

`rule.source` aponta para `glass`. Os alcances ficam em `rule.selections`.
Com um único conjunto, `rule.selection` dá acesso direto a ele. Com vários
alcances materiais, o acesso singular levanta `AttributeError`.
Cada alcance tem de
conter o elemento **ou** a superfície. A janela satisfaz o primeiro e o
vidro o segundo. Uma interseção imediata entre esses conjuntos perderia
a correspondência. Para `Style` e `Display` só o elemento conta, portanto o segundo
`@` continua formando uma interseção de conjuntos vivos.

Em um IFC, substitua os nomes pelas entidades do arquivo. A malha já é
separada por `IfcSurfaceStyle` em `_ifc._surface_parts`. `Palette` recebe
as chaves reais `(elemento, superfície)`, inclusive superfície `None`.
Dois arquivos podem reutilizar números STEP. Nenhum índice novo usa
esses números isoladamente. Selecionar um `IfcMaterial` construtivo não
identifica automaticamente as faces que ele reveste.

```text
View._visible()             Display por elemento, inclusive seleção
  └─ material               regras ainda ordenadas
GeometrySource.shapes()     elemento → superfície → ocorrência
  └─ Palette.resolve()
       ├─ _finishes         Material por par ou por superfície
       ├─ _material.appearance       cor e opacidade do estudo sobre o acabamento
       ├─ _make             variante pygfx
       └─ Part              ocorrência + material para Layout
```

Usar `bim.Style(clay, rule)` ou aplicar `(analysis, clay, rule)` na vista
dá o mesmo desenho. O composto `finishes` permite especializar o conjunto
de acabamentos com declarações locais de superfície. O campo `decisions`
do relatório mantém os caminhos inclusive dos perdedores. Em
`report["appearance"]["decisions"]["color"]`, o azul vence o marfim.
A sobreposição laranja pertence à decisão do estilo. O relatório não consulta os
triângulos para provar que o par existe.

### Da propriedade ao recurso gráfico

Em [_material.py](src/rebimboca/_material.py), `_finishes` verifica
se algum alcance da composição contém elementos do desenho. Se contiver,
resolve cada par. Caso contrário, guarda a resposta por superfície.
Essas tabelas duram uma chamada a `Palette.resolve`. O cache separado de
variantes gráficas da apresentação sobrevive entre ciclos, com limite de
1.024 entradas. Uma alteração visual reutiliza os triângulos de `GeometryStore`.

`Palette.resolve` consulta `surface_appearance` uma vez por superfície.
`_material.appearance` parte da cor e de `1 - Transparency` do IFC ou cinza
opaco na ausência de dados. Sobrepõe as propriedades do material e
por último as de `Display`, independentemente da ordem entre famílias.
O resultado é uma tupla nomeada que também indica
a participação no picking. Ela serve de chave para a paleta e fornece
o campo `appearance.effective` de uma explicação com IfcSurfaceStyle.
Para ghost, `unlit` e `screen_bayer` descrevem a política efetiva
e não são opções de entrada do construtor Material.
`_make` constrói o material nativo somente se a variante faltar no cache.

O preset `ghost` declara uma especialização privada de `Material` com
`screen_mask=True`. A fábrica usa nesse caso um material sem iluminação
com cobertura Bayer. As declarações comuns geram Phong. `clay.pygfx`
constrói uma prévia independente sem IFC. `finishes.pygfx` lança
`ValueError` porque não há uma única aparência. Atribuir funções e
materiais nativos ao estilo deixou de ser suportado. Isso eliminou
a introspecção de construtores e as dependências descobertas no desenho.

### Presets são objetos compartilhados

| Em [presets.py](src/rebimboca/presets.py) | Declaração inicial |
|---|---|
| `default` | `Environment` com fundo `#e3e9ee` |
| `visible`, `hidden` | `Display` com visibilidade verdadeira ou falsa |
| `highlight`, `alert` | `Display` com cor `#ffb000` ou `#ff6347` |
| `selected` | `Display` com realce automático `#ff9d00`, opacidade 1 |
| `ghost` | `Style` com `Material` uniforme sem iluminação e `Display` para cobertura de 25% e clique atravessável |

`Style(presets.ghost, Display(selectable=True))` cria uma variação. Editar uma
definição do preset afeta todos os usos. Aplicar apenas uma cor por cima de ghost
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

Em [_camera.py](src/rebimboca/_camera.py), `Camera` cria uma câmera pygfx.
Cada apresentação com câmera explícita mantém uma câmera local adaptada à
origem do seu layout.

```python
camera = bim.Camera(
    "perspective", position=(8, -8, 5), target=(0, 0, 1), fov=45
)
pose = camera.get_state()
camera.look_at((1, 0, 1))
camera.set_state(pose)
plan.camera = detail.camera = camera
```

| API de Camera | Efeito |
|---|---|
| `projection`, `pygfx` | Projeção fixa, ortográfica por padrão ou perspectiva, e acesso ao objeto nativo |
| `position`, `target`, `up` | Posição, alvo opcional e vetor vertical em coordenadas de mundo |
| `pov`, `set_pov(position, target, up=...)` | Ler ou definir posição, alvo e orientação em conjunto |
| `look_at(target, up=...)` | Orientar a câmera para o alvo |
| `fov`, `zoom`, `width`, `height`, `aspect` | Campo de visão em graus apenas na perspectiva, ampliação, dimensões e proporção |
| `depth_range`, `near`, `far`, `maintain_aspect` | Intervalo de profundidade, planos calculados somente leitura e política de proporção |
| `show_object`, `show_pos`, `show_rect` | Enquadrar objeto pygfx ou esfera, posição ou retângulo |
| `get_state()`, `set_state(state)` | Capturar e restaurar estado nativo mais o alvo |

`_sync_external_camera` traz o estado global para a apresentação.
`_controller_changed` percorre o sentido inverso e notifica as demais
apresentações, excluindo a que iniciou o gesto. Em `_draw`, quando a
posição local da câmera é grande, os grupos de cor e picking e a câmera
são deslocados juntos temporariamente. O estado é restaurado ao final.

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
__init__ → _definition, _view, _style, _selection, _runtime, _camera, _material, presets
presets → _style, _material, _definition
_style → _definition, _material, _validate
_material → _definition, _ifc, _validate, pygfx (sob demanda)
_definition → _selection, _validate, _runtime e _inspect (sob demanda)
_view → _definition, _style, _selection, _camera, _ifc, _runtime, _validate, presets
      → _inspect, _viewport, _presentation  (sob demanda)
_runtime → _definition, _selection, _ifc, _view
_selection → _ifc, _definition, _runtime
_inspect → _definition, _material, _ifc
_ifc → _geometry
_viewport → _presentation → _material, _meshes, _style, _view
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
código. Por que manter duas caminhadas pelos estilos? Por que a identidade
de um lote dispensa o material na chave final? Em qual ponto um objeto
de apresentação passa a ser responsável por um estado que deveria ser
compartilhado? As respostas exigem seguir tanto as referências quanto os
efeitos observáveis.
