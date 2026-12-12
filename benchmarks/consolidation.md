# Consolidação da resolução de faces

O experimento compara o caminho público de atribuição antes e depois
da consolidação, no layout agregado. Os dois caminhos receberam
os mesmos triângulos, identificadores e aparências extraídos da fonte.
A matriz dos três layouts continua no [relatório do ciclo anterior](README.md).

Nesta rodada, a conversão agrega intervalos de faces por elemento.
A resolução usa o ponteiro nativo do arquivo para contextualizar os
STEP ids. Ela expande regras de elemento para faces quando a geometria
precisa de divisão ou filtragem. Uma regra que cobre toda a geometria
pode usar o material diretamente. A reatividade continua atualizando a
cena integralmente.

## Método

- A linha de base vem de um `git archive 904c4ed`. As medições finais
  foram feitas em uma cópia de `src/` da versão consolidada. Os JSONs
  guardam os digests dos módulos. A rodada `revised` repete um
  subconjunto com os últimos ajustes e tem seus próprios digests.
- Um NPZ descartável por fonte mantém os mesmos arrays de extração
  entre as versões. Os testes leram o arquivo IFC para resolver as
  entidades nativas. A leitura, a tessellation e a organização são
  medidas à parte dos tempos das atribuições.
- Uma cena começa com material uniforme no arquivo inteiro. Cada caso
  mede atribuição, substituição, reafirmação e remoção. A declaração de
  material uniforme é restaurada antes da próxima repetição quando é
  a própria chave editada. Na remoção da chave da fonte, a apresentação
  volta às aparências originais.
- O estilo visual é a entidade `IfcSurfaceStyle` que cobre mais faces
  na extração. As seleções elementares usam a seed 273. A porcentagem se
  refere à quantidade de elementos e não à quantidade de triângulos.
- Cada operação tem três amostras. O tempo de setter inclui a validação,
  a notificação e a reconciliação síncrona. Foram instrumentados
  descriptor antes da notificação, propagação, resolução da fonte,
  agrupamento e construção de geometrias derivadas. O resíduo em
  `sync` inclui preparação de regras, criação de meshes e reconciliação.
  Os relógios são aninhados, com custo pequeno de instrumentação.
- O DigitalHub desenha em offscreen 200 × 200 com o renderer real.
  O adaptador é CPU Vulkan llvmpipe, Mesa 26.2.8 com LLVM 23.1.5.
  As medidas de bitmap incluem trabalho do backend e readback.
  O Mini e a Holter usam os objetos pygfx, com renderer substituído.
- Fedora 45, kernel 7.3.8, Intel Core Ultra 7 155U, Python 3.15.2,
  IfcOpenShell 0.9.0.post1, NumPy 2.5.5, pygfx 0.18.0, wgpu 0.33.0 e
  RenderCanvas 3.1.0.
- O primeiro bitmap inclui inicialização e então há um frame de
  aquecimento. Com três repetições e sem alternar a ordem dos
  processos, as medianas são descritivas desta execução. Os tempos
  de primeiro quadro são amostras individuais. Não foi medida
  apresentação em janela, GPU física ou VRAM.

### Reprodução

O argumento `--cache` é opcional. Sem ele o runner extrai no processo,
e a organização e as operações continuam medidas separadamente.

```bash
files="$HOME/Documents/examples_ifc"
snapshot=$(mktemp -d /tmp/rebimboca-baseline.XXXXXX)
git archive 904c4ed | tar -x -C "$snapshot"
py=$(poetry env info -e)

PYTHONPATH="$snapshot/src" RENDERCANVAS_BACKEND=offscreen "$py" \
  benchmarks/consolidation.py "$files/FM_ARC_DigitalHub.ifc" \
  /tmp/consolidation-baseline-digital.json --gpu
PYTHONPATH="$PWD/src" RENDERCANVAS_BACKEND=offscreen "$py" \
  benchmarks/consolidation.py "$files/FM_ARC_DigitalHub.ifc" \
  /tmp/consolidation-final-digital.json --gpu
PYTHONPATH="$PWD/src" RENDERCANVAS_BACKEND=offscreen "$py" \
  benchmarks/consolidation.py "$files/FM_ARC_DigitalHub.ifc" \
  /tmp/consolidation-visible-digital.json --gpu --visible \
  --cases one 1% 50% 99%
```

Para repetir com o Mini, use `ISSUE_021_Mini Project.ifc` e omita
`--gpu`. Para a Holter, use `ISSUE_053_20181220Holter_Tower_10.ifczip`
sem GPU e `--cases one 1% 50% 99% style source` na rodada de materiais.
A rodada de visibilidade da Holter tem os mesmos quatro casos da
DigitalHub e omite `--gpu`. O probe de precisão recebe o arquivo
`Viadotto Acerno.ifc` e um caminho JSON de saída.

```bash
PYTHONPATH="$PWD/src" "$py" benchmarks/precision.py \
  "$files/Viadotto Acerno.ifc" /tmp/consolidation-precision.json
```

Para guardar a tessellation e repetir o microbenchmark de ownership
e máscaras, extraia usando o próprio conversor.

```bash
holter="$files/ISSUE_053_20181220Holter_Tower_10.ifczip"
PYTHONPATH="$snapshot/src" "$py" - "$holter" /tmp/holter-extract.npz <<'PY'
import json
import sys
from pathlib import Path
from time import perf_counter

import ifcopenshell
import numpy as np

from rebimboca._ifc_importer import extract

model = ifcopenshell.open(sys.argv[1])
start = perf_counter()
data = extract(model, threads=4)
elapsed = (perf_counter() - start) * 1000
cache = Path(sys.argv[2])
styles = data.pop("styles")
np.savez(cache, **data)
cache.with_suffix(".json").write_text(
    json.dumps({"styles": styles, "extract_ms": elapsed})
)
PY
"$py" benchmarks/consolidation_micro.py "$holter" \
  /tmp/holter-extract.npz /tmp/consolidation-micro.json
```

## Materiais

| Fonte | Elementos | Faces | Leitura inicial s | Tessellation s |
| --- | ---: | ---: | ---: | ---: |
| DigitalHub | 769 | 334.530 | 0,25 | 11,77 |
| Mini Project | 2.636 | 241.016 | 0,10 | 5,58 |
| Holter Tower | 60.296 | 2.580.410 | 3,88 | 73,81 |

A extração foi a mesma nas duas versões. Leitura inicial e tessellation
foram feitas no snapshot com quatro threads. A quantidade de elementos
aumenta do DigitalHub para o Mini, apesar da diminuição de triângulos.

| Fonte | Chave | Atribuição anterior ms | Final ms | Remoção anterior ms | Final ms |
| --- | --- | ---: | ---: | ---: | ---: |
| DigitalHub | Um elemento | 22,35 | 7,68 | 10,93 | 0,55 |
| DigitalHub | 50% | 27,17 | 10,63 | 11,20 | 1,04 |
| DigitalHub | Estilo | 19,47 | 16,64 | 10,75 | 0,54 |
| DigitalHub | Fonte | 9,96 | 0,14 | 22,49 | 22,74 |
| Mini | Um elemento | 17,77 | 4,23 | 7,38 | 0,81 |
| Mini | 50% | 27,10 | 8,70 | 9,05 | 2,29 |
| Mini | Estilo | 13,76 | 9,89 | 6,91 | 0,44 |
| Mini | Fonte | 7,24 | 0,07 | 16,54 | 12,26 |
| Holter | Um elemento | 198,65 | 53,44 | 72,27 | 1,23 |
| Holter | 1% | 205,73 | 57,97 | 73,52 | 2,21 |
| Holter | 50% | 408,65 | 159,61 | 134,08 | 72,33 |
| Holter | 99% | 572,19 | 244,31 | 184,39 | 148,54 |
| Holter | Estilo | 145,33 | 127,19 | 70,82 | 1,20 |
| Holter | Fonte | 70,80 | 0,31 | 173,44 | 156,19 |

Dados brutos em pares por fonte:

- [DigitalHub anterior](consolidation-baseline-digital.json) e
  [final](consolidation-final-digital.json).
- [Mini Project anterior](consolidation-baseline-mini.json) e
  [final](consolidation-final-mini.json).
- [Holter Tower anterior](consolidation-baseline-holter.json) e
  [final](consolidation-final-holter.json).

A atribuição uniforme na Holter passou de 70,80 ms a 0,31 ms.
Esse caso sai antes de agrupar as faces por estilo. Para colorir um
elemento, o agrupamento mediano caiu de 174,54 para 25,16 ms, enquanto
os buffers de índices derivados custaram 25,05 e 26,34 ms. A edição
de um estilo original percorre a tabela por face. Remover o material
uniforme restaura a partição inteira por aparências IFC e continua
custando cerca de 156 ms na Holter.

Remover declarações de 99% dos elementos da Holter ainda toma
148,54 ms. A instrumentação atribui 147,21 ms às operações do
descriptor anteriores à notificação. Uma tentativa de reduzir custo de
desenho nesse caso teria benefício pequeno. A reatividade já resolve
rapidamente o material uniforme que volta a prevalecer.

O setter de um elemento no DigitalHub melhorou 14,67 ms, enquanto
o desenho e readback seguintes ficaram em aproximadamente 60 ms
nas duas versões. A primeira apresentação offscreen levou 789 ms
no snapshot e 768 ms no final após `show()`. Esses dois valores são
amostras frias individuais e não permitem atribuir ganho ao renderer.

## Visibilidade

A rodada inicia com a mesma aparência uniforme e reduz apenas as faces
que podem ser desenhadas. Restaurar significa remover a declaração de
visibilidade. Os estados restaurados têm todas as faces da referência.

| Fonte | Ocultar | Faces após ocultar | Setter ms | Bitmap ms | Restaurar ms |
| --- | --- | ---: | ---: | ---: | ---: |
| DigitalHub | Um elemento | 334.518 | 4,85 | 69,55 | 0,53 |
| DigitalHub | 1% | 331.882 | 4,74 | 63,88 | 0,55 |
| DigitalHub | 50% | 145.577 | 4,00 | 37,50 | 1,17 |
| DigitalHub | 99% | 3.108 | 3,70 | 7,21 | 2,31 |
| Holter | Um elemento | 2.580.398 | 52,27 | — | 0,95 |
| Holter | 1% | 2.559.934 | 38,87 | — | 1,95 |
| Holter | 50% | 1.297.210 | 118,96 | — | 74,17 |
| Holter | 99% | 20.702 | 200,94 | — | 145,94 |

[DigitalHub bruto](consolidation-visible-digital.json) e
[Holter bruta](consolidation-visible-holter.json). Na Holter, ocultar
uma peça mantém quase todos os triângulos visíveis. Só construir a
geometria derivada custou 31,45 ms. Ocultar 99% barateia o novo buffer de
índices, enquanto aumenta o trabalho de declarar 59.693 chaves.
No DigitalHub, alterar o tamanho da região afeta também o custo do
frame. A restauração volta a 334.530 faces e aos tempos de desenho da
cena integral.

## Experimentos isolados

[Dados brutos](consolidation-micro-holter.json). Sete amostras após
aquecimento, chaves nativas já obtidas do IFC. O comparativo procura
o custo de reconhecer a fonte de 60.296 chaves. O hit em cache
considera todas as entradas já preenchidas.

| Operação | Mediana ms |
| --- | ---: |
| Igualdade de `.file` com a fonte | 130,08 |
| Chamar `file_pointer()` e comparar | 38,03 |
| Construir cache dict | 39,43 |
| Hit em cache dict | 21,06 |
| Construir cache fraco | 96,79 |
| Hit em cache fraco | 64,13 |

A consulta direta reduz o custo sem reter entidades. O dict supera
a consulta direta quando há reaproveitamento suficiente dos hits.
Isso exigiria política de vida das entradas, e a vantagem medida
é isolada. A implementação usa a consulta direta. O cache fraco deste
experimento teve hit mais lento que a chamada direta.

Os 2.580.410 identificadores densos da Holter usam 10,32 MB. IDs e
offsets para 60.296 intervalos usam 0,724 MB, com offsets de 64 bits
no experimento. A máscara final continua por face quando a operação
exige essa granularidade.

| Seleção | Máscara densa ms | Máscara por runs, expandida ms |
| --- | ---: | ---: |
| Um elemento | 6,26 | 0,41 |
| 1% | 13,23 | 0,80 |
| 50% | 14,25 | 3,16 |
| 99% | 13,28 | 6,17 |

As máscaras foram comparadas elemento a elemento. As duas variantes
usam `np.isin`, com entrada densa ou comprimida. Isso mede apenas a
máscara booleana. O agrupamento material real acrescenta precedência,
seleção de estilos, alocação e ordenação.

## Precisão de coordenadas

[Probe reproduzível](precision.py) e
[saída bruta](consolidation-precision.json). O Viadotto foi amostrado
em dois fixadores, duas estacas e duas vigas. A tessellation produziu
diagnósticos nativos ao processar as vigas e terminou para os seis
elementos. A amostra é pequena e as coordenadas foram estimadas antes
de qualquer apresentação ou transformação de câmera.

Cada peça foi tessellada em coordenadas locais e em coordenadas de
engenharia com posicionamentos aplicados, `use-world-coords=True`.
O cálculo separado do sistema de mapa usou `IfcMapConversion`,
`get_wcs()` e a conversão de unidades do projeto. No arquivo, a
conversão #253317 informa Eastings 504.895,063, Northings 4.509.260,698,
altura 722,154 e CRS EPSG:32633. As coordenadas de engenharia da
amostra continuam perto da origem. Nas coordenadas de mapa,
o espaçamento entre valores float32 chega a 0,5 m.

| Dados do probe | Erro do float32 absoluto | Faces degeneradas em float64 | Após cast absoluto | Após recenter |
| --- | ---: | ---: | ---: | ---: |
| IFC sintético, detalhe de 1 mm a grandes coordenadas | 1,00 mm | 0 | 1 | 0 |
| Viadotto, engenharia | 1,90 µm | 0 | 0 | 0 |
| Viadotto, mapa | 0,24965 na unidade de mapa | 0 | 656 | 0 |

O sintético usa um triângulo com catetos de 1 mm posicionado em
(1.000.000, 2.000.000, 300) m. Subtrair uma origem comum em float64
antes do cast preservou a face. No Viadotto, o mesmo recenter reduziu
o maior erro de mapa da amostra para menos de 1 µm na unidade de mapa.
A verificação reconstrói coordenadas em CPU com float64. Uma solução
de representação precisaria também validar as transformações da
câmera e a posição relativa entre fontes. A opção de origem comum da
cena e seu contrato de picking e coordenadas permanecem em estudo.

## Revisão independente

A rodada final reduzida repetiu as operações com uma passagem na
remoção de chaves, prioridade máxima calculada por fonte e a
detecção antecipada de regras de estilo. Usa a mesma tessellation e
seed. A última troca da sentinela do módulo por uma sentinela local
foi posterior a esta rodada. O número de operações no loop ficou igual.

| Fonte e operação | Baseline ms | Primeira consolidação ms | Revisada ms |
| --- | ---: | ---: | ---: |
| DigitalHub, atribuir um elemento | 22,35 | 7,68 | 6,18 |
| DigitalHub, remover 99% | 13,42 | 2,58 | 1,73 |
| Holter, atribuir um elemento | 198,65 | 53,44 | 46,52 |
| Holter, atribuir 99% | 572,19 | 244,31 | 247,38 |
| Holter, remover 99% | 184,39 | 148,54 | 97,43 |
| Holter, remapear estilo | 145,33 | 127,19 | 122,13 |
| Holter, atribuir à fonte | 70,80 | 0,31 | 0,32 |

Os dados de material revisados estão disponíveis para
[DigitalHub](consolidation-revised-digital.json) e
[Holter](consolidation-revised-holter.json). Para visibilidade,
[DigitalHub](consolidation-revised-visible-digital.json) mede
restauração entre 0,48 e 2,17 ms. Na
[Holter](consolidation-revised-visible-holter.json), restaurar
99% caiu de 145,94 a 96,02 ms. As restaurações dos dois modelos
continuaram mostrando todas as faces de referência.

A comparação sustenta o caminho rápido uniforme, o uso de offsets no
domínio adequado e a resolução direta da origem das entidades. Mostra
também os limites da melhoria. A edição de maiores seleções desloca
o custo para os mapeamentos Python. Estilo original e remoção de uma
aparência geral ainda podem exigir percorrer todas as faces. Um
próximo experimento de atualização parcial teria de separar essas
operações e comparar a complexidade adicional com seus tempos
ponta a ponta.

A continuidade do código de resolução integral é uma boa referência
de correção. Material e visibilidade usam o mesmo mecanismo de
precedência, e os offsets são compartilhados entre vistas. Um
mapeamento por posição só funciona quando os intervalos de uma
geometria correspondem à ordem dos seus índices locais. A origem
da face e o STEP id devem ser verificados separadamente ao particionar.

As medições finais comparam o agregado. A primeira matriz com A/B/C
continua sendo a evidência para escolher um layout por cenário.
Repetições em processos alternados, GPU física e apresentação
em janela esclareceriam o impacto no tempo percebido. As melhorias
de interação medidas aqui valem para os casos e adaptadores registrados.

### Confirmação na árvore final

A rodada de confirmação repetiu apenas `one` e `99%`, três vezes,
com os caches descartáveis das mesmas extrações. Os digests dos nove
módulos coincidem com o núcleo entregue. O DigitalHub usou offscreen
por software. A Holter foi medida em CPU com renderer substituído.

| Fonte | Atribuir a um elemento ms | Atribuir a 99% ms | Remover 99% ms |
| --- | ---: | ---: | ---: |
| DigitalHub | 6,27 | 7,21 | 1,08 |
| Holter Tower | 44,93 | 250,68 | 96,62 |

[DigitalHub bruto](consolidation-confirmed-digital.json) e
[Holter bruta](consolidation-confirmed-holter.json). As colunas medem
o setter completo e excluem o quadro. Para repetir, use o runner
acima com `--cases one 99%` e, se já tiver a tessellation, passe o
arquivo correspondente com `--cache`.

Em um teste adicional com dois triângulos nativos e `NDCCamera`,
o picking em offscreen retornou a primeira fonte antes da ocultação,
nenhum hit no mesmo pixel durante a ocultação e a fonte original
depois de remover a declaração. O segundo triângulo permaneceu
selecionável. Nenhuma medição usa apresentação em janela.
