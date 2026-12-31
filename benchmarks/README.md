# Benchmarks

`poetry run python benchmarks/queries.py <ifc> ...` mede a preparação
de regras e materiais com a geometria disponível. Mostra a mediana de
cinco passagens após aquecimento e quantas partes reutilizaram o material
na última passagem. Sem arquivos, executa apenas as escalas sintéticas
com 1.000 e 1.050 cores.

Sondas locais que dependem de APIs internas e de um adaptador WGPU
offscreen. Não formam uma suíte automatizada.

```sh
poetry run python benchmarks/materials.py <ifc> Batched
poetry run python benchmarks/materials.py <ifc> BySurface
poetry run python benchmarks/interactive.py <ifc> <report.json>
poetry run python benchmarks/lifetime.py --walls 400
poetry run python benchmarks/shadows.py <ifc>
```

`shadows.py` alterna a cor de uma maquete opaca e a direção do sol
com e sem sombras, em 400 × 300 pixels. A mediana inclui atribuição,
desenho e leitura dos pixels. Cada série descarta duas amostras e usa
as oito seguintes. A abertura do modelo e a tesselação inicial ficam
fora do tempo medido. Compare revisões na mesma máquina, com o mesmo IFC.

### Consolidação de iluminação e sombras

Medições locais com pygfx 0.18.0, Intel Graphics MTL e Vulkan. A base
`b93bef8` usa mapas privados de 2048; a revisão usa o mapa nativo de
1024, reaproveita os limites das ocorrências visíveis e resolve a aparência
uma vez por par de grupo e superfície. Medianas em ms, uma execução por
revisão. Os valores refletem o conjunto das mudanças.

| Modelo | Cor sem sombras | Cor com sombras | Direção solar com sombras |
|---|---:|---:|---:|
| C20-Institute-Var-2, 702 elementos | 13,28 → 11,47 | 20,30 → 12,40 | 7,49 → 6,93 |
| `benchmarks.lifetime.building(5000)`, 1 malha instanciada | 26,49 → 17,75 | 43,39 → 18,35 | 5,60 → 5,46 |

Em outra comparação, renderizamos C20 e FM_ARC_DigitalHub em 1200 × 900,
com aparência IFC, intensidade ambiente 0,32, sol 3 e direções `(3, -4, 2)`
e `(-5, -3, 1)`. Excluímos da projeção as superfícies translúcidas.
Entre 1024 e 2048, de 121 a 583 pixels por imagem tiveram diferença
absoluta média RGB acima de 20 em 255. Nessas quatro vistas gerais, o mapa
nativo bastou. O resultado não mede a precisão de detalhes em vistas próximas.

`compare.py` usa `resource` e foi escrito para Linux. `summary.py`
compara pares de relatórios com os prefixos fixos `C20` e `ISS`, seguindo
a convenção `<prefixo>-interactive.json`, `<prefixo>-by-surface.json` e
`<prefixo>-batched.json`.

`materials.py` alterna materiais e tuplas de regras em `view.material`.
`assignment_ms` mede a atribuição e `switch_ms` inclui o
desenho adiado. O ensaio de profundidade de `coverage.py` instala materiais
nativos diretamente nos meshes de teste, fora da composição da vista.
`definitions.py` invalida o estado derivado antes de cada amostra para
incluir a resolução. Os números abaixo são históricos.

A [comparação das arquiteturas de reatividade](COMPARISON.md) explica
como os ensaios de seleção levaram ao [teste com quatro vistas](#quatro-vistas-ifc).

## Definições e superfícies na branch `codex`

Para reproduzir a comparação sem trocar o checkout, execute a partir da
raiz do repositório. O primeiro processo usa a biblioteca da base
`e2b9b02` e o programa de medição anterior à mudança de `Style.material`.
O segundo usa a API atual e inclui `highlight_100`, com cem regras de
superfície e um estilo restrito a cinquenta elementos.

```sh
base=$(mktemp -d)
git archive e2b9b02 src | tar x -C "$base"
git show 68975f1:benchmarks/definitions.py > "$base/definitions.py"
PYTHONPATH="$base/src" poetry run python "$base/definitions.py"
poetry run python benchmarks/definitions.py
PYTHONPATH=. poetry run python benchmarks/coverage.py
```

### Resolução em CPU

[Base](results/rb-before.json) · [Branch](results/rb-after.json).
Python 3.15.2, pygfx 0.18.0, Linux x86-64, Intel Core Ultra 7 155U.
Uma execução por revisão. Cada caso usa uma vista com 5.000 elementos
sintéticos, uma parte por elemento e dez superfícies recorrentes. Duas
iterações de aquecimento e mediana das sete seguintes, em milissegundos.
Os JSON incluem as duas primeiras amostras. A etapa da vista decide
visibilidade e intervenções. A segunda etapa resolve pares, consulta o
cache de materiais e cria `Part`. Não há tesselação, reconciliação de
meshes, atribuição, apresentação nem medida de FPS neste teste.

| Caso | Vista na base | Vista em codex | Palette na base | Palette em codex |
|---|---:|---:|---:|---:|
| Aparência de origem simulada | 5,007 | 5,035 | 4,825 | 4,590 |
| Um material flat | 5,661 | 5,923 | 6,270 | 6,706 |
| Flat e 1 regra de superfície | — | 6,007 | — | 5,998 |
| Flat e 10 regras de superfície | — | 5,887 | — | 6,011 |
| Flat e 100 regras de superfície | — | 6,053 | — | 6,634 |
| 10 regras e uma exceção para 50 elementos | — | 6,166 | — | 20,322 |

Os traços indicam casos ausentes na API anterior. Com um material simples
o tempo mediano de `Palette` aumentou 0,436 ms. Uma única execução por
revisão não estabelece uma diferença estável. Das cem regras, noventa
não correspondem a nenhuma superfície e todas declaram azul. O teste
varia regras consultadas, sem simular cem materiais gráficos distintos.

A tabela por superfície dura um ciclo. Para as dez superfícies, dez
consultas bastam mesmo que cada acabamento apareça 500 vezes. A exceção
por elemento desativa esse reúso na composição inteira e eleva o custo.
Antes de criar índices permanentes, convém medir regras mistas em um
modelo com muitos pares distintos. O ensaio não estima latência interativa.

### Cobertura em renderização por software

[Resultados](results/rb-coverage.json). Vulkan em llvmpipe, LLVM 23.1.5,
Mesa 26.2.8. Sem GPU física. A sonda constrói paredes IFC e usa um canvas
offscreen de 200 × 200, câmera ortográfica e fundo preto. Compara o
quadrado central de 40 × 40 pixels com uma e doze paredes alinhadas.
São médias dos canais RGB de 8 bits, sem interpretação como alpha físico.
As linhas de Phong usam branco com opacidade 0,25. `ghost` usa seu
próprio material sem iluminação. Compare cada linha consigo mesma.

| Modo | Uma | Doze | Pixels iguais |
|---|---:|---:|---|
| auto | 152 | 201 | não |
| solid | 220 | 220 | sim |
| blend | 152 | 218 | não |
| weighted_blend | 152 | 219 | não |
| dither | 150,22 | 149,45 | não |
| bayer | 117 | 117 | sim |
| Style.opacity | 152 | 219 | não |
| ghost | 137 | 137 | sim |

A [documentação de transparência do pygfx](https://docs.pygfx.org/stable/transparency.html)
descreve os modos e as opções de `alpha_config`. A igualdade em `solid`
decorre da cobertura opaca. A estabilidade do `ghost` vem de reutilizar
a mesma máscara Bayer em coordenadas de tela. O resultado de `dither`
mostra por que comparar apenas médias pode esconder diferenças espaciais.

O segundo ensaio usa materiais sem iluminação, vermelho a 0,10 e azul a
0,60, limita cada cobertura a 0,25 e compartilha a máscara. Com o vermelho
à frente e sem escrita de profundidade, forçar o primeiro plano a desenhar
primeiro mudou o RGB médio de (83,59, 0, 106,12) para (0, 0, 137).
Com escrita de profundidade, as médias se mantiveram nas duas ordens
testadas, inclusive com o azul à frente. Isso não valida picking,
contornos, câmera em movimento, vidro real atrás do contexto ou grupos
com tetos independentes. Mantenha essa opção experimental até testar uma
fachada com vidro, um foco opaco atrás e cliques através do contexto.
Não foi introduzida uma passagem intermediária de composição.

## Descoberta de vistas interessadas

Execute `poetry run python benchmarks/reactivity.py` na raiz. Para
repetir a linha de base com o mesmo script, use uma cópia temporária
dos fontes anteriores no caminho de importação.

```bash
base=$(mktemp -d)
git archive e0330ec src | tar -x -C "$base"
PYTHONPATH="$base/src" poetry run python benchmarks/reactivity.py
```

Em [reactivity.json](results/reactivity.json), `reverse` corresponde
a e0330ec e `forward` à consulta de dependências por vista. Em cada
execução, `current` usa a implementação do checkout e `global` substitui
o aviso por uma chamada direta a refresh para todas as vistas.

Cada vista tem 100 elementos fictícios, uma apresentação contadora e
5, 30 ou 100 estilos, dos quais apenas o primeiro declara opacidade.
Uma rodada aquece o processo. Nas cinco seguintes, cada amostra de
`edits` mede microssegundos por atribuição em uma sequência de 20.
`frames` mede em ms uma passagem por todas as vistas após a sequência,
incluindo os acertos de cache. As colunas abaixo usam medianas.

Com 30 vistas, 100 estilos e uma única vista interessada:

| Estratégia | Avisos por edição | Edição (µs) | Preparação CPU (ms) |
|---|---:|---:|---:|
| Índice reverso | 1 | 2,36 | 1,37 |
| Consulta às vistas | 1 | 4,25 | 1,35 |
| Global na rodada forward | 30 | 16,61 | 39,99 |

O custo adicional de procurar as vistas foi pequeno neste intervalo.
Preservar os quadros alheios foi mais importante. Quando todas as vistas
usaram o estilo, as três estratégias precisaram preparar os 30 quadros.
A variação entre processos impede concluir que uma delas prepare mais
rápido o mesmo quadro. O ensaio mede CPU e pedidos de atualização, sem
tesselação, canvas real ou tempo de GPU. A suíte exercita separadamente
dois canvases offscreen com IFC em
`test_two_canvases_share_one_resolution_per_edit_burst`.

## Seleções sob demanda

[Dados brutos](results/selections.json). Linux, Python 3.15.2, CPU 2
fixada com taskset para os dois processos. Para reproduzir na raiz:

```bash
base=$(mktemp -d)
git archive de835cc src | tar -x -C "$base"
py=$(poetry env info -p)/bin/python
PYTHONPATH="$base/src" taskset -c 2 "$py" benchmarks/selections.py
PYTHONPATH=src taskset -c 2 "$py" benchmarks/selections.py
```

O cursor alterna entre 4.999 e 5.000 membros. O ensaio usa uma ou 24
interseções com o mesmo conjunto permitido, para manter os resultados
grandes. Dois ciclos de aquecimento, oito medidos. Cada ciclo mede a
edição e a primeira leitura, depois cinco leituras diretas de grupo()
sem nova edição. São tempos de CPU sem IFC, GPU ou evento de janela.

Medianas em ms para 24 interseções. O total por ciclo soma edição e
primeira leitura antes de calcular a mediana. A última coluna mostra
a leitura direta adicional, inclusive quando existe uma vista.

| Uso | de835cc | Nova branch | Leitura extra antes → depois |
|---|---:|---:|---:|
| Expressão isolada | 9,77 | 10,79 | 0,0006 → 4,70 |
| Fonte + preparação do quadro | 14,51 | 11,97 | 0,0017 → 2,30 |
| Restrição + preparação do quadro | 15,29 | 16,22 | 0,0009 → 5,19 |

A construção da cadeia isolada reteve 12.619.968 bytes antes e 6.464
depois. O pico adicional na primeira leitura, medido separadamente, passou
de 249 para 12.722.048 bytes. O tracemalloc começa depois de preparar o
cursor e o conjunto permitido. Os números de construção excluem as vistas.
Não medem RSS nem permitem afirmar redução do pico global do processo.

As operações deixam de guardar resultados entre leituras. O custo migra
para quem lê e varia entre execuções. Para processamento repetitivo,
capture o frozenset uma vez. Uma execução por revisão é insuficiente
para atribuir vantagem geral de velocidade a qualquer estratégia.

## Quatro vistas IFC

Com modelos sem vigas, use `--ifc-class IfcWall` ou outra classe com
pelo menos dois produtos representados dentro e dois fora da classe.

Comparamos `3887282` e `8452982` no ISSUE_021_Mini Project, arquivo local
de 3.355.844 bytes e 2.636 produtos representados. Quatro vistas do mesmo
modelo compartilham a regra `hidden @ (cursor & beams)`. Cada vista tem
seu próprio cursor de realce para isolar o custo da restrição. Alternar
entre duas entidades que não são vigas mantém a imagem. Alternar entre
duas vigas troca qual delas fica oculta.

Use o mesmo script em processos separados para cada revisão, primeiro
na ordem indicada e depois na inversa. O IFC não integra o repositório.

```bash
py=$(poetry env info -p)/bin/python
model="$HOME/Documents/examples_ifc/ISSUE_021_Mini Project.ifc"
for rev in 3887282 8452982 8452982 3887282; do
    dst=$(mktemp -d)
    git archive "$rev" src | tar -x -C "$dst"
    PYTHONPATH="$dst/src" "$py" benchmarks/session_ifc.py "$model" --offscreen
done
```

Dois aquecimentos e oito edições por caso em cada processo. As medianas
abaixo reúnem 16 edições por versão. Cada edição pode desenhar até quatro
quadros. Os [dados brutos](results/session_ifc.json) incluem abertura,
preparação geométrica inicial, edição do cursor, preparação das vistas e
desenho com leitura dos pixels. Verificamos a identidade das geometrias
compartilhadas e quais elementos ficaram visíveis.

| Restrição | Total anterior (ms) | Total atual (ms) | Desenhos antes → depois |
|---|---:|---:|---:|
| Mesmos membros | 293,004 | 0,026 | 64 → 0 |
| Troca de viga | 298,477 | 301,897 | 64 → 64 |

Ao trocar a viga, a mediana de `cursor.set` passou de 0,423 para 0,476 ms.
Na primeira rodada, a mediana total passou de 301 para 407 ms, com possível
concorrência da suíte de testes. Na segunda, passou de 296 para 295 ms.
Não há evidência de ganho ou perda consistente no tempo total desse caso.

O desenho usa llvmpipe via Vulkan em CPU, offscreen, 320 × 240 por vista.
O tempo inclui a organização gráfica e a leitura dos pixels. Não mede
apresentação em monitor, GPU física ou latência de clique. A redução em
edições sem efeito depende de não haver outro motivo de redesenho, como
o realce do próprio cursor. Não extrapole para seleções em massa.
