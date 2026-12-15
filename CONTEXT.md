# Rebimboca — mapa de contexto

## `experiment/overlays` — marco consolidado

Esta é a branch consolidada. Ela mantém a interação simples: `Style`
guarda declarações reutilizáveis, `View` compõe uma base `style` com uma
sequência ordenada de `overlay`s, e `Viewport` apresenta o fundo
resolvido. Modelos, IFC, tessellation e reconciliação de meshes ficam em
`dev` e estão fora desta branch. O histórico da `dev` permanece no Git;
os documentos antigos foram removidos.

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
| `_style` | `Setting`, `Style` e `resolve_sequence`: declaração e resolução. |
| `_view` | `View` e o descriptor `Styles`: composição e observação. |
| `_viewport` | `Viewport`: apresenta o fundo resolvido com pygfx/RenderCanvas. |
| `styles` | Presets compartilhados `ghost`, `hidden`, `visible`. |
| `__main__` | Console `asyncio` com `bim` e os presets no namespace. |

## Style e Setting

`Style` guarda declarações locais. `Setting` valida o tipo e decide se a
propriedade é por elemento ou da vista.

- `visible` e `opacity` são por elemento; `background` é da vista e não
  pode ser declarado num Style restrito.
- Ler um setting devolve o valor efetivo: percorre a linhagem (o próprio
  Style e depois cada fonte) e devolve a primeira declaração; sem
  declaração, `None`.
- `a()` especializa uma única fonte por referência; `a(visible=False)`
  declara na especialização. `del a.opacity` remove só a declaração local.
- `declared`, `source` e `scope` expõem as declarações locais, o vínculo
  e o alcance.

## Alcance e precedência

- `a @ selection` captura a seleção num `frozenset`. Strings e bytes são
  elementos individuais; outros iteráveis fornecem elementos.
- Restrições sucessivas calculam a interseção. `a()` preserva o alcance.
- Propriedades da vista (`background`) não atravessam uma restrição: ler
  `background` num Style restrito devolve `None` e declará-lo gera
  `ValueError`.

## View e composição

`View` guarda `style` e `overlay` como tuplas de Styles (aceita um Style
ou um iterável). A resolução aplica `style` e depois `overlay`, na ordem;
para cada propriedade vale a última declaração aplicável, inclusive
`False` ou `0`.

- `view.resolve()` devolve as declarações da vista (fundo), mesmo sem
  janela. `view.resolve(element)` devolve as declarações por elemento,
  respeitando o alcance.
- `del plan.overlay` zera as investigações e conserva a base. Guardar a
  tupla e reatribuir depois preserva as referências.

## Observação e ciclo de vida

Uma vista aberta observa o conjunto de Styles distintos da sequência
ativa e suas fontes, com referências fracas. Em mudanças estruturais, a
vista atualiza as diferenças de observação antes de redesenhar. Fechar ou
falhar na primeira abertura libera inscrições e apresentação e conserva a
definição.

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

- Contrato de seleção: tratar `None`, outro `Style` e entidades IFC
  individuais iteráveis.
- Marimo/Jupyter: verificar se reexecutar ou remover uma célula libera a
  apresentação anterior antes de alterar a gestão de janelas.
- Geometria fica para outro incremento.

## Verificação

- `poetry install`
- `poetry run pytest`
- `poetry run ruff check .`
- `poetry run ruff format --check .`
- `poetry run rebimboca`
