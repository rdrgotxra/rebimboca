# Troca de materiais e estabilidade das geometrias

## Convergência em `experiment/geometry-store`

**A vista compartilha os triângulos e a apresentação pede o preparo.**
Na quadra de 388 produtos, criar a vista levou cerca de 5 ms. Ainda
é preciso aguardar o primeiro quadro. A reabertura conservou a vantagem
de reutilizar a geometria. Manteria `BySurface` como padrão pela
estabilidade dos lotes. Os tempos de troca foram próximos demais para
escolher o agrupamento pela velocidade.

| Estratégia | Criar vista | Abrir e desenhar | Trocar e desenhar | Selecionar | Reabrir | Geometrias preservadas |
|---|---:|---:|---:|---:|---:|---:|
| BySurface | 4,9 ms | 1685,6 ms | 17,0 ms | 20,1 ms | 28,7 ms | 6 de 6 |
| Batched | 5,2 ms | 1739,3 ms | 17,5 ms | 19,2 ms | 26,8 ms | 0 de 1 |

A troca alterna `material=white` e `material=palette.get`. Com
`BySurface` há seis malhas nas duas situações. Com `Batched` há uma
e depois seis. Os dois agrupamentos separam as partes quando os
materiais efetivos divergem. Um overlay local pode dividir um lote,
inclusive se os elementos tiverem a mesma superfície IFC. A geometria
dos demais lotes permanece. Os testes incluem um produto com duas
superfícies e dois produtos com uma superfície em comum.

No ensaio de ciclo de vida com `Batched`, houve duas triangulações.
A primeira levou 679 ms. A segunda vista abriu em 20 ms e a reabertura
levou outros 20 ms. Ambas mostraram os mesmos pixels da primeira.
Duas chamadas a `render()` também reutilizaram os triângulos.
`bim.update(model)` com as vistas fechadas levou 6 ms. A triangulação
seguinte ocorreu ao reapresentar a vista e levou 664 ms.

O acervo retém apenas os arrays das partes. As malhas agrupadas ainda
têm seus próprios buffers. A comparação não mede o pico de memória.
As variantes de materiais do usuário são reutilizadas dentro de cada
atualização. Recriá-las na atualização seguinte evita mostrar cópias
obsoletas de objetos mutáveis. Isso pode pesar em modelos com muitas
superfícies. A quadra tem só seis.

### Como reproduzir

Com o arquivo da quadra já disponível, execute no PowerShell.

```powershell
foreach ($layout in "BySurface", "Batched", "Batched", "BySurface") {
    poetry run python benchmarks/materials.py $file $layout
}
poetry run python benchmarks/lifetime.py --file $file
```

[Dados brutos](benchmarks/convergence.jsonl) em ordem de execução.
Windows, Intel(R) Graphics, Python 3.15.0, pygfx 0.18.0 e IfcOpenShell
0.9.0.post1. Os tempos excluem a leitura do arquivo e incluem leitura
de pixels nas apresentações fora da tela. Medianas por estratégia de
20 trocas, 10 seleções e duas observações das demais etapas. O ensaio
de ciclo de vida foi executado uma vez. As medições históricas abaixo
foram feitas em outra sessão. Evite atribuir diferenças de tempo
entre sessões exclusivamente à arquitetura.

## Histórico das branches anteriores

O restante descreve `view-geometry` em `a8a8308` e `ifc-comparison`
em `67f28fc`. Para repetir os ensaios com `Individual` e a antiga
propriedade `materials`, use os scripts das respectivas revisões.

**Manteria BySurface como padrão quando a prioridade é preservar a
geometria.** Na quadra, trocar o material uniforme por uma paleta
preservou as seis geometrias. Batched substituiu sua geometria
única por seis novas. Os tempos de troca de BySurface e Batched mudaram
de ordem entre arquiteturas. Não há vencedor geral em velocidade.

## Duas decisões independentes

Em `experiment/view-geometry` a View sustenta os triângulos.
Em `experiment/ifc-comparison` esse papel cabe à Viewport.
O agrupamento das malhas é uma segunda
decisão, comum às duas arquiteturas. Comparei as seis combinações.

| Estratégia | Unidade de agrupamento | Malhas com material único | Com paleta | Geometrias preservadas na troca |
|---|---|---:|---:|---:|
| Individual | Produto e superfície | 388 | 388 | 388 |
| Batched | Material gráfico efetivo | 1 | 6 | 0 |
| BySurface | Superfície IFC e efeitos locais | 6 | 6 | 6 |

Cada linha teve as mesmas contagens nas duas arquiteturas. Uma paleta
uniforme pode usar a mesma instância gráfica em várias malhas. Em
Batched, instâncias pygfx distintas com parâmetros iguais continuam
distintas. Em BySurface, dois produtos com a mesma superfície podem
separar-se quando um deles recebe cor, opacidade ou seleção individual.
Essas operações, assim como exclusões e edições do IFC, ainda podem
reconstruir grupos. A estabilidade se refere à troca da paleta sozinha.

## Ensaio offscreen com a quadra

Tempos em milissegundos, com o arquivo já aberto. A coluna CPU mede
a atribuição até a reconciliação da cena. A coluna quadro inclui essa
atribuição, desenho e leitura dos pixels. A seleção é programática.
A coluna de criação até o quadro combina as duas primeiras etapas.
O IFC da quadra tem 388 produtos. Rodei o benchmark diretamente nas
duas árvores locais e verifiquei o proprietário em cada processo.
Passaram 113 testes em `view-geometry` e 108 em `ifc-comparison`.

| Dono | Estratégia | Criar View | Abrir e desenhar | Criação até quadro | Troca CPU | Troca até quadro | Selecionar | Reabrir |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| View | Individual | 771,9 | 1758,7 | 2530,6 | 16,5 | 414,3 | 17,4 | 637,0 |
| View | Batched | 922,1 | 1825,2 | 2747,3 | 12,0 | 29,1 | 18,5 | 55,7 |
| View | BySurface | 844,2 | 1670,3 | 2514,5 | 9,1 | 27,6 | 17,2 | 40,6 |
| Viewport | Individual | 6,1 | 2533,9 | 2540,0 | 18,0 | 449,1 | 18,6 | 1395,0 |
| Viewport | Batched | 5,4 | 3117,1 | 3122,5 | 13,5 | 33,0 | 19,0 | 838,0 |
| Viewport | BySurface | 7,5 | 3527,5 | 3534,9 | 16,2 | 45,5 | 26,6 | 1008,4 |

A View antecipa o custo da tesselação e conserva os arrays ao fechar a
janela. Isso explica a vantagem na reabertura. A troca de materiais com
a janela aberta depende sobretudo de como as malhas foram agrupadas.
O custo de trocar materiais em 388 objetos foi alto mesmo preservando
suas geometrias. Um modelo com centenas de superfícies distintas pode
reduzir a vantagem dos agrupamentos observada aqui.

Usei Python 3.15.0, IfcOpenShell 0.9.0.post1, pygfx 0.18.0 e Intel(R)
Graphics no Windows. Foram 12 processos em ordem direta e inversa, dois
por combinação. Cada processo aplicou uma paleta Phong de aquecimento,
alternou dez vezes entre branco e paleta, selecionou cinco vezes um
produto e reabriu a apresentação. Medianas de 20 trocas, 10 seleções e
duas observações para as demais etapas. Diferenças pequenas são
inconclusivas. Não medi VRAM, interação manual ou memória total.
[Dados brutos](benchmarks/materials.jsonl) e [roteiro](benchmarks/materials.py).

## Implementação e limites

- O importador traduz os índices locais dos triângulos em entidades
  `IfcSurfaceStyle`. Sem superfície identificável usa um grupo de
  reserva. A tradução inicial lê `SurfaceColour` e `Transparency`.
  Não interpreta texturas, camadas de `IfcMaterial` ou refração.
- Um produto de uma superfície reutiliza seus arrays. Se houver várias,
  guardamos também subconjuntos compactos, com índices locais. Isso
  aumenta a memória para esses produtos. A quadra tem uma superfície por
  elemento. Um IFC sintético com duas partes cobre o caso múltiplo nos
  testes, inclusive a seleção e a reunião das faces em um único material.
- Os layouts preservam a identidade de cada parte e o clique devolve o
  produto. Um mapa parcial recupera o IFC para as demais entradas. A
  ausência de declaração recupera a linhagem do Style.
- O pygfx 0.18 não oferece cópia independente genérica de materiais.
  Para habilitar picking e aplicar efeitos locais sem alterar a declaração,
  a apresentação recria variantes pelos parâmetros públicos disponíveis
  no construtor. Testei Phong, Standard e Physical. Shaders com parâmetros
  obrigatórios não recuperáveis, recursos especiais ou atributos ausentes
  precisam de validação própria. Octarine não foi testado.
- Guarde o arquivo de origem durante o uso das entidades. Em um ensaio
  com duas aberturas e IDs iguais, descartar a referência Python ao
  primeiro arquivo antes de montar a vista prejudicou a busca pela
  entidade. Com ambos os arquivos vivos, os mapeamentos ficaram isolados.

## Reprodução

Em cada árvore de trabalho, execute na raiz com o ambiente Poetry ativo.
O caminho explícito em `PYTHONPATH` garante que o Python use a implementação
daquela pasta mesmo se o ambiente tiver sido instalado na outra.
O roteiro pressupõe um IFC com superfícies visíveis que mudem de cor ao
aplicar a paleta de teste. O arquivo da quadra não faz parte do repositório.

```powershell
$file = "caminho/quadra.ifc"
$old = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$PWD\src"
    python -B -c "import rebimboca; print(rebimboca.__file__)"
    python -B -m pytest -q -p no:cacheprovider
    foreach ($layout in "BySurface","Batched","Individual") {
        python -B benchmarks/materials.py $file $layout
    }
} finally {
    $env:PYTHONPATH = $old
}
```

Para repetir a matriz, alterne as duas árvores a cada estratégia e
repita em ordem inversa. O campo `owner` deve ser `view` em
`experiment/view-geometry` e `viewport` em `experiment/ifc-comparison`.
As duas árvores contêm a implementação completa e os mesmos testes
de materiais. Cada uma também verifica seu próprio ciclo de vida.
