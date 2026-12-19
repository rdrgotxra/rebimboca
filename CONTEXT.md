# Rebimboca — mapa de contexto

## Materiais por superfície

`Style.materials` é uma declaração global indivisível. A origem visual
é a entidade `IfcSurfaceStyle` identificada por triângulo. O importador
conserva partes estáveis por produto e superfície. `_materials.py`
resolve as substituições, os efeitos e a seleção em cada apresentação.
`BySurface` é o agrupamento padrão. Trocar apenas a paleta conserva
as geometrias. O [ensaio de materiais](MATERIAIS.md) compara também
`Batched` e `Individual`. O ciclo de vida a seguir permanece em uso.

## `experiment/view-geometry` — preparo síncrono

Derivada de `experiment/ifc-comparison` em `c34d139`. A [comparação
de ciclos de vida](RELATÓRIO.md) mantém a estratégia agrupada do
[experimento de malhas](RELATORIO.md).
Aqui `Viewport` também apresenta produtos IFC em coordenadas mundiais.
A seleção é do interpretador, com realce compartilhado entre as vistas.
`bim.update(model)` atualiza arquivos em memória. O registro fraco de
Views inclui vistas fechadas, sem manter seus objetos vivos.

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
| `_style` | `Setting`, `Style`, `element_set` e `resolve_sequence`: declaração, normalização e resolução. |
| `_view` | `View`, `Component` e `style_sequence`: conteúdo, composição e observação. |
| `_viewport` | `Viewport`: apresenta superfícies, câmera interna e seleção com pygfx/RenderCanvas. |
| `_ifc` | Seleção de produtos e tesselação. |
| `_geometry` | Acervos por arquivo e índice de triângulos por vista. |
| `_meshes` | Malhas individuais ou agrupadas e identificação por face. |
| `styles` | Presets compartilhados `ghost`, `hidden`, `visible`. |
| `__main__` | Console `asyncio` com `bim` e os presets no namespace. |

## Style e Setting

`Style` guarda declarações locais. `Setting` valida o tipo e decide se a
propriedade é por elemento ou da vista.

- `visible`, `color` e `opacity` são por elemento; `background` é da vista e não
  pode ser declarado num Style restrito.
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
  de `View.source`/`exclude` (`element_set`): `None` seleciona vazio;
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
devolvendo um conjunto congelado. O descritor especializado `_Source`
também registra internamente os arquivos e os elementos avulsos. Isso
permite recalcular a união quando o chamador informa uma edição de IFC.
`exclude` e `@` conservam instantâneos. `view.explain(element)` informa
pertencimento, resultado e origem de cada propriedade vencedora.

## Observação e ciclo de vida

Atribuir `source` prepara de modo síncrono a geometria IFC da fonte
inteira, inclusive elementos temporariamente excluídos. Cada vista
mantém referências fortes aos acervos dos arquivos usados pelos seus
elementos. O registro compartilhado tem valores fracos. Fechar a janela
libera a apresentação e conserva os dados da vista. `bim.update(model)`
reconstrói a união solicitada desse arquivo para vistas abertas e
fechadas antes de atualizar as apresentações.

`Component` normaliza cada coleção e identifica o atributo alterado
ao chamar `View._on_change`. A vista decide quando rever as inscrições.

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
- Reabertura de arquivos e seleções dinâmicas.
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
