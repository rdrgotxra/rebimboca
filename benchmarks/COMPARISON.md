# Comparação das duas arquiteturas de reatividade

Este documento registra o ensaio histórico de `7667093` e `3887282`.
Para reproduzi-lo, use o checkout de `3887282`, inclusive os testes.
A etapa seguinte alterou a invalidação por cursor. Veja o
[ensaio com quatro vistas](README.md#quatro-vistas-ifc).

A pergunta para a revisão é onde vale a pena manter estado entre
interações. A referência guarda os resultados das expressões de seleção.
A experimental guarda as entradas mutáveis e calcula os conjuntos
derivados quando alguém precisa deles. As duas preservam o conteúdo
da vista e compartilham a preparação de um quadro entre seus canvases.

## Quais revisões comparar

- `experiment/view-state` em `7667093` é a referência com propagação
  imediata entre conjuntos.
- `experiment/unified-reactivity` em `3887282` inclui
  `19443c6` e o ajuste posterior de consultas pontuais.
- A base comum é `de835cc`. Compare as pontas diretamente. O diff com
  três pontos omite a correção feita na referência após a bifurcação.

```bash
a=7667093
b=3887282
git diff "$a" "$b" -- src/rebimboca
git diff "$a" "$b" -- tests
```

## Uma interação para seguir no código

Para executar o exemplo nas duas revisões históricas, passe `style=`
no lugar de `layers=` ao construir `review`.

```python
import rebimboca as bim

cursor = bim.Selection()
walls = cursor & {"wall", "partition"}
detail = bim.View(source=walls)
review = bim.View(
    source=("wall", "door"),
    layers=bim.presets.hidden @ walls,
)
cursor.set("wall", "door")
assert set(detail.source) == {"wall"}
assert review.resolve("wall")["visible"] is False
assert review.resolve("door").get("visible", True)
```

Siga `cursor.set` em `_selection.py` e `select` em `_runtime.py`. Depois
retire só a porta do cursor. O conjunto de paredes continua igual. Quem
percebe isso, quando e a que custo?

| Pergunta | view-state | unified-reactivity |
|---|---|---|
| O que guarda a interseção? | Operandos, resultado e vínculos reversos fracos | Operandos e operação |
| Quem reage à edição? | A propagação percorre expressões dependentes e identifica resultados alterados | As vistas identificam entradas mutáveis usadas por fontes e restrições |
| Quando a fonte da vista muda? | Após propagar o novo conjunto | Ao reavaliar a fonte afetada e comparar com o conteúdo confirmado |
| Quando se testa a restrição? | Consulta ao conjunto mantido pela expressão | Durante a consulta pontual ou a preparação do quadro, com resultados temporários compartilhados por passagem |
| E se só a porta mudar? | A interseção inalterada pode evitar uma invalidação | A restrição pode invalidar a representação mesmo sem mudança efetiva |

Em `_view.py`, compare o vínculo com a geometria e a preparação do
quadro. Em `_definition.py`, `_inspect.py` e `_materials.py`, confira se
uma pergunta sobre um elemento e a preparação em lote concordam. Um
material pode ter mais de um candidato, como janela e superfície de
vidro. A interseção exige o mesmo candidato nos dois lados.

O nome da experimental tem alcance limitado. Consultas externas e
arquivos continuam dependendo de `bim.update()` e de publicação
coordenada. O cursor continua imediato. A câmera mantém ouvintes das
apresentações. Nenhuma das duas introduz uma sessão ou registro global
de declarações.

## Paridade verificada

As exportações e assinaturas públicas conferidas coincidiram. Durante
a comparação, uma atualização explícita de uma vista chegou a limpar
geometria e reenquadrar outra ligada apenas por uma restrição de estilo
na referência. O commit `7667093` corrigiu esse caso sem trocar a
estratégia de propagação. As duas versões incluem a regressão em
`tests/test_update.py` e os testes de consultas pontuais em
`tests/test_selection_algebra.py`.

Rodamos os 288 casos comuns nos dois códigos. A suíte própria da
referência tem 279 casos. A da experimental tem 289. O teste adicional
que exige avaliação tardia de uma expressão sem consumidor distingue
as estratégias por construção. Excluímos apenas esse teste na execução
cruzada da referência. A suíte inclui renderização e picking offscreen.
Janela desktop e Marimo reais ficaram fora desta verificação.

Para reproduzir, use o checkout da experimental, com as dependências
instaladas pelo Poetry. Confira o caminho do módulo em cada processo.

```bash
py=$(poetry env info -p)/bin/python
tmp=$(mktemp -d)
git archive 7667093 src | tar -x -C "$tmp"
PYTHONPATH="$tmp/src" "$py" -c 'import rebimboca; print(rebimboca.__file__)'
PYTHONPATH="$tmp/src" "$py" -m pytest -q tests \
  -k 'not test_unused_expressions_are_lazy_and_diamonds_share_one_evaluation'
PYTHONPATH=src "$py" -m pytest -q tests
```

## Custos observados

Medianas em ms para o laço inteiro de chamadas a `view.resolve(item)`.
Uma interseção do cursor com todos os elementos, dois aquecimentos e
seis amostras por tamanho, Python 3.15.2, CPU lógica 2 fixada no Linux.
Os [dados brutos](results/point_reads.json) mostram variação
entre amostras, em particular na referência.

| Chamadas | Referência | Experimental em 19443c6 | Experimental revisada |
|---:|---:|---:|---:|
| 500 | 2,48 | 4,05 | 1,53 |
| 5.000 | 16,17 | 350,21 | 15,66 |

A primeira experimental reconstruía a interseção inteira a cada
elemento. A revisão limita os operandos aos candidatos da pergunta.
O ensaio mostra que a penalidade grande desse caso desapareceu.
A diferença pequena entre as pontas não estabelece uma vencedora.

```bash
for rev in 7667093 19443c6 HEAD; do
    dst=$(mktemp -d)
    git archive "$rev" src | tar -x -C "$dst"
    PYTHONPATH="$dst/src" taskset -c 2 "$py" benchmarks/point_reads.py
done
```

Ler o conjunto inteiro com `walls()` é outra operação. O
[ensaio anterior](README.md#seleções-sob-demanda) comparou
`de835cc` à avaliação tardia em uma cadeia de 24 interseções de 5 mil
membros. O armazenamento retido após construir a expressão caiu de
12.619.968 para 6.464 bytes. O pico adicional na primeira leitura subiu
de 249 para 12.722.048 bytes e leituras integrais repetidas ficaram
mais caras. São alocações rastreadas por tracemalloc. Nenhum desses
ensaios mede FPS, memória total do processo ou latência de um clique.

## Perguntas para uma avaliação independente

1. Qual percurso é mais fácil de reconstruir quando uma consulta falha,
   uma fonte é substituída ou o mesmo cursor chega por dois caminhos?
2. O que custa mais em uma sessão real, manter resultados intermediários
   vivos ou recalcular expressões e invalidar quadros sem efeito visual?
3. Há divergência observável entre o conteúdo de uma vista, a inspeção e
   o desenho? Procure um contraexemplo pequeno antes de propor mudanças.
4. Que mecanismo se consegue remover em cada versão preservando a API,
   a coerência dos callbacks e o compartilhamento entre canvases?
