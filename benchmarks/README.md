# Comparação dos importadores IFC

A comparação usa o mesmo caminho de `Scene`, herança, resolução gráfica
e reconciliação nos três casos. Os importadores diferem na partição
inicial dos triângulos. A parte renderizada deriva os seus próprios
agrupamentos conforme as atribuições de materiais.

## Reprodução

Execute da raiz do projeto após preparar o ambiente Poetry. Os IFCs
abaixo são arquivos locais e o caminho pode ser ajustado. Os resultados
são gravados a cada caso concluído.

```bash
export PYTHONDONTWRITEBYTECODE=1
files="$HOME/Documents/examples_ifc"

poetry run python -m benchmarks.pygfx_probe
poetry run python -m benchmarks.run "$files/FM_ARC_DigitalHub.ifc" \
  --output /tmp/digitalhub.json --materials 0 1 10 --size 200 \
  --frames 8 --warmup 2 --repeats 2 --edits --fractions 0 0.1 1
poetry run python -m benchmarks.run "$files/ISSUE_021_Mini Project.ifc" \
  --output /tmp/mini-scale.json --materials 1 10 100 1000 \
  --original-styles 100 --scenes 3 --cpu-only --repeats 2 --edits
poetry run python -m benchmarks.run "$files/ISSUE_021_Mini Project.ifc" \
  --output /tmp/mini-complete.json --materials 1 --phase complete \
  --size 160 --frames 6 --warmup 2 --repeats 1 --heterogeneous
poetry run python -m benchmarks.run \
  "$files/ISSUE_053_20181220Holter_Tower_10.ifczip" \
  --output /tmp/holter.json --materials 1 --repeats 1 --cpu-only --threads 4
poetry run python -m benchmarks.run "$files/FM_ARC_DigitalHub.ifc" \
  --output /tmp/digitalhub-heterogeneous.json --materials 3 --scenes 2 \
  --heterogeneous --size 160 --frames 6 --warmup 2 --repeats 1
poetry run python -m benchmarks.run "$files/ISSUE_021_Mini Project.ifc" \
  --output /tmp/mini-independent.json --layouts style \
  --materials 10 100 1000 --original-styles 100 --style-seed 221 \
  --cpu-only --repeats 1
for fit in optimized reference
do
  options=()
  if [ "$fit" = reference ]; then options+=(--reference-fit); fi
  poetry run python -m benchmarks.run "$files/ISSUE_021_Mini Project.ifc" \
    --output "/tmp/mini-fit-$fit.json" --layouts aggregate --materials 1000 \
    --original-styles 100 --scenes 3 --cpu-only --repeats 1 "${options[@]}"
done
```

`--materials 0` preserva a aparência IFC. Os demais valores aplicam
paletas controladas com quantidades exatas de instâncias de
`MeshPhongMaterial`, uma seleção de elementos para cada instância e
propriedades iguais dentro de cada cena. Em `--heterogeneous`, a paleta
alterna entre opaco, wireframe e semitransparente. Use pelo menos três
materiais para essa rodada e compare separadamente da paleta homogênea.

`--original-styles` substitui a partição visual de origem por uma
distribuição sintética por elemento. As cores dos estilos de origem
sintéticos são iguais e cada entrada tem um índice distinto. Por
padrão, a partição de origem e a paleta usam a mesma permutação. Uma
quantidade de materiais que divide o número de estilos preserva
as fronteiras das partições. Para estudar sobreposições de partições,
use `--style-seed` com valor diferente de `--seed`. Use
`--original-styles` com valores distintos e `--materials 1` para
isolar a quantidade de partições de origem. A distribuição sintética
exige ao menos um elemento por rótulo.

A fase padrão, `shared`, lê e tessela uma única vez. As organizações
recebem os mesmos arrays, em sequência, e os recursos são recriados
para cada caso. `--phase complete` repete leitura e extração por caso.
Organização e construção de geometrias são medidas juntas. A construção
e reconciliação de meshes são medidas juntas na chamada a
`Graphics.sync`. Os intervalos de `show()` e das atribuições incluem
trabalho externo a essa chamada. `first_offscreen_frame_ms` mede da
solicitação síncrona à entrega do bitmap, e `reshow_ms` mede a
reutilização das viewports abertas sem aguardar o bitmap.

A câmera percorre 360° em torno de limites comuns calculados dos
vértices extraídos. Há amostras de aquecimento seguidas por passos
uniformes. O tempo de quadro inclui desenho de todas as viewports
medidas e readback do bitmap. O FPS é a vazão dessa sequência offscreen.
Este protocolo não mede apresentação na janela, vsync ou tempo
isolado de GPU. A inicialização do primeiro caso pode incluir parte
do custo frio do dispositivo compartilhado. Para investigar esse
efeito, use um processo novo para cada par de layout/material e varie
a ordem das rodadas. P95/P99 com poucas amostras são descritivos.

`--cpu-only` mantém o caminho de composição e a reconciliação do
pygfx, com o renderer substituído. A medição registra RSS/HWM do
processo Linux, objetos Python distintos e `Buffer.nbytes` dos
buffers distintos, por identidade. RSS inclui bibliotecas e caches
naquele processo. Bytes de buffers e metadados contabilizam instâncias
e arrays referenciados. Nenhuma dessas medidas quantifica VRAM.
`meshes_per_scene` deve ser lido junto de `unique_buffers`.

O picking amostra pixels visíveis pela API real do renderer. Os tempos
de leitura e de resolução da proveniência são medidos separadamente.
A comparação com as tabelas extraídas verifica consistência do retorno
com a origem. O teste com triângulos de coordenadas conhecidas em
`pygfx_probe` fornece verificação independente de qual face foi
atingida. A amostragem de um frame não cobre toda a superfície do IFC.

## Inventário local

Os candidatos estão em `~/Documents/examples_ifc/`. A contagem
preliminar é de `IfcProduct` com `Representation`. Espaços, aberturas,
eixos e outros produtos podem levar a contagens diferentes após
tessellation. A coluna de estilos conta entidades `IfcSurfaceStyle`
declaradas, inclusive as que não chegam às faces.

| Arquivo | MB em disco | Schema | Produtos | Estilos | Característica |
| --- | ---: | --- | ---: | ---: | --- |
| C20-Institute-Var-2.ifc | 10,93 | IFC4 | 1.184 | 14 | Fachada, mobiliário e anotações |
| FM_ARC_DigitalHub.ifc | 14,32 | IFC4 | 1.017 | 39 | Paredes, portas, pilares, membros e proxies |
| ISSUE_021_Mini Project.ifc | 3,36 | IFC2X3 | 2.643 | 28 | Predomínio de vigas e acessórios |
| ISSUE_053_20181220Holter_Tower_10.ifczip | 30,81 | IFC4 | 61.201 | 46 | Torre com alta densidade de elementos estruturais |
| Viadotto Acerno.ifc | 33,05 | IFC4X3_ADD2 | 6.593 | 26 | Viaduto com 4.020 fixadores e alinhamentos |

O DigitalHub foi escolhido pela diversidade de componentes e estilos e
pela tessellation preliminar de cerca de 20 s com seiscentas a
oitocentas entidades trianguladas, conforme inclusão de espaços e
aberturas. O Mini complementa o caso porque permite 1.000 assignments
distintos por elemento, com tessellation preliminar de cerca de 14 s.
O Viadotto cai na faixa de tamanho pretendida, mas sua distribuição é
dominada por fixadores e o teste de tessellation emitiu diagnósticos
nativos repetidos. Esse teste foi interrompido. Foi mantida a Holter
para escala e nenhum IFC novo foi baixado.

## Verificações com pygfx

O [resultado bruto do ensaio](pygfx-probe.json) usa dois triângulos
separados que compartilham `positions`. A face local 0 de cada mesh
resolve respectivamente para a face original 1 e 0. O mesh de destaque
usa comparação de profundidade `<=`, renderiza depois e mantém
`depth_write` e `pick_write` desativados. Nesse plano coplanar o
destaque alterou 5.251 pixels e preservou o alvo de picking. Geometrias
arbitrárias, transparência e wireframe ainda exigem verificação de
profundidade e ordenação.

A troca in-place de cor do material compartilhado aparece no quadro
seguinte. A chamada a `scene.show()` solicita novo desenho. As duas
cenas do ensaio têm meshes próprios e compartilham a mesma geometria e
o mesmo material. Inspecionei também o mesmo dispositivo WebGPU e a
mesma instância de buffer de posições alocada pelo pygfx depois de
desenhar em ambos os canvases. Isso vale para o adaptador de teste e
independe de uma estimativa de VRAM. Um único mesh com
`color_mode="face"` apresentou
duas cores, sem alterar o material compartilhado que continuou amarelo.
Esta possibilidade do pygfx foi validada em material básico.
`scene.color` segue declarativo. Superposição cromática com textura,
transparência e materiais especializados permanece em estudo.

## DigitalHub: uma cena, estilos originais e 1 ou 10 materiais

[Resultados brutos](digitalhub-offscreen.json). Duas repetições por
combinação, oito quadros medidos após dois de aquecimento, canvas de
200 × 200. Fedora 45, Intel Core Ultra 7 155U. WGPU/Vulkan usou
llvmpipe CPU, Mesa 26.2.8 com LLVM 23.1.5. Python 3.15.2,
IfcOpenShell 0.9.0.post1, NumPy 2.5.5, pygfx 0.18.0, wgpu 0.33.0,
RenderCanvas 3.1.0. O JSON inclui versões, digests dos módulos e
amostras individuais.

Leitura de 0,52 s e extração de 22,20 s com duas threads. Resultaram
769 elementos, 348.479 vértices e 334.530 faces. Das 22 entradas
visuais aplicadas, algumas resolvem à mesma cor e opacidade.
226.236 faces não têm estilo. No [piloto](digitalhub-pilot.json), o
default de materiais do IfcOpenShell ainda estava ativo e introduziu
aparências de fallback extras. Os tempos do piloto também refletem a
versão anterior da resolução de regras e ficam fora da tabela.

| Layout | Material | Meshes | Buffers MB | Organização ms | Show ms | Quadro ms | Atribuir 10% ms | Remapear estilo ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | IFC | 15 | 16,39 | 9,5 | 700,0 | 123,7 | 61,6 | 54,5 |
| A | 1 | 1 | 12,38 | 3,0 | 61,9 | 120,3 | 58,7 | 46,6 |
| A | 10 | 10 | 16,39 | 3,1 | 417,9 | 121,3 | 77,6 | 76,9 |
| B | IFC | 23 | 12,38 | 98,3 | 60,5 | 123,5 | 54,7 | 5,7 |
| B | 1 | 23 | 12,38 | 101,6 | 58,9 | 122,9 | 51,7 | 5,5 |
| B | 10 | 154 | 16,39 | 97,2 | 382,5 | 131,4 | 77,6 | 49,3 |
| C | IFC | 769 | 12,38 | 211,5 | 328,1 | 158,2 | 56,0 | 23,0 |
| C | 1 | 769 | 12,38 | 191,5 | 306,9 | 160,3 | 58,0 | 24,7 |
| C | 10 | 769 | 12,38 | 199,6 | 344,4 | 155,0 | 80,9 | 83,7 |

Os tempos são medianas. O primeiro caso da matriz inclui a
inicialização fria do dispositivo no tempo de `show()`. Atribuições
síncronas incluem reconciliação gráfica e não incluem o desenho.
O tempo de quadro inclui readback. Em todos os casos, os metadados
por face de referência somam 5,35 MB, fora da coluna de buffers.
As atribuições sintéticas de 10 materiais foram feitas sobre
elementos, enquanto o remapeamento de estilo usa uma entidade
`IfcSurfaceStyle` existente.

- **A com material uniforme** tem menos objetos e menor custo de
  organização. A separação em dez materiais acrescenta um buffer de
  índices para cada grupo de faces e 4,01 MB no total. A comparação
  entre A/1 e A/10 mostra um aumento pequeno nos tempos de quadro e
  bem maior em `show()`. Na primeira repetição quente, o ajuste
  inicial e outra coordenação externa ao renderer e à reconciliação
  somam aproximadamente 307 ms em A/10. A repetição dos limites do
  buffer de posições entre partições é uma hipótese verificável.
- **B para aparência original e remapeamento de estilos** manteve
  23 meshes mesmo com material único, pois as partições de origem
  continuam independentes. Com estilo remapeado, os buffers
  permaneceram reutilizáveis quando a divisão de faces não mudou. A
  atribuição em cerca de 5–6 ms em B/IFC e B/1 foi substancialmente
  mais barata que a resolução integral de A, que pode reconstruir
  partições. Em B/10 a partição por elemento resolveu interseções
  com os grupos de origem e produziu 154 meshes.
- **C para regiões elementares** preservou diretamente as partições
  dos 769 elementos neste IFC. O total de bytes dos buffers na
  representação uniforme foi igual ao de A. Eram 2.307 instâncias
  de buffer em C, contra três em A/1. Isso implica mais recursos e
  objetos para gerir. A versão medida teve quadros cerca de 30% mais
  lentos que A ou B em llvmpipe, sem mudança no total de faces.
- **Picking** recuperou amostras válidas em todos os casos. As
  medianas por combinação ficaram entre 0,31 e 0,44 ms no readback
  do pixel e entre 0,011 e 0,021 ms na resolução da proveniência.
  A mesma rotina usou faces locais e originais em A, B e C. Os
  resultados medem o caminho após desenhar um quadro e excluem o
  tempo até a conclusão de uma atualização gráfica.

## Mini Project: 100 estilos sintéticos, três cenas

[Resultados brutos](mini-material-scale.json). 2.636 elementos,
319.638 vértices e 241.016 faces. O arquivo real tem 28 estilos
aplicados. Leitura de 0,10 s e tessellation de 13,12 s com duas
threads. Esta rodada substitui a partição original por 100 grupos
sintéticos e atribui 1, 10, 100 ou 1.000 materiais por cena. São
duas repetições. As partições e os materiais usam a mesma
permutação de elementos. Para B, os casos até 100 materiais
preservam fronteiras de origem. A partir de 1.000, cada partição
pode se dividir em dez. O DigitalHub testa a aplicação dos materiais
sobre partições IFC que não seguem essa distribuição.

| Layout | Materiais/cena | Meshes em 3 cenas | Buffers distintos | Buffers MB | Show ms | Sync ms | Atribuir 10% ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 3 | 3 | 10,56 | 116,3 | 32,5 | 29,8 |
| A | 10 | 30 | 33 | 19,24 | 449,3 | 114,6 | 43,1 |
| A | 100 | 300 | 303 | 19,24 | 3.425,2 | 154,8 | 55,8 |
| A | 1.000 | 3.000 | 3.003 | 19,24 | 36.307,1 | 594,2 | 150,9 |
| B | 1 | 300 | 300 | 10,56 | 232,8 | 100,1 | 81,2 |
| B | 10 | 300 | 300 | 10,56 | 303,1 | 199,8 | 61,0 |
| B | 100 | 300 | 300 | 10,56 | 162,8 | 108,0 | 59,5 |
| B | 1.000 | 3.000 | 3.300 | 19,24 | 1.010,1 | 543,7 | 172,1 |
| C | 1 | 7.908 | 7.908 | 10,56 | 1.644,4 | 1.177,8 | 59,8 |
| C | 10 | 7.908 | 7.908 | 10,56 | 1.907,1 | 1.447,4 | 100,5 |
| C | 100 | 7.908 | 7.908 | 10,56 | 1.849,9 | 1.336,4 | 94,5 |
| C | 1.000 | 7.908 | 7.908 | 10,56 | 2.659,8 | 2.031,4 | 92,5 |

No caso uniforme, as três cenas compartilham integralmente os buffers
dentro de cada layout e mantêm meshes distintos. A partir de dez
materiais, A adiciona índices por partição e por cena. O total de
bytes dos índices adicionados fica estável ao crescer a quantidade
de grupos porque todos continuam cobrindo a mesma quantidade de faces
em cada cena. A contagem de objetos cresce. A e B continuam
compartilhando posições e normais nas partições derivadas.

O tempo de abertura em A/1.000 é muito superior ao tempo de
reconciliação e ao de edição após a abertura. Ao calcular o
enquadramento, a versão instalada do pygfx calcula a caixa de cada
WorldObject a partir do buffer inteiro de posições, mesmo quando
vários meshes usam o mesmo buffer compartilhado. Esse percurso é
compatível com o crescimento observado. Estes tempos incluem apenas
CPU e alocação de objetos pygfx. A coleta grava RSS/HWM, mas não usa
processos novos a cada caso. Compare as contagens e bytes diretamente.
Diferenças de RSS no processo são indícios e incluem memória retida
pelos alocadores e caches.

## Mini Project: uma extração por caso

[Resultados brutos](mini-complete.json). Uma cena e um material
uniforme, canvas 160 × 160. Cada caso abriu e extraiu a mesma fonte
separadamente. Uma repetição por layout, dois quadros de aquecimento
e seis medidos. O primeiro caso inclui inicialização fria do
dispositivo. A amostra é ilustrativa.

| Layout | Leitura s | Tessellation s | Organização ms | Fit ms | 1º bitmap ms | Quadro mediano ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 0,116 | 13,33 | 11,21 | 12,15 | 1.047,53 | 70,81 |
| B | 0,115 | 13,46 | 70,68 | 25,87 | 383,89 | 79,78 |
| C | 0,121 | 12,57 | 357,34 | 133,67 | 3.040,64 | 189,81 |

Os tempos de extração se sobrepõem e continuam dominantes no custo
completo de uma abertura. Para uma navegação e para a entrega do
primeiro quadro após extração, o custo de construir e apresentar os
2.636 meshes em C é visível. Essa diferença vale para o backend
software medido e nesta escala.

## Holter Tower: escala em CPU, uma cena branca

[Resultados brutos](holter-scale.json). Leitura de 5,92 s e extração
de 74,43 s com quatro threads. A configuração atual, com welding
desativado, produziu 60.296 elementos, 4.236.382 vértices e 2.580.410
faces. Há 43 entradas de estilo e 17.668 faces sem estilo.
A diferença para a antiga contagem de vértices é compatível com a
mudança de tessellation. São execuções com condições diferentes.

| Layout | Geometrias/meshes | Buffers | Organização ms | Show ms | Fit ms | RSS após abertura GiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 3 | 158 | 390 | 214 | 2,08 |
| B | 44 | 132 | 752 | 246 | 195 | 2,03 |
| C | 60.296 | 180.888 | 7.225 | 16.882 | 3.112 | 3,14 |

Os três casos mantiveram 132,64 MB de buffers para posições, normais
e índices, mais 41,29 MB de metadados da extração por face. A mesma
quantidade de dados se divide em muito mais objetos no C, situação
em que a diferença de custo de organização, alocação, caixa e memória
é relevante mesmo antes de apresentar um quadro. Os RSS são do
processo e incluem o arquivo IFC aberto, a extração em memória e
caches. São uma amostra por configuração. Esta rodada exclui
renderização, picking e consumo de VRAM.

## Duas cenas com material opaco, wireframe e transparente

[Resultados brutos](digitalhub-heterogeneous.json). O DigitalHub foi
apresentado em duas cenas com a mesma composição, paletas com três
materiais por cena e divisão por elemento. Cada caso mediu seis
posições orbitais após aquecer duas, em 160 × 160. Os resultados são
tempos para desenhar e ler o par de bitmaps.

| Layout | Meshes no par | Quadro mediano ms | P95 ms | Mapa derivado de faces MB | Pixels com picking |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 6 | 181,5 | 192,9 | 5,35 | 20 |
| B | 122 | 174,3 | 184,8 | 5,35 | 20 |
| C | 1.538 | 236,2 | 249,0 | 0,00 | 20 |

O tamanho do mapa inclui o armazenamento NumPy retido pelas vistas
de faces usadas no picking. A contagem desduplica o array-base das
vistas e é registrada à parte dos buffers e metadados originais.
Em C, cada elemento recebeu um material uniforme nesse cenário e
dispensou divisão de faces. A e B reutilizam os buffers de vértices
e carregam os índices das partições e seus mapas para a geometria de
referência.

A e B ficaram próximos nesta amostra. Diferenças de ordenação de
grupos, cobertura de pixels e a passagem transparente podem
influenciar a comparação. Os pixels recuperados validam a
consistência de proveniência no quadro que foi renderizado. Eles
não estabelecem uma regra geral para selecionar atrás de
transparências ou em regiões vazias de um wireframe.

## Enquadramento de 1.000 partições no Mini Project

[Referência pygfx](mini-fit-reference.json) e
[fit deduplicado](mini-fit-optimized.json). Mesmo código do núcleo,
mesmos dados, um processo novo e uma repetição para cada caso. O
único caminho trocado no benchmark usa `camera.show_object(group)`
na referência e `Viewport.fit()` com uma caixa calculada por
buffer de posições no segundo caso.

| Fit em A, 1.000 materiais e 3 cenas | Show total ms | Fit somado ms |
| --- | ---: | ---: |
| Referência por mesh | 38.115,2 | 37.468,1 |
| Caixa única por buffer | 648,3 | 39,0 |

A primeira câmera teve posição, largura e altura idênticas nos dois
casos. Cada processo criou 3.000 meshes, 19,24 MB de buffers e 5,78 MB
de mapas de faces derivados. O ganho vem da eliminação da repetição
da mesma caixa, dentro do caminho de abertura. A alteração é válida
para os meshes com transformações identidade que a Rebimboca usa no
enquadramento inicial. Transformações diferentes entre partições
exigiriam levar também a transformação em conta. Os tempos das
matrizes DigitalHub homogênea, Mini material e Holter foram coletados
antes dessa correção e preservam a linha de base.

## Partições independentes e custo de fragmentação

[Resultados brutos](mini-independent-partitions.json). Um cenário
complementar do layout B usou sementes 221 e 3.781 para criar,
respectivamente, os 100 estilos de origem e a paleta efetiva.
Uma cena, uma repetição em CPU. Os materiais continuaram com
propriedades idênticas dentro da cena.

| Materiais | Meshes em B, partições alinhadas | Meshes em B, partições independentes | Show independente ms |
| ---: | ---: | ---: | ---: |
| 10 | 100 | 941 | 366 |
| 100 | 100 | 2.341 | 429 |
| 1.000 | 1.000 | 2.623 | 513 |

A contagem por cena no cenário alinhado vem da rodada de três cenas.
Os tempos não são diretamente comparáveis, pois esta rodada também
usa o fit revisado. O número de interseções não vazias entre a
partição original e a paleta explica a multiplicação de meshes em B.
A quantidade de estilos ou materiais, tomada isoladamente, deixa
essa diferença invisível.

## Interpretação arquitetural

O contrato de tupla ordenada de `gfx.Geometry` mais metadados por face
foi suficiente para usar os três layouts com o mesmo caminho de
resolução da Scene. O cache do processo guarda geometrias convertidas
por fonte e função conversora. A troca puramente visual reutiliza os
dados tessellados. A função de conversão do benchmark é selecionada
explicitamente no registro privado, com um escopo por caso. A escolha
pública do layout ainda demanda uma API de configuração.

Para uma atualização futura do IFC, os três caminhos precisam
tesselar os dados alterados, substituir a coleção em cache e
reconciliar todas as cenas abertas que dependam daquela fonte. Em A,
a geometria de referência e os grupos de faces que a referenciam
precisam ser atualizados juntos. B tem partições que podem mudar
quando o IFC troca de estilo. C permite identificar elementos
individuais, mas ainda precisaria de uma política de invalidação para
alterações indiretas, como uma abertura que afeta a tessellation da
parede ou um posicionamento herdado. A implementação atual não
mede nem oferece atualização incremental.

O gargalo de enquadramento observado em A justificou calcular
uma caixa por buffer de posições. A comparação isolada confirmou a
melhora sem alterar a câmera. A resolução uniforme ainda merece uma
sondagem separada para quantificar quanto custa percorrer dados de
estilo quando toda a fonte recebe a mesma aparência. Medições em GPU
física devem confirmar quanto pesa a gestão de objetos de C quando o
equilíbrio de rasterização e transferência for outro.

A é adequada para representação uniforme de edifícios inteiros e
para paletas que reorganizam regiões sem respeitar partições IFC.
B é adequada para manter a aparência original quando a operação
frequente é remapear estilos inteiros. C torna cada elemento
diretamente endereçável, com custo de muitos objetos nativos e
apresentação mais demorada nas escalas medidas. A infraestrutura
compartilhada permite continuar essa comparação sem condicionar a
Scene ao formato de partição. Falta verificar apresentação em uma
janela real, VRAM e atualizações integrais de IFC modificado em
condições comparáveis.
