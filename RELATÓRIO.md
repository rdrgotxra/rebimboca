# Quando o Rebimboca deve preparar a geometria IFC?

**Eu manteria o preparo síncrono na View para o uso interativo.**
O ganho mais previsível aparece quando se fecha a última apresentação e
se volta a usar o mesmo arquivo. Quem só cria a vista para consultar
propriedades agora paga por uma triangulação que antes podia evitar.
A primeira imagem ainda depende tanto do IFC quanto do início do renderer.

Comparei `experiment/ifc-comparison` em `c34d139` com
`experiment/view-geometry`. As duas usam `Batched`, a variante B do
[ensaio anterior](RELATORIO.md). Um modelo com aparência uniforme vira
uma única malha. Um overlay pode dividir esse grupo. O acervo de CPU
continua guardando os triângulos por elemento para que cada vista possa
agrupá-los à sua maneira.

## O que mudou para quem usa o shell

```python
import ifcopenshell as ifc
import rebimboca as bim

arch = ifc.open(path)
plan = bim.View(source=arch)
plan.show()
plan.close()
section = bim.View(source=arch.by_type("IfcWall"))
section.show()
```

Na base, a planta procura triângulos nas outras apresentações abertas.
Quando a planta fecha, o corte perde essa oportunidade. Na nova versão,
a criação da planta aguarda o preparo de `source`. O corte aproveita os
dados mesmo com a planta fechada. Cada janela continua criando a própria
cena, câmera, materiais e malhas.

- Atribuir um arquivo prepara seus produtos elegíveis. Atribuir elementos
  avulsos pede apenas o que falta. O arquivo de origem distingue STEP IDs
  iguais. Duas aberturas independentes do mesmo caminho são independentes.
- A unidade de preparo é a fonte inteira. Elementos em `exclude` também
  custam tempo e memória, mas permanecem fora da representação. Uma
  seleção pequena em `source` evita preparar o resto do arquivo.
- Não há tarefa pendente depois de atribuir `source`. O iterador IFC
  conserva suas duas threads internas da base. A chamada Python espera
  o resultado. Uma falha de tesselação pode aparecer já na atribuição,
  que preserva a fonte anterior. Uma falha de desenho continua separada.
- `bim.update(arch)` refaz a união solicitada desse arquivo, até com todas
  as vistas fechadas. Seleções explícitas continuam congeladas. Vistas
  vinculadas ao arquivo reencontram os produtos. Uma entidade sem
  triângulos fica registrada como tal até a atualização.

## Medições

Usei o [mesmo roteiro](benchmarks/lifetime.py) em processos separados,
em ordem A/B, B/A e A/B. A é a base e B é a nova branch. O [registro
bruto](benchmarks/lifetime.jsonl) inclui os tempos, a contagem das chamadas
ao triangulador e os primeiros 16 caracteres do SHA-256 de cada quadro.
O IFC sintético tem 400 paredes com a mesma representação e posições
distintas. Foi gerado em memória, antes da medição.

| Operação | Base (ms) | Nova (ms) |
|---|---:|---:|
| Criar a vista com o arquivo | 6,75 | 435,82 |
| Primeiro `show()` e leitura dos pixels | 1.832,35 | 1.249,11 |
| **Da criação ao primeiro quadro** | **1.837,52** | **1.684,93** |
| Atribuir a fonte à segunda vista | 6,13 | 7,51 |
| Abrir a segunda com a primeira aberta | 31,68 | 20,60 |
| Aplicar `ghost` a 10% e desenhar | 18,18 | 13,70 |
| **Reabrir após fechar ambas** | **533,57** | **18,23** |
| Primeiro `render()` sem janela | 589,53 | 49,92 |
| Segundo `render()` sem janela | 562,65 | 19,97 |
| `update()` com ambas fechadas | 4,84 | 469,85 |
| Abrir após atualizar | 531,90 | 21,21 |
| Atualizar e abrir, juntos | 535,89 | 497,09 |
| **Soma das operações cronometradas** | **4.343,99** | **2.388,63** |

Cada linha é a mediana de três execuções. Para as linhas combinadas
somei as etapas de cada execução antes de tomar a mediana. O total
exclui a geração do arquivo, os imports, os fechamentos e a remoção do
overlay. A primeira apresentação inclui a inicialização do renderer.
As janelas foram simuladas por canvases offscreen de 720 × 540, com
desenho real e leitura de pixels. `render()` usou 800 × 600.

A base chamou o triangulador cinco vezes em cada execução. A branch
chamou duas, na criação e na atualização. A segunda vista simultânea
já reutilizava os dados na base. O ganho de cerca de 29 vezes na
reabertura vem de eliminar a tesselação repetida. Há bastante ruído
na primeira imagem, de 1,55 a 4,14 s na base e 1,35 a 1,76 s na branch.
Três pares não sustentam uma promessa de aceleração da primeira imagem.

Também usei um IFC estrutural local, com 388 produtos. Uma execução
por versão, sem publicar o arquivo ou imagens. A criação e o primeiro
quadro juntos levaram 1.729,96 ms na base e 1.687,19 ms na branch.
A reabertura passou de 670,34 para 14,87 ms. O segundo `render()`
passou de 654,35 para 16,65 ms. A contagem de tesselações foi a mesma
do ensaio sintético, cinco contra duas.

### O custo de manter os dados

Somei apenas `nbytes` de posições e índices do acervo sintético.
Com uma vista completa e outra de uma parede havia 172.800 bytes.
Destruir a vista completa e executar o coletor manteve os 172.800 bytes.
Depois de `bim.update(model)`, restaram 432 bytes. Destruir a última
vista liberou o acervo mesmo com o arquivo IFC ainda aberto.

Essa é a principal desvantagem da política por arquivo. Uma vista
pequena pode reter os dados de um prédio inteiro. A medição exclui
dicionários, entidades, arrays concatenados de `Batched`, GPU e o pico
temporário ao preparar o substituto. Não mede o consumo total do processo.

### Paridade e limites

Os hashes dos quadros opacos coincidiram nos dois modelos, inclusive
nas duas chamadas de `render()`. O overlay transparente produziu
diferenças reproduzíveis. Comparei os arrays RGBA em memória, em duas
execuções adicionais por versão e por modelo.

| Quadro com transparência | Pixels diferentes em 388.800 | Maior diferença por canal (0–255) |
|---|---:|---:|
| 400 paredes | 482 | 23 |
| IFC estrutural | 79 | 21 |

A ordem de montagem importa. A base volta a percorrer conjuntos de
elementos a cada sincronização. A branch conserva a ordem do índice
da vista. Variar só a ordem dos elementos mudou os pixels. As duas
versões aplicam o mesmo overlay e o mesmo agrupamento por aparência.
Não há equivalência pixel a pixel com transparência. Se isso passar a
ser requisito, eu definiria uma ordem de desenho em `_meshes.py` e
mediria o custo separadamente.

Ao deslocar uma parede 100 m, uma vista sem interação pendente voltou
a enquadrá-la. Em ambas as revisões, um clique imediatamente anterior
à edição pôde fazer o controller restaurar a câmera anterior no desenho
seguinte. Mantive o comportamento legado. Não houve teste manual em
janela desktop ou notebook.

## Leitura do código e modularidade

| Responsabilidade | Base | Branch |
|---|---|---|
| Localizar dados já extraídos | `Viewport._sync` consulta outras apresentações | `_geometry` consulta um registro por arquivo |
| Sustentar os arrays | Apresentações abertas | Vistas com elementos do arquivo |
| Determinar a aparência | View e Viewport | Igual |
| Agrupar faces e identificar cliques | `_meshes.Batched` | Igual |
| Invalidar uma edição | Cada viewport descarta sua parte | Um acervo substituto para todas as vistas interessadas |

**A parte mais clara ficou em [Viewport](src/rebimboca/_viewport.py).**
A sincronização percorre as formas disponíveis, aplica o filtro da vista
e entrega as aparências ao layout. A lista de apresentações abertas
ainda sustenta janelas anônimas. A busca de geometria saiu desse caminho.
O renderer deixou de importar o adaptador IFC.

**A complexidade migrou para [Geometry](src/rebimboca/_geometry.py)
e [View](src/rebimboca/_view.py).** O registro usa `WeakValueDictionary`.
Cada vista guarda referências fortes aos acervos relevantes e seu
próprio índice de elementos. A cópia é rasa. Isso evita que ampliar uma
vista inclua produtos na vizinha. O registro não cria um universo global
de elementos e uma vista vazia continua vazia.

Na atualização, `ChainMap` permite consultar o novo acervo em conjunto
com os demais antes de publicá-lo. O custo é sustentar temporariamente
duas versões. Se a tesselação ou o segundo índice falhar, as vistas e o
registro continuam apontando para a versão anterior. Essa garantia
abrange a preparação. O arquivo IFC em memória já foi editado pelo
usuário e uma falha posterior no renderer não desfaz a edição.

### Onde ainda há trabalho de simplificação

1. `_Source` precisa preservar a diferença entre um arquivo e a lista
   de seus produtos. A composição da união aparece na atribuição e em
   `update()`. Se as regras crescerem, extrairia só essa operação.
   Atribuir `v.source = v.source` continua convertendo vínculos em uma
   seleção explícita, como na base.
2. A decisão de reenquadrar após invalidar todo o conteúdo ainda passa
   por `_view.py` e conhece `e.file`. Esse é o ponto que eu isolaria
   ao incorporar uma segunda origem geométrica.
3. O preparo agrupa por arquivo e o triangulador também sabe agrupar.
   Antes de remover essa sobreposição, verificaria os usos diretos do
   triangulador em testes e benchmarks. A aplicação de estilos ainda
   percorre toda a vista. Essa mudança não otimiza alterações unitárias.
4. Manteria a retenção por arquivo até medir o impacto em seleções
   pequenas de modelos grandes. Uma contagem por elemento ou política
   de descarte acrescentaria estados e testes de invalidação.

A API pública, os presets, a seleção compartilhada, as câmeras e os dois
layouts continuam disponíveis. Não introduzi uma sessão pública, tarefas
em segundo plano, materiais IFC ou suporte a novas entradas.

## Verificação e reprodução

Windows, Intel(R) Graphics, Python 3.15.0, IfcOpenShell 0.9.0.post1,
NumPy 2.5.5, pygfx 0.18.0 e RenderCanvas 3.1.0. A base passou em 98
testes e a branch em 104. A suíte inclui desenho offscreen, clique e
atualização em ambos os layouts. Os testes de acervo cobrem preparo
sem janela, fontes sobrepostas, ausência de triângulos, falhas e coleta.
Ruff aprovou lint e formatação. Usei os executáveis do ambiente Poetry.

Para repetir a comparação em PowerShell, execute da raiz da nova
branch com o ambiente do projeto ativo. O ZIP oferece o código da
base ao mesmo roteiro sem trocar a árvore de trabalho. A ordem das
linhas do JSONL segue o laço abaixo, com a coluna `version` acrescentada
para identificar cada processo.

```powershell
$archive = Join-Path $env:TEMP ("bim-" + [guid]::NewGuid() + ".zip")
git archive --format=zip --output=$archive c34d139 src
$paths = @{ baseline = "$archive\src"; view = "$PWD\src" }
$old = $env:PYTHONPATH
try {
    foreach ($v in "baseline","view","view","baseline","baseline","view") {
        $env:PYTHONPATH = $paths[$v]
        python -B benchmarks/lifetime.py
    }
} finally {
    $env:PYTHONPATH = $old
}
python -B -m pytest -q -p no:cacheprovider
ruff check .
ruff format --check .
```

O parâmetro opcional `--file caminho.ifc` substitui o modelo sintético.
O roteiro espera ao menos uma superfície e uma aparência inicial.
Os arquivos locais de trabalho permanecem fora do repositório.
