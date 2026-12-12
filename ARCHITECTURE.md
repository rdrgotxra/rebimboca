# Rebimboca por dentro

Este guia acompanha a implementação do ciclo de consolidação sobre
`904c4ed`. A pergunta central é como uma declaração Python se torna uma
representação que pode mudar sem destruir os dados de referência.

## 1. Três mapas do mesmo sistema

**Imports entre módulos.** As setas apontam de quem importa para quem é
importado. A marca `*` indica um import durante uma chamada.

```text
__main__ ─*→ __init__, _scene
__init__ ──→ _scene, _models
_scene   ──→ _descriptors, _models, _registry
         ─*→ _viewport ──→ _graphics ──→ _models
_models  ──→ _registry
         ─*→ _ifc_importer
```

IfcOpenShell abre arquivos e tessela IFC. NumPy organiza arrays. pygfx
é o modelo gráfico e fornece câmera, renderer e picking. RenderCanvas
adapta o backend escolhido. O import de `rebimboca` pode ocorrer sem
carregar os módulos de tessellation ou apresentação.

**Classes e instâncias.** Um descriptor é uma instância armazenada na
classe e reutilizada por todas as instâncias daquela classe.

```text
Setting ← DirectSetting           _SettingSource ← Style
        ← IndexedSetting                         ← Scene
                 ↓ leitura                            │
            _BoundMapping              aberta: Viewport → Graphics

DependencyLink = descriptor de vínculos em Scene
```

```text
child ──parent──→ base ──style──→ studio
  └──────────────style───────────→ studio
as setas para trás ficam em _dependents e são fracas
```

**Execução.** As setas abaixo descrevem chamadas e dados, não imports.

```text
Scene/Style ── camadas locais ─┐
                              ├──→ Graphics.sync ─→ Group e Meshes
IFC ─→ Geometry + metadados ──┘                            │
                                                    Viewport desenha
```

## 2. Inventário de módulos

| Módulo | Responsabilidade, entrada e estado | Limite |
| --- | --- | --- |
| [`__init__`](src/rebimboca/__init__.py#L9) | Fachada `bim`. `open` chama IfcOpenShell, registra a fonte em `_models` e devolve o próprio arquivo. Exporta Scene, Style e as duas visões de registro. | A composição e a tessellation ocorrem em outros pontos. |
| [`__main__`](src/rebimboca/__main__.py#L26) | `main` substitui o processo pelo console asyncio. No startup, oferece `bim` e um provedor do namespace para títulos automáticos. | O shell entrega o loop à aplicação hospedeira. |
| [`_registry`](src/rebimboca/_registry.py#L6) | `RegistryView` expõe iteração, tamanho e pertencimento por identidade. `_scene` e `_models` decidem qual coleção fraca fornecer. | A visão delega o armazenamento à coleção recebida. |
| [`_descriptors`](src/rebimboca/_descriptors.py#L25) | `Setting` valida e grava. `DirectSetting` lê o primeiro valor declarado. `IndexedSetting` expõe `_BoundMapping`. `DependencyLink` mantém as duas direções dos vínculos. Tipo, validação, default e `apply` ficam no descriptor. Valores locais ficam na instância. | As classes recebem owners com um protocolo Python; desconhecem IFC, viewport e semântica de faces. |
| [`_scene`](src/rebimboca/_scene.py#L90) | `_SettingSource` guarda declarações e propaga alterações. `Style` é uma fonte local. `Scene` ordena fontes, escolhe callbacks, registra composição e conserva câmera e viewport atual. Usa descriptors, modelos e visão de registro. | A camada gráfica decide como particionar índices. |
| [`_models`](src/rebimboca/_models.py#L89) | Valida as fontes, oferece o registro fraco `bim.models`, seleciona conversores e mantém a tupla convertida por identidade. `selection_rules` traduz as declarações em ranks e endereços. É chamado por `_scene` e `_graphics`. | O módulo traduz seletores sem resolver faces nem escolher materiais. |
| [`_ifc_importer`](src/rebimboca/_ifc_importer.py#L60) | `extract` produz arrays ordenados por STEP id; `organize` cria geometrias para agregado, estilo e elemento; `convert` combina os dois. É carregado na primeira conversão IFC. | Produz Geometry e metadados de origem; a representação decide os Meshes. |
| [`_graphics`](src/rebimboca/_graphics.py#L57) | `Graphics` possui o Group, meshes, regiões de picking, material padrão e materiais gerados para RGBA original. Usa NumPy, pygfx e `selection_rules`. Recebe camadas já ordenadas da viewport. | A hierarquia de cenas e a execução do loop pertencem a outras camadas. |
| [`_viewport`](src/rebimboca/_viewport.py#L12) | `Viewport` possui canvas, renderer, controlador, cena pygfx e um Graphics. Solicita frames, mantém título e fundo, enquadra e pede ao renderer os dados de picking. `_open_viewports` ancora janelas abertas. | A configuração declarada é propriedade de Scene e Style. |

Contagem física de linhas do núcleo, incluindo docstrings e linhas
em branco. Ela ajuda a localizar onde o ciclo adicionou trabalho.

| Módulo | Base `904c4ed` | Consolidação |
| --- | ---: | ---: |
| `__init__.py` | 18 | 18 |
| `__main__.py` | 35 | 35 |
| `_descriptors.py` | 333 | 349 |
| `_graphics.py` | 232 | 308 |
| `_ifc_importer.py` | 177 | 181 |
| `_models.py` | 143 | 141 |
| `_registry.py` | 27 | 27 |
| `_scene.py` | 299 | 333 |
| `_viewport.py` | 102 | 102 |

## 3. O que fica em memória

### Declarações, referências e objetos gráficos

| Estado | Estrutura | Duração e identidade |
| --- | --- | --- |
| Descoberta | `_scenes: WeakSet`, `_models: WeakValueDictionary[id, source]` | São registros vivos. Arquivos IFC iguais com proxies Python distintos têm entradas distintas. |
| Declaração | `_declared: dict[nome, valor]` | Um valor direto ou um `dict[chave, valor]` local. Cenas retêm suas fontes pela tupla de modelos e podem reter entidades e materiais pelas chaves e valores declarados. |
| Vínculos | `_dependencies: dict[nome, fonte]`, `_dependents: WeakSet` | Pai e estilo ficam vivos enquanto usados. Os dependentes podem morrer independentemente. A substituição do vínculo atualiza ambos os lados. |
| Referência | `_converted[id(source)] = (ref(source), converter, geometries)` | Uma entrada por proxy. A identidade do conversor condiciona o reaproveitamento. A entrada sai na coleta da fonte ou é substituída após reconversão bem-sucedida. O conteúdo IFC convertido usa números e arrays próprios. A Geometry nativa devolve a si mesma em uma tupla. |
| Resolução | Ranks, tabelas de candidatos, vetores de slots | Temporários de `Graphics.sync`. A representação mantém as faces selecionadas necessárias para picking. O endereçamento IFC usa ponteiro do arquivo + STEP id durante cada resolução. |
| Gráfico | `meshes[(id(source), ordinal, primeira_face, atributos)]` e `_regions[mesh]` | Um por viewport. O segundo índice guarda `(source, base, faces)`. Meshes derivados compartilham os buffers de vértices e têm índices próprios. |

`_models.get_geometries` verifica a referência fraca antes de retornar a
entrada. Isso protege contra reaproveitamento de `id()`. O ponteiro
nativo tem outro propósito: reconhecer que `wall.file` e `source` são
proxies do mesmo arquivo. Um STEP id sozinho é ambíguo entre arquivos.
Não há cache adicional de entidades nem invalidação automática por
edição do IFC. O snapshot pode ficar dessincronizado do arquivo vivo.

O cache de aparências originais de `Graphics` é por valor RGBA e dura a
viewport. Os materiais explícitos continuam a ser os objetos nativos
entregues pelo usuário. Duas atribuições podem referenciar o mesmo
objeto mutável. Seus meshes e sua propriedade de visibilidade continuam
independentes.

### Domínios geométricos

Use `V` para vértices, `F` para triângulos e `R` para intervalos
contíguos de elemento em uma geometria base. Os arrays abaixo são da
conversão IFC; geometrias fornecidas pelo usuário podem ter atributos
pygfx adicionais.

| Dado | Forma e tipo | Produção, consumo e substituição |
| --- | --- | --- |
| Posições | `(V, 3) float32` | `_triangles` lê posições IFC em float64 e converte para float32. `organize` cria a Geometry, que possui um Buffer. Shaders, fit e geometria derivada leem o buffer. |
| Normais | `(V, 3) float32` | Vêm da tessellation ou são calculadas dos triângulos. Têm o mesmo domínio de vértices e são compartilhadas na separação por faces. |
| Índices base | `(F, 3) uint32` | A extração desloca índices dos elementos ao concatenar posições. Por estilo e por elemento, `organize` compacta os vértices e remapeia os índices. Cada tripla endereça três vértices da própria base. |
| Elementos da extração | `(F,) int32` | `extract` alinha um STEP id por face para a organização e os experimentos. A Geometry persistente conserva a forma por intervalos abaixo. |
| Elementos da geometria | `(R,) int32` | `_make_geometry` grava um STEP id para cada sequência contígua, inclusive se uma fonte tiver partes em várias geometrias. A resolução busca as regras nesses IDs. |
| `face_offsets` | `(R+1,) intp` | `[a,b)` dá o intervalo de faces de cada elemento na base. Começa em zero, termina em `F`. `np.diff` retorna comprimentos; picking usa `searchsorted(..., side="right") - 1`. Uma Geometry vazia nem é criada. |
| `item_ids` | `(F,) int32` | ID do item de representação por face, zero em caso de ausência. A origem é a tessellation. O picking lê pela face da base. |
| `style_ids` e `styles` | `(F,) int32` e tupla | A primeira aponta para uma entrada da tabela de RGBA e identidade de IfcSurfaceStyle quando disponível; `-1` usa fallback gráfico. As geometrias convertidas juntas compartilham a mesma tabela de estilos. |
| `face_ids`, quando necessário | `(F,) uint32` | Permite voltar da face base à face da extração global. No agregado a ordem já é a de extração, então o índice é implícito. |
| Slots e ranks | `(F,) intp` quando expandidos | `_face_values` resolve estilos e intervalos por prioridade. `np.repeat` expande valores dos intervalos para faces; um valor uniforme pode dispensar vetor. Slots indexam materiais ou booleanos, conforme a chamada. |
| Faces e índices derivados | `(K,) intp`, `(K, 3) uint32` no IFC | `_groups` seleciona faces da base e ordena por slot de material. `_subset` copia só as triplas escolhidas e atributos no domínio de faces. Reconciliar troca ou descarta os índices quando a seleção muda. |

Os arrays de referência não mudam por causa de uma atribuição. Ao
reconverter uma fonte, as referências são substituídas em conjunto.
Proveniência é metadados CPU na Geometry base; posições, normais e
índices pertencem à representação gráfica. Texturas ou cores por
vértice que já existam numa Geometry derivada podem compartilhar os
buffers. Atributos de face precisam acompanhar a mesma seleção.

```text
Geometry base
faces                 0  1  2 | 3  4
element_ids             #125  | #126
face_offsets           [0,     3,    5]
style_ids             0  0  1 | 1  1
viewports              │
                       ├→ view A: faces [0,1,2,3,4]
                       └→ view B: faces [0,2]
                                   → índices próprios
                                   → posições/normais da base
```

## 4. Oito fluxos para acompanhar no depurador

Os exemplos a seguir supõem dois elementos. A parede `#125` tem três
faces, a cobertura `#126` tem duas. A tabela de estilos usa 0 e 1.

### A. Abertura e primeira representação

1. [`bim.open`](src/rebimboca/__init__.py#L9) abre IFC e registra a
   referência fraca. `Scene(arch)` grava a tupla local `(arch,)`
   por `DirectSetting`; o registro ainda não contém Geometry.
2. [`Scene.show`](src/rebimboca/_scene.py#L232) pede a composição
   efetiva e chama `_mesh_inputs`. Em `_models.get_geometries`,
   a primeira leitura do IFC não tem entrada. `extract` ordena as
   partes de tessellation; `organize` faz, por padrão, o agregado
   com cinco faces. O resultado é associado ao proxy.
3. `show` cria uma Viewport e chama `_sync_meshes` com as camadas
   de material e visibilidade. `Graphics.sync` resolve a aparência
   original, cria os meshes em um Group, e a primeira composição
   não vazia enquadra a câmera.
4. `Viewport.show` agenda `_draw` pelo canvas. O loop do host é
   que executa o quadro. `show` repetido reutiliza apresentação e
   solicita quadro mesmo após mutação direta de um material.

### B. Atribuição material

1. `scene.material[walls] = concrete` obtém um `_BoundMapping`.
   `_keys` normaliza a coleção; `__setitem__` valida o material
   uma vez e reinsere cada chave no final do mapa local. Para a
   parede resulta em `_declared["material"][wall] = concrete`.
2. [`_on_change`](src/rebimboca/_scene.py#L120) visita os dependentes
   uma vez e chama `_refresh("material", keys)`. A Scene aberta
   executa o `apply` de material, `_sync_appearance`, uma
   reconciliação integral do estado efetivo.
3. `_layers` entrega defaults, ancestrais e estilos antes da
   declaração mais próxima. `selection_rules` confirma o arquivo
   pelo ponteiro nativo; o endereço da parede é o STEP id 125.
   `_compile_rules` empacota IDs e ranks para busca NumPy.
4. `_face_values` acha o intervalo `[0,3)` e compara rank de
   elemento e rank de estilo. Se a parede ganhou `concrete` e a
   cobertura ficou com o estilo 1, `_groups` gera dois grupos.
   Ao mudar só a identidade do material com as mesmas faces e
   domínios de atributos, `Graphics.sync` reaproveita o mesh.

```text
validar → armazenar → notificar → ler todo o estado efetivo
                      └─ nome, chaves ou None ─→ apply(scene, changes)

regras → candidatos por estilo e intervalo → precedência por face
       → slots de material → agrupar faces → índices para Mesh
```

### C. Herança

`child = scene.derive()` cria uma Scene com vínculo forte para o
pai. O pai ganha uma referência reversa fraca. `child.models` é
herdado como tupla inteira. `child.material[walls] = glass` escreve
somente no filho; ao percorrer camadas, o valor do filho chega por
último para essa seleção. Pai e filho podem compartilhar a Geometry
e os buffers sem compartilhar mesh. O `glass` atribuído é passado
por referência.

### D. Alteração de Style compartilhado

`style.background = "gray"` grava no Style, percorre `_dependents`
e chama o callback de fundo em cada Scene aberta. O callback lê
`scene.background`, que pode continuar azul por uma declaração
local. `Viewport.set_background` compara a cor efetiva com a atual.
Trocar o vínculo `style` ou `parent` altera várias origens de uma
vez. `_refresh` percorre descriptors efetivos em ordem estável e
deduplica callbacks compartilhados pela identidade. A ordem entre
cenas em um WeakSet não é prometida. Um erro em uma Scene encerra
os callbacks restantes daquela Scene, é recolhido e a propagação
continua às outras. A abertura inicial resolve fundo, título e meshes
diretamente em `show()`; callbacks personalizados reagem a alterações
posteriores com a viewport aberta.

### E. Desatribuição

`del scene.material[walls]` remove apenas chaves locais presentes
e notifica com a tupla removida. O percurso gráfico é o mesmo de B;
agora a regra anterior do estilo, pai ou aparência original pode
ganhar. Não se guarda histórico de materiais substituídos. Se toda a
base voltar a usar um material, `_groups` permite utilizar a Geometry
base sem seus índices derivados.

### F. Visibilidade

`scene.visible[walls] = False` grava um booleano na camada local.
`Graphics._groups` resolve `visible` separadamente, com fallback
True. A cobertura mantém as faces 3 e 4; o mesh resultante compartilha
vértices da base e usa só os índices dessas faces. Os materiais
declarados da parede ficam no mapa. Se tudo estiver oculto o Group
fica sem meshes; `del scene.visible[walls]` pode restituir os da
parede. A ação preserva uma câmera já enquadrada. Se a vista começa
vazia, a primeira face visível ainda dispara o fit inicial. O fit explícito
interno usa as posições das faces restantes nas bases parcialmente
visíveis; numa vista vazia conserva a câmera. Não há método público
de reenquadramento neste ciclo.

```text
visible: [F,F,F,T,T] → faces [3,4]
material: [0,0,2,1,1]       ↓
                       grupo 1: [3,4] → Mesh
```

### G. Picking

Um clique ou outra origem de coordenadas fornece o pixel lógico
`(x,y)` a [`Scene.pick`](src/rebimboca/_scene.py#L278). A chamada
não instala um handler de seleção por conta própria. `Viewport.pick`
pede ao renderer o `world_object` e o `face_index` do último quadro.
Um material explícito precisa permitir `pick_write`. `Graphics.pick_info`
busca o objeto em `_regions`. No mesh de F, a face local 0 é a face
3 da Geometry base. O offset dá a segunda linha de `element_ids`,
ou `#126`. Se existir `face_ids`, a face 3 também é traduzida para
a numeração original da extração. `source.by_id(126)` recupera a
entidade. Um mesh removido não é encontrado em `_regions`, mesmo
se o renderer ainda estiver mostrando o quadro anterior.

```text
pixel → renderer → mesh + face 0 → _regions → base face 3
                                                │
              entidade #126 ← offsets ← elemento┘
              extração face  ← face_ids (se presente)
```

### H. Fechamento e recursos

`Scene.close()` chama `Viewport.close()`, que fecha o canvas.
O evento `close` remove a viewport do conjunto forte e chama
`Scene._viewport_closed`. A Scene preserva `_free_camera` e
`_fitted`. A próxima abertura pode refazer os meshes usando a mesma
Geometry. Para o IFC sair de `_converted`, seus proprietários
restantes precisam deixar de referenciá-lo. A liberação do wrapper
Python indica o fim da entrada no cache; não mede memória nativa ou
VRAM devolvida ao sistema.

```text
fonte viva → conversão no primeiro show → tupla reutilizada
               │                                │
    abre Viewport → cria meshes → close → perde âncora forte
    coleta fonte → callback weakref → remove entrada de conversão

reconciliação:
desejado por chave + faces ─→ preparar Meshes novos
atual por chave ─────────────→ remover órfãos / reaproveitar equivalentes
                                      ↓
                              troca mapas e pede quadro
```

## 5. Percurso para estudar com o código aberto

| Leia | Pergunta que você deve conseguir responder |
| --- | --- |
| [Setting, DirectSetting e IndexedSetting](src/rebimboca/_descriptors.py#L25) | Quem tem o valor local? Por que a leitura pode devolver algo diferente do que está em `_declared`? |
| [`_BoundMapping`](src/rebimboca/_descriptors.py#L246) | Por que a leitura singular percorre fontes em ordem inversa da resolução gráfica? Onde se preserva a ordem de escrita? |
| [`DependencyLink`](src/rebimboca/_descriptors.py#L182) e [`_on_change`](src/rebimboca/_scene.py#L120) | Como se rejeita um ciclo e se evita visitar duas vezes um nó do diamante? |
| [Scene e Style](src/rebimboca/_scene.py#L168) e [callbacks](src/rebimboca/_scene.py#L295) | Qual parte resta quando a viewport fecha? O que muda de fato quando se troca o estilo? |
| [Conversores e cache](src/rebimboca/_models.py#L73) | Que identidade decide o cache, e qual identidade decide se uma entidade pertence à fonte? |
| [Extract e organize](src/rebimboca/_ifc_importer.py#L60) | Que arrays pertencem a vértices, faces e intervalos? Por que a face da base nem sempre é a face da extração? |
| [`_face_values` e `_groups`](src/rebimboca/_graphics.py#L74) | Em que domínio competem as prioridades de estilo e elemento? Quando é possível dispensar partição? |
| [`Graphics.sync`](src/rebimboca/_graphics.py#L180) | O que caracteriza uma região reaproveitável? Em que momento os meshes preparados entram no Group? |
| [Viewport](src/rebimboca/_viewport.py#L12) e [picking](src/rebimboca/_graphics.py#L264) | Qual face vem do renderer e qual vem do IFC? Quem agenda o desenho e quem executa o loop? |

## 6. Questões para o caderno

- Se retirar `_converted`, o comportamento lógico é o mesmo? Que
  trabalho e que posse de objetos passam a se repetir?
- Em que mudança o ponteiro do arquivo seria insuficiente como
  endereço? Como detectar essa mudança sem observar toda operação IFC?
- Qual parte de `_face_values` precisa saber que há elementos, e qual
  pode operar apenas em regiões de uma geometria arbitrária?
- O número de argumentos de `apply` representa o que de fato se usa
  hoje? O callback deve ser independente da existência de viewport?
- Por que preservar dois mapas em Graphics? É possível unir os mapas
  sem dificultar reconciliação ou lookup de um hit?
- Qual é a responsabilidade concreta de uma eventual definição de
  material? Onde ficam a escolha do shader, a cor e a posse dos uniforms?
- Se duas fontes tiverem origens de engenharia distantes, qual
  referencial comum deverá sustentar o picking e a câmera?
- Quais candidatos a DirectSetting pertencem a uma cena e quais são
  decisões compartilháveis de Style?

O [relatório de consolidação](benchmarks/consolidation.md) descreve as
medições; o [experimento de materiais](benchmarks/material-composition.md)
e o [exemplo de mapeamento](examples/ifc_material_mapping.py) podem ser
estudados isoladamente. O mapa histórico e as decisões em aberto estão
em [CONTEXT.md](CONTEXT.md).
