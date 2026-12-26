# Rebimboca — mapa para revisão por DeepSeek e Claude

Este é um retrato de trabalho da branch `experiment/material-layer` em
25/12/2026. A base é `53869b1`. As mudanças desta sessão estão no diretório
de trabalho, ainda sem commit. Quem receber somente o commit verá outra API.
Confira `git status -sb` e `git diff HEAD -- src/rebimboca` antes de revisar.
Leia também AGENTS.md, README.md e TUTORIAL.md.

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
paper = bim.Style(background="ivory")
context = bim.presets.ghost @ walls
review = bim.View(source=arch, name="Revisão")
review.style = (
    paper,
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
  diretas e admite declarações locais. Style(a, Style(b, c)) preserva o
  agrupamento intencional. Fontes são posicionais. O operador de união
  continua válido para seleções.
- **A tupla pertence ao usuário.** Ao receber `rules = paper, context`,
  `review.style = rules` preserva `review.style is rules`. A tupla não
  possui settings. Já `review.style = paper` permite editar o próprio
  paper através da vista, afetando todos os seus consumidores. Para uma
  variação editável, use `bim.Style(*rules, background="white")`.
  None e del removem a atribuição. Uma tupla vazia preserva a forma e
  deixa valer o padrão. Listas e tuplas aninhadas são rejeitadas.
- **A restrição continua distinta.** `paper @ walls` produz Restriction
  imutável. O Style referenciado continua editável. Restrições sucessivas
  intersectam os alcances. Não há isolamento automático. Um fundo global
  não se aplica através de uma restrição por elemento.
- **Selection aparece pouco por intenção.** Coleções fixam os membros
  iniciais. Funções sem argumentos são consultas reavaliadas em update.
  Selection serve quando a própria mudança do conjunto deve notificar
  consumidores. `bim.selection` é o cursor compartilhado padrão.
  `cursor()` captura o conjunto atual. `cursor.set()` limpa a seleção.
  Para painéis independentes, forneça cursores distintos explicitamente.

## Caminho da informação

1. Em _style.py, Setting valida e guarda declarações locais de Style.
   Ler um atributo ausente devolve None. Atribuir None ou usar del
   remove a declaração. _applicable percorre primeiro as contribuições
   de maior prioridade. resolve usa setdefault por propriedade. Verifique
   o alcance antes de marcar um estilo compartilhado como visitado.
2. Em _view.py, View combina presets.default e as contribuições atribuídas.
   _bind_layers e _subscribe observam inclusive fontes hoje vazias.
   Editar um estilo compartilhado notifica cada vista interessada uma vez.
   resolve ignora o realce. _visible inclui o realce de seleção por último
   para elementos visíveis. _inspect.explain mostra decisões e caminhos,
   sem executar intérpretes de material nem prever a cor final do pixel.
3. _selection.py acompanha conjuntos e consultas. _runtime.py coordena
   atualização e redesenho. Use bim.update(consulta) para renovar vínculos,
   bim.update(vista) para suas entradas e geometria e bim.update() para
   uma atualização geral. Passar somente arquivos limita a invalidação
   geométrica e ainda reavalia as consultas vivas. Outros consumidores de
   dados alterados podem ser atualizados. Nenhuma operação relê o disco.
4. _ifc.py e _geometry.py extraem e organizam geometria. _store.py
   compartilha dados por arquivo. _material.py contém o Material público,
   atualmente um controle de sombreamento sobre MeshPhongMaterial.
   _materials.py traduz as declarações em materiais por superfície.
   _meshes.py organiza os meshes e mantém a correspondência para picking.
5. _camera.py descreve o ponto de vista. _presentation.py une câmera,
   geometria, materiais e interação por canvas. _viewport.py integra os
   hosts. Uma View pode existir fechada ou alimentar várias apresentações.
   show(), present(canvas), render() e save() atendem a usos diferentes.

## Ghost e transparência

O antigo ghost equivalia a Style(opacity=0.3). Uma pilha de superfícies
ganhava peso visual com a profundidade. Para um contexto de referência,
queríamos preservar a leitura do objeto principal mesmo em modelos densos.

Em presets.py, ghost declara um intérprete de material uniforme sem
iluminação, opacity=0.25 e selectable=False. O material pygfx é criado sob
demanda. A máscara Bayer usa a mesma coordenada de tela em todos os meshes.
Com a mesma cor e cobertura, os fragmentos cobrem as mesmas amostras.
O teste de profundidade respeita o primeiro plano opaco. O contexto não
escreve profundidade e permite clicar através dele. Um ghost selecionável
usa o mecanismo de picking auxiliar já existente.

- `bim.Style(bim.presets.ghost, selectable=True)` permite clicar no contexto.
- `bim.Style(opacity=0.25)` mantém os acabamentos e admite acumulação.
  O caminho padrão translúcido continua usando weighted_blend. A exatidão
  física do vidro permanece aberta.
- A máscara pode ficar aparente conforme a resolução. Silhuetas perdem
  detalhes internos. Cores distintas sobrepostas e outros materiais
  translúcidos exigem avaliação própria. Não há composição geral por grupo.
- A precedência é por propriedade. Sobrepor highlight a ghost pode mudar
  só a cor e conservar a máscara e o clique atravessável. Para separar
  contexto e foco, prefira restringir ghost ao complemento do foco.

## Evidência e limites

Na árvore de trabalho desta sessão, 267 testes passaram. Ruff check,
Ruff format --check e git diff --check passaram. A validação gráfica foi
offscreen. Janela desktop e sessão Marimo real ficaram sem verificação.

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
- Em _style.py, contributions agora só alimenta dependencies. Um único
  percurso poderia acumular estilos e seleções diretamente. Compare a
  legibilidade antes de mudar. Preserve vínculos de restrições diferentes
  mesmo quando apontam para o mesmo Style.
- Como distinguir aparência visual de origem (IfcSurfaceStyle), associação
  construtiva (IfcMaterial) e interpretação gráfica (bim.Material)?
  Um dicionário indexado por superfície pode fornecer seu método get
  como intérprete. Selecionar produtos por material construtivo não
  identifica automaticamente suas faces. PBR, texturas, novos operadores
  e a divisão definitiva de color e opacity continuam em discussão.

Estas perguntas orientam a crítica. Não representam aprovação de novos
recursos. O autor valoriza explicações causais, exemplos pequenos e
discordância fundamentada. Se uma decisão anterior voltar a parecer
melhor, mostre qual experiência concreta ela recupera.
