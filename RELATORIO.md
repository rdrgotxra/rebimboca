# Duas maneiras de representar o mesmo edifício

Experiência local em `experiment/ifc-comparison`, a partir de `8dbb098`.
[Exemplo Marimo](examples/ifc_marimo.py) · [Uso no console](README.md) ·
[Medições](benchmarks/)

**Eu adotaria B, uma malha por aparência, como ponto de partida para
o visualizador.** No Mini Project, trocar a opacidade de cerca de 10% do
modelo com uma cor de base levou 173 ms em B e 448 ms em A. Com dez
cores, foram 133 e 483 ms. Escolheria A para investigar edições isoladas
frequentes de geometria. Ela preserva os buffers dos demais elementos e
facilita inspecionar a relação entre um produto e sua malha.

## O que ficou fixo

As duas variantes compartilham a mesma API Python. A escolha do layout
é privada. O Studio ou um notebook pode trocar a representação sem
conhecer índices de faces, materiais ou lotes.

| Operação | Contrato desta experiência |
|---|---|
| `arch = ifc.open(path)` | Arquivo nativo do IfcOpenShell. Nenhum registro global de modelos. |
| `building = arch, struct` | Tupla Python. Reatribuir o nome não altera as vistas existentes. |
| `view = bim.View(source=building)` | Aceita arquivos e seleções combinados. A construção enumera produtos. A apresentação gera as superfícies. |
| `view.source`, `view.exclude`, `e in view` | Fonte expandida em conjunto congelado, exclusões absolutas e pertencimento. Sem segunda coleção pública. |
| `bim.update(arch)` | Após edições em memória, reavalia os produtos das fontes vinculadas e invalida as geometrias desse arquivo nas vistas abertas. |
| `view.style`, `view.overlay` | Sequências vivas de Styles com precedência por propriedade. |
| `bim.Style(visible=…, opacity=…, color=…, background=…)` | Três propriedades por elemento e um fundo global. |
| `from rebimboca import styles` | Acervo editável com `ghost`, `visible`, `hidden`, `alert` e `highlight`. Mantidos os três atalhos antigos por compatibilidade. |
| `bim.select(walls)`, `bim.selection()`, `bim.select()` | Substituir, consultar ou limpar a seleção do interpretador. |
| `view.explain(e)` | Pertencimento, resultado e, por propriedade, componente, índice e Style que declarou o valor. |
| `view.show()`, `view.close()` | Apresentação própria com câmera ortográfica interna, órbita e enquadramento inicial. |
| `view.render(size=(800, 600))` | Array NumPy RGBA de 600 × 800 pixels, com enquadramento novo e seleção atual. |

### Por que uma única fonte pública funciona aqui

Duas vistas podem ter exatamente as mesmas paredes hoje. Uma recebeu o
arquivo e outra recebeu uma lista. Se você acrescentar amanhã uma parede
com representação e chamar `bim.update(arch)`, apenas a primeira passa a
incluí-la automaticamente. O descritor conserva essa diferença inclusive
quando a nova atribuição produz o mesmo conjunto. A seleção de um Style
continua congelada. Atribuir `view.source = view.source` transforma
deliberadamente a origem em uma seleção explícita.

`bim.update` não reabre o arquivo no disco. Os vínculos são locais ao
interpretador. O realce de seleção é temporário e preserva a declaração
original. Elementos excluídos, ocultos ou de opacidade zero não ganham
malha. O realce torna os demais selecionados opacos e laranja. A seleção
retém referências até ser limpa ou substituída. Fechar uma vista não
limpa a seleção de outra.

## Onde os caminhos se separam

[`_ifc.py`](src/rebimboca/_ifc.py) gera posições em metros no sistema
mundial do arquivo e índices de triângulos. Vistas abertas reaproveitam
os arrays CPU de entidades em comum. Cada apresentação possui sua cena,
malhas e câmera. Não há garantia de compartilhamento de buffers GPU.

Em [`_meshes.py`](src/rebimboca/_meshes.py), A mantém dois sentidos
de consulta entre elemento e malha. Mudar uma cor troca o material. B
concatena os vértices por cor e opacidade, corrige os índices e guarda o
limite final das faces de cada elemento. Se três peças ocupam 4, 7 e 2
triângulos, os limites são 4, 11 e 13. A face 4 pertence à segunda peça.
Uma busca binária recupera a entidade. Uma mudança de aparência pode
reconstruir os buffers de dois grupos, inclusive um muito grande.

## Resultados

C20-Institute-Var-2 tem 702 produtos representados e 42.960 triângulos
nesta experiência. ISSUE_021_Mini Project tem 2.636 e 241.016.
Nenhum candidato filtrado ficou sem malha nesses arquivos.
O arquivo menor em disco foi o mais trabalhoso para o renderer.

### Separando o custo das malhas

Tempos em ms. A coluna de memória é o pico de RSS de todo o processo
em MiB. Uma aparência inicial. Edições incluem reconciliação e desenho.

| Modelo | Layout | Malhas | Montagem | Primeiro desenho | Redesenho | Recolorir 1 | Recolorir ~10% | Pico MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| C20 | A | 702 | 184,0 | 1.690 | 28,0 | 31,4 | 97,9 | 444 |
| C20 | B | 1 | 3,3 | 1.214 | 21,9 | 38,1 | 37,8 | 426 |
| Mini | A | 2.636 | 542,2 | 3.566 | 85,1 | 94,6 | 416,8 | 597 |
| Mini | B | 1 | 8,8 | 873 | 35,8 | 116,9 | 102,7 | 666 |

A foi mais rápida na recoloração individual em ambos. B usou cerca de
68 MiB a mais no Mini. Não se pode inferir VRAM a partir desses picos.
A tesselação ocorreu antes da montagem e levou cerca de 6–7 s no C20
e 9 s no Mini. Ela é comum às duas variantes e domina a primeira espera.
O primeiro desenho exclui criação do renderer, abertura e tesselação.

### Medindo o que o usuário faz

Agora o caminho começa em `bim.select(element)` ou na criação e
atribuição de `styles.ghost @ subset` para um décimo dos produtos.
Inclui resolução de Styles, atualização da cena e leitura dos pixels.
Seleção aqui é programática, sem tempo do mouse ou transporte do widget.

| Modelo | Cores | Selecionar A | Selecionar B | Transparência A | Transparência B |
|---|---:|---:|---:|---:|---:|
| C20 | 1 | 80,9 | 100,7 | 156,2 | 112,7 |
| C20 | 10 | 90,8 | 91,2 | 218,1 | 92,6 |
| Mini | 1 | 164,0 | 170,2 | 448,2 | 173,0 |
| Mini | 10 | 167,3 | 126,9 | 482,7 | 132,5 |

O caso de dez cores divide os elementos por posição na sequência dos
STEP IDs ordenados. A intervenção de 10% atinge uma dessas classes por
vez. Isso favorece B. O resultado com uma cor mostra o custo de partir
um conjunto grande. Para decidir sobre edição intensiva, eu mediria
também seleções espaciais dispersas entre muitas aparências.

## Evidência e limites

- Linux, Python 3.15.2, IfcOpenShell 0.9.0.post1 com duas threads,
  NumPy 2.5.5, pygfx 0.18.0, RenderCanvas 3.1.0. Vulkan em llvmpipe
  (LLVM 23.1.5, CPU). São desenhos reais fora da tela. Sem medição em
  GPU dedicada, interação manual no desktop ou navegador.
- Primeiro ensaio em 480 × 360, duas execuções por combinação em processos
  separados, ordem B/A e A/B. Medianas das duas montagens e dos picos.
  Cinco amostras por operação em cada execução, mediana das dez somas.
  Quadros iniciais opacos idênticos pixel a pixel nos quatro pares.
  Os mesmos 21 pontos por par retornaram os mesmos STEP IDs. As repetições
  usam o mesmo enquadramento. Isso não prova equivalência de transparência.
- Segundo ensaio em 720 × 540, A seguida de B no mesmo processo, cinco
  amostras por condição, mediana. Cache, carga do host e compilação de
  shaders podem variar. Diferenças pequenas são inconclusivas.
- O caminho integrado gerou também imagens 800 × 600 dos dois arquivos.
  O notebook executou via `app.run()` com widgets anywidget. Os testes
  injetam eventos de ponteiro no renderer e verificam a outra vista.
- Para limitar custo, ficaram de fora DigitalHub, Viadotto e Holter.
  Nenhuma gravação nos modelos. A importação é síncrona e ainda pode
  bloquear o shell. O filtro padrão omite espaços, aberturas, produtos
  sem representação e representações exclusivamente 2D/curvas indicadas
  no código. Produtos sem GlobalId são ignorados pela tesselação por
  risco de travamento observado com um IFC sintético inválido.
- Arquivos precisam estar alinhados. Não há federação georreferenciada,
  compensação de precisão para coordenadas grandes nem importação das
  cores IFC. Remoção destrutiva de entidades com referências ainda vivas
  e substituição de arquivo não foram validadas. Recrie as vistas e
  seleções para esses casos. Não há sincronização entre processos.
- Permanecem fora do recorte camadas, câmera pública, cortes, arestas,
  gradientes, nuvens de pontos e geometria arbitrária do pygfx. A
  seleção global merece isolamento por aplicação se houver múltiplos
  notebooks independentes no mesmo interpretador.

## Reprodução

Os JSON de `benchmarks/` preservam as medições. Para conferir as tabelas
a partir da raiz, execute `poetry run python benchmarks/summary.py benchmarks`.
Para repetir com os arquivos locais, use Bash. As matrizes de pixels
ficam no diretório temporário e são comparadas se disponíveis.

```bash
out=$(mktemp -d)
for f in ~/Documents/examples_ifc/{C20*,ISSUE_021*}; do
    tag=$(basename "$f" | cut -c1-3)
    for k in batched individual; do
        poetry run python benchmarks/compare.py "$f" "$k" "$out/$tag-$k.json"
    done
    for k in individual batched; do
        poetry run python benchmarks/compare.py "$f" "$k" "$out/$tag-$k-2.json"
    done
    poetry run python benchmarks/interactive.py "$f" "$out/$tag-interactive.json"
done
poetry run python benchmarks/summary.py "$out"
```
