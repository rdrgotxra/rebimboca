# Rebimboca — mapa de contexto

## Atualização geral em `experiment/general-update`

Cada interpretador Python tem um contexto de investigação. Todas as
consultas vinculadas vivas participam de cada atualização. Os arquivos
passados a `bim.update` limitam a invalidação geométrica. Uma consulta
que falha pode interromper a atualização de outro arquivo no mesmo
interpretador antes da publicação dos resultados.

A base publicada é `experiment/geometry-store` em `b96d0be`.
`_selection.Selection` separa elementos explícitos, arquivos, consultas
e a restrição anterior de uma cadeia de `@`. Um registro fraco permite
atualizar também estudos sem vista. Cada `_Cycle` guarda produtos por
arquivo e resultados por função até a publicação conjunta. As consultas
devem ser puras. Atualizações reentrantes são rejeitadas.

## Convergência em `experiment/geometry-store`

A base é `experiment/view-geometry` em `a8a8308`. O preparo passa a ser
sob demanda, como em `experiment/ifc-comparison`. A vista continua
mantendo o acervo entre apresentações. Veja os
[resultados da convergência](MATERIAIS.md) e os ensaios anteriores de
[ciclo de vida](RELATÓRIO.md) e [malhas](RELATORIO.md).

`Style.material` substitui a paleta global `materials`. Aceita uma
instância de material ou uma função. `resolve` e `explain` devolvem
a declaração vencedora sem invocar código do usuário. A apresentação
interpreta cada par de função e superfície uma vez por atualização.
A função recebe a entidade `IfcSurfaceStyle` ou `None`. O retorno
`None` pede a aparência IFC. A composição permanece uma única passagem
por elemento, inclusive quando há várias superfícies. Para compor
paletas com outros padrões, use funções Python.

O importador guarda apenas as partes por superfície, sem reter também
os arrays completos nos produtos com várias partes. `Layout` recebe uma
função de agrupamento. `by_surface` considera a superfície e o material.
`by_material` considera apenas o material. Os benchmarks conservam
os nomes históricos `BySurface` e `Batched`, respectivamente.
Ambos reutilizam malhas para conjuntos iguais de partes e
preservam a geometria quando os arrays das partes permanecem os mesmos.
A divisão ou união de um lote exige novo empacotamento. `Individual` foi
retirado. Um buffer único com índices por lote permanece uma hipótese.

## Como ler

- **Implementado**: constatado no código desta branch.
- **Decidido**: orientação escolhida nas discussões.
- **Direção**: hipótese que orienta experimentos, mas pode mudar.
- **Em aberto**: requer discussão, experimento ou decisão.
- **Relatado**: resultado informado por outro agente; não equivale a
  reprodução independente.

## Identidade e propósito

Rebimboca é uma biblioteca Python livre e um shell interativo para
exploração programática e representação gráfica de arquitetura. O foco
atual é um visualizador reativo pequeno e expressivo, não um editor BIM
completo. O mantenedor é um arquiteto aprendendo arquitetura de software
e Python em profundidade.

## Módulos

| Módulo | Responsabilidade |
| --- | --- |
| `__init__` | Fachada `bim`: exporta `Style`, `View` e os presets. |
| `_style` | `Setting` e `Style` cuidam das declarações. `refresh_views` distribui as atualizações. |
| `_selection` | Normalização, escolhas explícitas e consultas vinculadas. |
| `_view` | `View` e `Component` coordenam conteúdo, composição e observação. |
| `_viewport` | `Viewport`: apresenta superfícies, câmera interna e seleção com pygfx/RenderCanvas. |
| `_ifc` | Seleção de produtos e tesselação. |
| `_geometry` | Acervos de triângulos por arquivo e solicitações por vista. |
| `_materials` | Interpretação de superfícies, efeitos e realce da seleção. |
| `_meshes` | Agrupamento de partes e identificação por face. |
| `styles` | Presets compartilhados `ghost`, `hidden`, `visible`. |
| `__main__` | Console `asyncio` com `bim` e os presets no namespace. |

## Style e Setting

`Style` guarda declarações locais. `Setting` valida o tipo e decide se a
propriedade é por elemento ou da vista. O módulo `_validate` reúne as
regras de opacidade, cor e material. A descoberta de descritores é
reutilizada por classe. Os valores de cada instância continuam vivos.

- `visible`, `material`, `color` e `opacity` usam `ElementSetting`.
  `background` usa `ViewSetting` e exige um Style sem restrição.
- Ler um setting devolve o valor efetivo: percorre a linhagem (o próprio
  Style e depois cada fonte) e devolve a primeira declaração; sem
  declaração, `None`.
- `a()` especializa uma única fonte por referência; `a(visible=False)`
  declara na especialização. `del a.opacity` remove só a declaração local.
- `declared`, `source` e `scope` expõem as declarações locais, o vínculo
  e o alcance.
- `a()` e `a @ selection` preservam o tipo concreto e seus settings.
  A cópia rasa mantém o alcance e os atributos extras sem repetir o
  construtor. Declarações e observadores começam vazios na nova
  instância. Atributos extras mutáveis podem continuar compartilhados.

## Alcance e precedência

- `a @ selection` captura a seleção num `frozenset` pelo mesmo mecanismo
  de `View.source`/`exclude` (`Selection`). `None` seleciona vazio;
  strings, bytes e entidades IFC são elementos únicos; outros iteráveis
  formam uma união recursiva. Tuplas aninhadas também são seleções.
  Um `Style` em qualquer nível ou uma seleção cíclica é inválida.
  A seleção reconhece entidades do IfcOpenShell já carregado sem
  importar o pacote para seleções comuns.
- Restrições sucessivas calculam a interseção. `a()` preserva o alcance.
- Propriedades da vista (`background`) não atravessam uma restrição: ler
  `background` num Style restrito devolve `None` e declará-lo gera
  `ValueError`.

## View: conteúdo e representação

`View` separa:

- **Conteúdo** (`source`, `exclude`): define os elementos que a vista
  representa. Ambos começam vazios, são capturados como instantâneo
  (`frozenset`) e voltam ao vazio via `del`.
- **Representação** (`style`, `overlay`): tuplas de Styles. A resolução
  aplica `style` e depois `overlay`, na ordem; para cada propriedade vale
  a última declaração aplicável, inclusive `False` ou `0`. Cada Style
  contribui com os valores efetivos da sua linhagem naquela posição.
  Edições preservam a ordem. `set` e `frozenset` são rejeitados como
  composição porque não garantem a ordem de aplicação.

`element in view` consulta o pertencimento, mesmo para elementos ocultos.
O conteúdo é processado **antes** da representação. Sem `source`, nenhum
elemento aparece. `exclude` é exclusão absoluta: um elemento excluído
resolve para `{"visible": False}` e nenhum Style pode revertê-la; fora do
conteúdo os Styles nem são aplicados.

- `view.resolve()` devolve as declarações da vista (fundo), mesmo sem
  janela. `view.resolve(element)` devolve as declarações por elemento,
  respeitando conteúdo e alcance.
- `del plan.overlay` zera as investigações e conserva o `style`.

O universo global implícito foi abandonado: não há `bim.models`,
`Project`, `Session` nem `Source` nesta branch. Alterações numa tupla de
modelos não se propagam automaticamente às vistas; um `Source` reativo
explícito é horizonte futuro.

A identidade é a da entidade nativa em seu arquivo. `source` continua
devolvendo um conjunto congelado. A vista guarda as seleções privadas
`_source` e `_exclude`. O vínculo `_geometry` deriva dos elementos da
fonte. Substituir a definição por outra com resultado idêntico mantém
o vínculo geométrico.
`exclude` e `@` também aceitam consultas. `view.explain(element)` informa
pertencimento, resultado e origem de cada propriedade vencedora.

## Observação e ciclo de vida

Atribuir `source` associa produtos aos acervos por arquivo. Cada vista
mantém referências fortes a esses acervos. O registro compartilhado
tem valores fracos. A apresentação síncrona pede as partes ainda
ausentes, descontando `exclude`. Estilos de ocultação são avaliados
depois. Fechar a janela libera a apresentação e conserva o acervo.

`bim.update()` reavalia todas as definições e invalida os acervos das
vistas. Com um ou mais arquivos, a invalidação geométrica fica restrita
a eles. Cada `View._apply_update` decide se é preciso renovar vínculos,
reenquadrar ou redesenhar. `refresh_views` recebe a lista completa das
vistas afetadas só depois dessa etapa. Uma falha de
consulta impede a publicação dos conjuntos e a invalidação. Falhas de
apresentação são comunicadas após tentar atualizar todas as vistas,
preservando as declarações válidas.

`Component` normaliza `style` e `overlay`. As propriedades `source` e
`exclude` guardam os novos vínculos mesmo quando os elementos coincidem.
`View._resolve` percorre as duas sequências na ordem de precedência.
Só `explain` solicita o registro das origens na mesma passagem.

Uma vista aberta observa o conjunto de Styles distintos da sequência
ativa e suas fontes, com referências fracas. Trocar `style` ou `overlay`
atualiza as inscrições antes de atualizar a apresentação. Mudar o
conteúdo atualiza a apresentação sem rever as inscrições. Reatribuir um
componente equivalente após normalização ou apagar um componente já
vazio dispensa atualização. Fechar ou falhar na primeira abertura libera
inscrições e apresentação e conserva a definição.

## Apresentação

`Viewport` desenha o fundo resolvido; o branco padrão é local à
apresentação e não aparece em `resolve()`. `show()` reutiliza a
apresentação aberta. O shell e os notebooks já têm loop de eventos; num
script desktop síncrono, `show()` inicia o loop e bloqueia até fechar.

## Presets compartilhados

`hidden`, `visible` e `ghost` são Styles comuns (`visible=False`,
`visible=True`, `opacity=0.3`). Editar um preset afeta seus consumidores
no mesmo interpretador. `del ghost.opacity` remove a declaração sem
restaurar o valor inicial; para uma variação local use `ghost()` ou
`ghost(opacity=0.1)`.

## Em aberto

- Georreferenciamento, precisão e atualização incremental de malhas.
- Reabertura de arquivos e remoção física de entidades referenciadas.
- Procedência dos valores padrão usados pelo renderer.
- Camera (observação).
- Marimo/Jupyter: verificar se reexecutar ou remover uma célula libera
  a apresentação anterior antes de alterar a gestão de janelas.

## Verificação

- `poetry install`
- `poetry run pytest`
- `poetry run ruff check .`
- `poetry run ruff format --check .`
- `poetry run rebimboca`
