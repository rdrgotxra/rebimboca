# Composição de estilos e acabamentos

## Fluxo interativo

`presets.default` compõe um ambiente com `selected @ bim.selection`.
Cada vista usa seu próprio cursor para o realce automático. Quando a regra
vencedora de uma propriedade depende desse cursor, a declaração explícita
prevalece. Por exemplo, `bim.Material(color="red") @ vista.selection`
mantém a cor vermelha e recebe opacidade 1. Uma cor geral ou aplicada a uma
captura `vista.selection()` continua sujeita ao realce.

`bim.Material(model="pbr", roughness=0.35, metallic=0.8)` usa o modelo
metallic-roughness do `MeshStandardMaterial` do pygfx. Os dois fatores
aceitam valores de 0 a 1, com padrões 0,5 e 0. `metallic` corresponde a
`metalness` no pygfx. Phong continua sendo o padrão. Os três modelos
preservam os valores declarados mesmo quando estão inativos.

Em `@`, uma string pode corresponder à classe IFC (incluindo subclasses,
sem distinguir maiúsculas), ao `GlobalId`, `Tag`, número STEP (`"#42"` ou
`"42"`), nome do tipo ou nome de um material associado, inclusive herdado.
Nomes e identificadores exigem correspondência exata. O nome do produto
não entra na busca. Uma correspondência de produto vale para todas as suas
faces; `IfcSurfaceStyle.Name` também pode corresponder só à superfície.
Se houver coincidência entre nomes ou arquivos, passe a entidade desejada
ou encadeie outra condição, como `vidro @ "ifcwindow" @ acabamento`.

## Composição

Na experiência `feature/declarative-composition`, `Composition` declara
a família, a aceitação de restrições e a possibilidade de substituir as
fontes. `Style` e `View` compartilham validação e normalização. A política
de atualização permanece na vista. Veja
[o contrato interno](ARCHITECTURE.md#o-contrato-de-composition) e
[os testes de canais](tests/test_channels.py).

`View` aceita `style`, `material`, `behavior`, `camera` e `environment`. Cada canal
lê uma tupla homogênea de referências. `Style(*estilos)` guarda as bases em
`composition` e os ajustes locais em `material`, `behavior`, `camera` e `environment`.
Na vista, os ajustes locais sobrevivem à troca de estilo. O ambiente é global
e impede restringir o estilo que o contém. Cada família declarativa herda apenas fontes da própria família.
A última
declaração aplicável vence por propriedade entre famílias, com os valores
locais depois das fontes. Assim, trocar a ordem entre um estilo e um
material pode mudar a cor sem mudar o sombreamento.

`resolve(element, surface=...)` consulta o conteúdo conjunto sem realce.
`view.resolve()` consulta o ambiente efetivo; `style.resolve()` reúne
apenas o conteúdo irrestrito.
`material.resolve()` inclui a herança do material.
Valores inativos continuam declarados. A intensidade de emissão Phong
vale 1 por padrão; preto ou intensidade zero desativam a emissão.
Sombras solares usam o mapa nativo do pygfx. Só superfícies opacas projetam
por padrão, antes do realce. Ao alternar sombras, cada apresentação revê
seus lotes sem invalidar o quadro da vista. Confira o limite de `view_only` na seção
[Uma alteração visual](ARCHITECTURE.md#uma-alteração-visual).
Em `explain`, `decisions` reúne as contribuições
por propriedade. Cada entrada identifica `definition` e o caminho completo
em `path`, mesmo quando uma fonte aparece várias vezes.

# Resultados capturados e expressões

`modelo - bim.selection()` mantém o arquivo vinculado e captura a
exclusão. O mesmo contrato vale para `source()`, restrições, operações
compostas e os membros entregues a `on_change`. Mantemos os dois tipos
privados. O usuário compõe as entradas que já possui e pode tratar os
resultados como `frozenset`. Reconsiderar a exposição dos tipos se
houver demanda por anotações públicas ou construção independente.

# Composição de conteúdo na dev

`view.source` passou de conjunto confirmado a expressão vinculada.
Para obter o conjunto anterior use `view.source()`. As expressões
aceitam iteração, tamanho e pertencimento. A igualdade continua por
identidade. A atribuição de outra fonte não redireciona estudos já
compostos. Veja [o tutorial](TUTORIAL.md) e
[as regressões](tests/test_content.py).

A raiz privada `_ViewSource` separa a edição da vista da mutação do
cursor e reutiliza o conteúdo confirmado sem manter a vista viva.
Apenas envolver a fonte em `_Source` repetia o cálculo da expressão a
cada leitura, inclusive no callback do cursor.

# Rebimboca — contexto de desenvolvimento

Para conhecer a API, leia o [tutorial](TUTORIAL.md). Para seguir uma
declaração até o desenho, consulte a [arquitetura](ARCHITECTURE.md).
Os [benchmarks](benchmarks/README.md) registram os experimentos e seus
limites. As branches citadas no histórico foram arquivadas em tags
`archive/*`. Use os commits indicados para reproduzir cada comparação.

## Materiais

`_material.py` reúne a declaração pública, a aparência efetiva e a criação
dos materiais pygfx. Cada apresentação conserva sua própria `Palette`.
A inspeção e o desenho consultam a mesma função `appearance`. A criação
de um recurso gráfico continua sob demanda. Visibilidade, opacidade e
seleção pelo ponteiro dependem do par elemento/superfície. Uma regra de
superfície pode revelar parte de um elemento oculto. Descartá-lo só
pela leitura de `view.resolve(element)` perderia essa parte.

`_definition.dependencies` percorre as fontes de cada definição, inclusive
as restrições que hoje não atingem nenhuma superfície.

## Seleções sob demanda e reconciliação das vistas

Consolidação em `experiment/unified-reactivity`, após a comparação de
`3887282` com `7667093`. Mantemos a API pública e encerramos a investigação
de reatividade. Para o fluxo atual consulte [a arquitetura](ARCHITECTURE.md)
e [a sessão IFC](benchmarks/README.md#quatro-vistas-ifc).

- `bfec6ec` fixa a regressão de consulta cancelada com entidades IFC.
  O teste verifica a ligação geométrica e a fonte pública, inclusive
  para uma operação criada durante a consulta.
- `8afcd31` separa a linguagem das expressões da captura de entradas.
- `24ca5aa` mantém os alcances completos nas dependências de aparência.
  Conforme a revisão de Euclides, as entradas de fonte e estilo ficam
  separadas porque mudam em momentos diferentes.
- `8452982` restringe a comparação aos membros que entraram ou saíram
  do cursor. Só guardamos resultados intermediários durante a edição.
  Faraday verificou os desenhos evitados e os que continuam necessários.

A comparação descobre mudanças de pertinência. Uma regra sobreposta
ainda pode anular uma mudança e produzir pixels iguais. Trocas grandes
de cursor e expressões profundas custam mais. Mantemos o percurso
iterativo e os conjuntos Python. Versões globais, máscaras de bits e
caches persistentes de alcances acrescentariam mecanismos sem benefício
demonstrado para a sessão medida. A próxima avaliação deve partir de um
problema de uso ou representação.

## Histórico dos experimentos

### Seleções antes da consolidação

`experiment/unified-reactivity` parte de `experiment/view-state` em
`de835cc`. A API pública continua a mesma. Vistas descobrem entradas
mutáveis percorrendo as fontes. Expressões intermediárias de seleção
perderam os resultados permanentes e os vínculos reversos. A seleção
interativa publica imediatamente. Arquivos e funções ainda exigem
`bim.update` e publicação coordenada, inclusive sem uma vista aberta.

Uma fonte precisa estar coerente com a geometria antes dos callbacks.
Um alcance de estilo pode esperar a resolução. As entradas mutáveis
servem para invalidar, enquanto a paleta precisa da expressão completa,
inclusive membros fixos. Veja `tests/test_selection_algebra.py` e
`test_mixed_material_scope_keeps_fixed_elements_when_cursor_is_empty`.

O benefício medido é menor retenção entre leituras. O custo é recalcular
expressões consultadas diretamente várias vezes e eventualmente invalidar
um quadro quando uma entrada muda sem alterar o alcance final. Veja
[as medições](benchmarks/README.md#seleções-sob-demanda). A câmera
continua com ouvintes próprios das apresentações.

Para comparar as duas arquiteturas após a revisão de paridade, leia
[a comparação histórica](benchmarks/COMPARISON.md). A referência `experiment/view-state`
recebeu em `7667093` a mesma correção de enquadramento de vistas ligadas
apenas por estilo.

### Revisão independente

Euclides e Faraday identificaram leituras de valores provisórios ao
vincular fontes e trabalho repetido durante o redesenho. A vista agora
vincula o último conteúdo confirmado, consulta valores provisórios
apenas durante a avaliação externa e ignora restrições ao resolver o
fundo. Em view.update(), a limpeza geométrica alcança vistas explícitas
e fontes com membros alterados. Uma ligação por estilo sozinha pede
redesenho sem limpar arquivos alheios.

Faraday também mediu 17,3 ms em de835cc e 364,1 ms no experimento para
5 mil chamadas independentes a view.resolve(e) com uma interseção de
5 mil membros. Sonda de CPU anterior aos ajustes, sem GPU. A consulta
individual agora limita as entradas da expressão aos candidatos daquela
leitura. Não há cache entre chamadas. O ensaio reproduzível em
`benchmarks/point_reads.py` mede o efeito dessa mudança separadamente
da leitura integral com `grupo()`.

### Experimento de estado da View

A branch `experiment/view-state` deriva de `codex`.
O método `View._representation` prepara o quadro compartilhado entre
canvases. Consultas individuais são independentes desse quadro.
As declarações continuam autoritativas. Veja [o guia](ARCHITECTURE.md)
e o teste `test_two_canvases_share_one_resolution_per_edit_burst`.
Nesse experimento, `selectable` era distribuído por elemento.
Não há registro global de fontes, persistência ou mudança de blend.
A resolução de variantes de superfície continua local à apresentação.

O cache GeometryStore fica junto da tesselação em _ifc.py. Setting
perdeu a opção volatile, sem uso na biblioteca após a retirada dos
intérpretes. Atribuições iguais preservam o valor sem novo aviso.

### Revisão do experimento frente a codex (ef87197)

A pergunta central é o que precisa existir antes de abrir um canvas.
Uma vista consegue descobrir suas dependências pela composição, inclusive
as de materiais. Retirar os intérpretes e materiais pygfx de Style.material
eliminou os vínculos descobertos durante o desenho. Essa simplificação
custou extensibilidade. Consultas vinculadas com @ continuam válidas.

O cache por vista é uma decisão separada. Dois canvases podem compartilhar
a preparação do quadro. Na revisão c3cb213, até uma consulta por resolve()
preenchia _state. Em Python 3.15.2, uma View sem canvas com source=range(20000)
e Style(visible=True, opacity=0.4) reteve 20 mil entradas. Iniciando
tracemalloc após criar a vista, chamando resolve(e) para cada e em
view.source e executando gc.collect(), a memória Python ainda rastreada
foi 4.269.848 bytes contra zero em codex. Isso exclui o custo inicial da
vista e não mede RSS. Removemos _state. No mesmo
ensaio, restaram zero bytes rastreados e _frame continuou vazio.
Consultas repetidas pagam o custo de resolver novamente. O ganho de
compartilhamento entre canvases permanece na preparação do quadro.

A função _material.appearance completa as declarações de Material com os valores IFC.
A paleta e a explicação por IfcSurfaceStyle usam esse mesmo resultado.
Em benchmarks/coverage.py, inverter a ordem de desenho de duas paredes
mudou o resultado de blend e preservou o de weighted_blend. Isso não
demonstra ordenação espacial correta. Mantivemos a política padrão.

## Origem do núcleo declarativo

O experimento `codex` partiu de `e2b9b02`. Para examinar somente essa
etapa, use `git diff e2b9b02 ef87197 -- src/rebimboca`.

## O que estamos tentando preservar

A Rebimboca ajuda arquitetos a explorar representações com Python. O mesmo
estudo deve ser legível em um script, editável no console e reproduzível
numa célula do Marimo. O autor quer conseguir reconstruir a arquitetura
no papel. Uma abstração se justifica quando o leitor consegue apontar
qual problema de uso ela resolve.

As versões anteriores serviram para descobrir esses problemas. Em
particular, a dificuldade de reencontrar o trabalho feito no console ou
por uma IA continua real. Retiramos uma solução para ela. A questão de
produto permanece aberta.

## Um estudo para ler o código

```python
import ifcopenshell as ifc
import rebimboca as bim

arch = ifc.open("architecture.ifc")
walls = arch.by_type("IfcWall")
doors = arch.by_type("IfcDoor")
paper = bim.Environment(background="ivory")
context = bim.presets.ghost @ walls
review = bim.View(source=arch, name="Revisão", environment=paper)
review.style = (
    context,
    # bim.presets.highlight @ doors,
)
detail = bim.View(source=review.selection, selection=review.selection)
```

A última vírgula mantém uma tupla mesmo quando só sobra uma contribuição.
Comentar uma linha permite preservar uma alternativa no próprio programa.
No Marimo, recomponha a partir de definições estáveis. Acrescentar regras
ao resultado da execução anterior pode acumulá-las a cada reexecução.

## Por que a API mudou

- **Project saiu.** Vinculava modelos, inventário, cursor e atualização.
  Essas relações podem ter alcances diferentes. Duas vistas podem explorar
  o mesmo arquivo com cursores independentes, ou usar o mesmo cursor com
  fontes distintas. Cada View recebe sua fonte. Sem fonte, começa vazia.
  Perderam-se a descoberta por nome, users(), a validação de pertencimento
  e a atualização por projeto. Guarde referências em variáveis ou dicts.
  name e description são metadados. O WeakSet privado de vistas vivas
  permite atualizar consumidores sem manter vistas abandonadas vivas.
- **Composição visual por barra vertical saiu.** A árvore binária acidental
  exigia achatamento para inspeção. Style(a, b, c) guarda referências
  diretas. Style(a, Style(b, c)) preserva o
  agrupamento intencional. Fontes são posicionais. O operador de união
  continua válido para seleções.
- **A tupla pertence ao usuário.** Ao receber `rules = base, context`,
  `review.style = rules` preserva `review.style is rules`. Para uma
  variação editável, use `bim.Style(*rules, material=bim.Material(opacity=0.5))`.
  None e del removem a atribuição. Uma tupla vazia preserva a forma e
  deixa valer o padrão. Listas e tuplas aninhadas são rejeitadas.
- **A restrição continua distinta.** `regra = base @ walls` cria uma
  restrição imutável. `regra.source` mantém a referência. `regra.selections`
  preserva os vínculos e `regra.selection` só vale com um alvo.
- **Selection aparece pouco por intenção.** Coleções fixam os membros
  iniciais. Funções sem argumentos são consultas reavaliadas em update.
  Selection serve quando a própria mudança do conjunto deve notificar
  consumidores. `bim.selection` é o cursor compartilhado padrão.
  `cursor()` captura o conjunto atual. `cursor.set()` limpa a seleção.
  Para painéis independentes, forneça cursores distintos explicitamente.

## O experimento de definições

`Style` distribui as intervenções no conteúdo. Edite as definições de
aparência e comportamento que o compõem. Remover o estilo preserva o ambiente local da vista; remover o ambiente local revela o herdado.

```python
flat = bim.Material(shading="flat")
glass = bim.Material(color="lightblue", opacity=0.3)
rule = glass @ "window" @ "glazing"
paper = bim.Style(material=(flat, rule))
pane = paper.explain("window", surface="glazing")["appearance"]
frame = paper.explain("window", surface="frame")["appearance"]
assert pane["resolved"]["opacity"] == 0.3
assert frame["resolved"] == {"shading": "flat"}
```

- A tupla e o composto têm o mesmo efeito por propriedade. Para uma
  contribuição de conteúdo, **cada**
  alvo de `@` deve conter o elemento, a superfície ou o nome exato do
  `IfcSurfaceStyle`. A janela e seu vidro satisfazem alvos diferentes.
  Intersectar os conjuntos antes da consulta perderia essa possibilidade.
- As funções de seleção após `@` continuam válidas. Funções intérpretes e
  instâncias nativas saíram.
- Cor e opacidade ausentes na composição vêm do IFC. Em
  `view.explain(e, surface=s)["appearance"]`, `resolved` reúne estilos e
  materiais. Uma entidade `IfcSurfaceStyle` permite comparar `original` e
  `effective`. A consulta aceita o par sem verificar a geometria.
- `Material().shading` vale `None`. O padrão `smooth` entra no desenho.
  Para mudar o sombreamento, use `Material(shading="flat")`. `.pygfx`
  fornece uma instância independente por leitura.

## Caminho da informação

1. Em _definition.py, Setting valida as declarações de Material, Behavior e Environment.
   Ler um atributo ausente devolve None. Atribuir None ou usar del
   remove a declaração. Setting._store também serve ao construtor, sem
   emitir avisos na criação. `_walk` percorre primeiro as contribuições
   de maior prioridade. explain registra os caminhos durante a própria
   resolução, inclusive os que perderam precedência. Verifique
   o alcance antes de marcar uma definição compartilhada como visitada.
   A validação das famílias ocorre na composição. A resolução de conteúdo
   segue a mesma precedência para todas elas. `__init__.py` reexporta
   `Setting` sem expor a classe base.
2. Em _view.py, View resolve o ambiente e o conteúdo separadamente.
   _bind_layers registra as dependências na própria vista, inclusive
   fontes vazias. _runtime.notify consulta esses conjuntos nas vistas
   vivas. Removemos _users e _subscriptions. Os vínculos entre grupos
   derivados e suas entradas continuam em _selection.py.
   Editar uma definição compartilhada notifica cada vista interessada uma vez.
   `resolve` ignora o realce. A apresentação aplica o realce por último
   às partes visíveis com `highlightable=True`. Isso independe do picking
   e respeita as propriedades vencidas por regras sobre o cursor. `explain` mostra decisões e caminhos,
   sem prever a cor final do pixel.
3. _selection.py acompanha conjuntos e consultas. _runtime.py coordena
   atualização e redesenho. Use vista.update() para suas entradas e geometria e bim.update() para
   uma atualização geral. Passar somente arquivos limita a invalidação
   geométrica e ainda reavalia as consultas vivas. Outros consumidores de
   dados alterados podem ser atualizados. Nenhuma operação relê o disco.
4. _ifc.py extrai e compartilha geometria por arquivo aberto.
   _geometry.py organiza os buffers e as transformações. _material.py contém o Material público,
   que declara propriedades parciais. A paleta traduz as declarações
   em materiais por superfície. O reúso de resultados deve respeitar as
   restrições de ambas as famílias e o realce do elemento.
   _meshes.py organiza os meshes e mantém a correspondência para picking.
5. _camera.py descreve o ponto de vista. _presentation.py une câmera,
   geometria, materiais e interação por canvas. _viewport.py integra os
   hosts. A vista observa diretamente todas as fontes.
   show(), present(canvas), render() e save() atendem a usos diferentes.

## Ghost e transparência

O antigo ghost equivalia a Style(opacity=0.3). Uma pilha de superfícies
ganhava peso visual com a profundidade. Para um contexto de referência,
queríamos preservar a leitura do objeto principal mesmo em modelos densos.

Em presets.py, ghost combina um material uniforme sem iluminação com
opacity=0.25 e Behavior(selectable=False, cast_shadow=False). O material pygfx é criado sob
demanda. A máscara Bayer usa a mesma coordenada de tela em todos os meshes.
Com a mesma cor e cobertura, os fragmentos cobrem as mesmas amostras.
O teste de profundidade respeita o primeiro plano opaco. O contexto não
escreve profundidade e permite clicar através dele. Um ghost selecionável
usa o mecanismo de picking auxiliar já existente.

- `bim.Style(bim.presets.ghost, behavior=bim.Behavior(selectable=True))` permite clicar no contexto.
- `bim.Material(opacity=0.25)` mantém os acabamentos e admite acumulação.
  O caminho padrão translúcido continua usando weighted_blend. A exatidão
  física do vidro permanece aberta.
- A máscara pode ficar aparente conforme a resolução. Silhuetas perdem
  detalhes internos. Cores distintas sobrepostas e outros materiais
  translúcidos exigem avaliação própria. Não há composição geral por grupo.
- A precedência é por propriedade. Sobrepor highlight a ghost pode mudar
  só a cor e conservar a máscara e o clique atravessável. Para separar
  contexto e foco, prefira restringir ghost ao complemento do foco.

## Evidência e limites

A etapa de centralização chegou a 281 testes. A simplificação de materiais
retirou testes de contratos abandonados e deixou 272 testes passando.
Inclui testes de
[definições](tests/test_definitions.py) com IFC gerado, dois arquivos
com STEP ids repetidos e renderização offscreen. Consulte os
[experimentos e dados brutos](benchmarks/README.md). A validação gráfica
usou llvmpipe. Janela desktop e sessão Marimo real ficaram sem verificação.

Comece por tests/test_view.py para identidade e notificações de tuplas,
tests/test_inspect.py para os caminhos, tests/test_update.py para consultas
e geometria compartilhada e tests/test_presentation.py para o teste
test_ghost_limits_coverage_and_respects_depth_and_selection. Nos layouts
by_material e by_surface, uma e doze paredes alinhadas produziram imagens
idênticas em ghost. Também foram testados objeto opaco à frente, clique
através do contexto e seleção reativada. Esse caso não mede desempenho
nem garante o mesmo acabamento em toda tela.

## Perguntas para uma revisão independente

- O console permite compreender o estudo atual sem Project? Qual tarefa
  concreta ainda exige descobrir objetos sem conhecer suas variáveis?
- Como recuperar um foco opaco e selecionável dentro de um contexto ghost
  sem obrigar o usuário a conhecer todas as declarações do preset?
- Ao solicitar o acabamento original do IFC, o que fazer com a cor de
  estudo e o realce? Retirar uma fonte preserva as demais contribuições.
  Adiamos `bim.original` até distinguir recuperação do material, da cor
  ou de toda a representação. Nenhum desses casos é equivalente a apagar
  uma declaração que ainda tem fontes.
- A máscara de contexto com cores diferentes ainda exige testes de
  profundidade e picking. `Material.opacity` mantém a substituição individual.
  Não há teto acumulado geral nem renderização intermediária por grupo.
- Qual produto se beneficia primeiro de PBR e texturas? É possível testar
  materiais nativos fora da biblioteca antes de ampliar `Material`. Não inferir de um
  `IfcMaterial` construtivo a identidade das faces. Herança de vista e
  câmera, novos conceitos públicos e inventários ficaram fora do núcleo.

Estas perguntas orientam a crítica. Não representam aprovação de novos
recursos. O autor valoriza explicações causais, exemplos pequenos e
discordância fundamentada. Se uma decisão anterior voltar a parecer
melhor, mostre qual experiência concreta ela recupera.
