# Rebimboca — mapa de contexto

> **Branch `experiment/styles`**: o mapa histórico abaixo descreve a
> `dev`. No experimento, `Style` compõe e resolve declarações globais e
> por elemento. `View` conserva o estilo e o Overlay mesmo fechada;
> aberta, observa diretamente cada nó distinto da composição. A viewport
> recebe os efeitos já resolvidos e desenha apenas o fundo. O shell usa
> `asyncio` e os notebooks recebem o canvas nativo. Consulte o README e
> os testes desta branch para o contrato atual.

## `experiment/styles` — composição e apresentação

**Princípio:** a validade de uma declaração depende do Setting e do Style
que a recebe, nunca de quem o reutiliza. A resolução determina a
contribuição dessa declaração em cada contexto.

- **Alcance.** A seleção pertence ao `Style`, seja ele usado como base
  ou como Overlay. O `Style` guarda no máximo um valor local por `Setting`.
  Para variar o valor entre seleções, compõem-se Styles restritos com `@`.
- **Composição.** `a | b` sobrepõe Styles em ordem e produz um Style de
  alcance próprio irrestrito. Sem declarações locais adicionais, o
  resultado resolvido equivale à união dos dicionários resolvidos das
  fontes. `a @ walls` restringe fontes e futuras declarações locais.
  `|=` e `@=` reatribuem o resultado sem alterar a estrutura anterior.
- **Especialização.** `a()` cria um Style com `a` como única fonte e o
  mesmo alcance próprio. `a(opacity=0.1)` acrescenta uma declaração local
  removível por `del`, sem alterar a fonte. `a @ selection` restringe
  uma especialização vazia. As consultas usam `resolve()` ou
  `resolve(element)`.
- **Presets.** `styles.py` define `hidden`, `visible` e `ghost` como Styles
  comuns, compartilhados pelo módulo, pelo namespace `bim` e pelo console
  no mesmo interpretador. Os valores iniciais são declarações locais;
  `del` as remove sem restaurar valores anteriores.
- **Validação local.** `base @ walls` aceita uma base com fundo e não
  impede futuras edições de `base`. O ramo restrito não contribui para
  `resolve()`; `resolve(wall)` aproveita os efeitos por elemento.
  Atribuir `background` diretamente ao Style restrito gera `ValueError`.
- **`_style.py`** recebe declarações e seleções e entrega dicionários
  resolvidos. `Style.resolve` preserva ocorrências; `_subscribe(view)` e
  `_unsubscribe(view)` visitam cada nó distinto uma única vez.
- **`_view.py`** mantém `style` e `overlay` como referências distintas.
  `View.resolve` usa a base sozinha ou a composição privada `style | overlay`.
  `del view.overlay` é a única forma de remover a sobreposição.
  A vista aberta observa essa mesma raiz, não cada camada separadamente:
  retirar o Overlay não pode desinscrever fontes ainda usadas pela base.
  A viewport recebe apenas os efeitos resolvidos.
- **Studio.** O cliente opcional `studio/` compartilha um namespace Python
  entre editor e console. Só durante a execução, um `ContextVar` fornece
  a fábrica de apresentação a `View.show()`. O cliente mantém um único
  `QRenderWidget` e renderer; ao trocar de vista, desinscreve a anterior.
  `Surface` desenha sem assumir a propriedade do canvas. Fora do Studio,
  `Viewport` cria o canvas com `rendercanvas.auto` e mantém o ciclo de
  vida independente de cada janela ou widget. O núcleo não importa Qt.
- **Primeira abertura.** Se `show()` falhar após criar uma viewport,
  `_viewport.py` libera a apresentação e `_view.py` desfaz inscrições
  e associação, preservando o Style para uma nova tentativa.

**A investigar:** o contrato de seleção ainda deve definir o tratamento de
`None`, outro Style e entidades IFC individuais iteráveis. Verificar se
reexecutar ou remover uma célula no Marimo e no Jupyter libera a
apresentação anterior antes de alterar a gestão das janelas. Geometria
fica para outro incremento.

## Referência histórica da `dev`

> Referência para agentes e colaboradores. Estado de referência: 10 de
> dezembro de 2026, com atualizações dos ciclos experimental e de
> consolidação. O código do repositório e as decisões explícitas mais
> recentes do mantenedor prevalecem. Este texto não é uma especificação
> de funcionalidades a implementar automaticamente.

## Como ler

- **Implementado**: constatado nos arquivos Python enviados em 10/12.
- **Decidido**: orientação explicitamente escolhida nas discussões.
- **Direção**: hipótese de arquitetura que orienta experiências, mas
  pode mudar com evidências.
- **Em aberto**: requer discussão, experimento ou decisão posterior.
- **Relatado**: resultado informado por outro agente; não equivale a
  uma reprodução independente de seus testes.

Base: conversas de projeto, últimas versões de `_descriptors.py`,
`_scene.py`, `_models.py`, `_registry.py`, `_graphics.py`, `_viewport.py`,
`__init__.py`, `__main__.py`, exemplos e README anteriormente enviados.
Não foram fornecidos aqui todos os testes, o histórico Git ou o
`pyproject.toml` vigente. Conferir o repositório real antes de trabalhar.

## 1. Identidade e propósito

Rebimboca é um projeto autoral de software livre de um arquiteto que
trabalha com BIM e pesquisa arquitetura, informação e computação. É uma
biblioteca Python para explorar e representar programaticamente dados
arquitetônicos, especialmente modelos IFC, com feedback visual imediato.
O usuário deve poder combinar a liberdade de uma linguagem de programação
com a experiência de uma viewport interativa.

O objetivo não é simplesmente abrir IFCs. É construir uma ferramenta
que faça arquitetos se interessarem pela programação e se encantarem
com a beleza da representação. A representação deve ser uma atividade
criativa, investigativa e não apenas operacional. A escolha de Python
está ligada à legibilidade, à familiaridade do mantenedor, ao ecossistema
científico e à computação interativa em shell e notebooks.

O projeto é, essencialmente, um viewer programável. Isso não reduz seu
potencial: pode tornar-se uma bancada para inspeção, coordenação,
experimentação visual, conferência de operações e exploração de dados.
Não confundir o núcleo com uma plataforma de autoria BIM completa.
A possível ampliação de fontes geométricas não implica abandonar IFC
como caso de uso central.

### Relação com IA

A IA pode operar sobre IFC usando ferramentas externas, como IfcOpenShell.
A Rebimboca não precisa competir como mais um agente de autoria. Uma
possibilidade estratégica é permitir que humanos e agentes verifiquem
as consequências visuais e semânticas de operações feitas sobre modelos.
O problema não é somente fornecer acesso aos dados, mas tornar possível
entender, conferir e corrigir o resultado. Ferramentas geométricas e
interfaces de entrada humana, como croquis, podem complementar isso.
Nada disso constitui obrigação de implementar IA no núcleo agora.

### Valores de design

- Autonomia do usuário; acesso direto aos objetos e dados nativos.
- Simplicidade conceitual antes de generalizações especulativas.
- Código aberto, experimentação, interoperabilidade e composabilidade.
- Legibilidade, clareza dos fluxos e responsabilidades localizáveis.
- Desempenho orientado à experiência interativa, sem reproduzir toda a
  semântica IFC em estruturas de renderização.
- Estética como parte da ferramenta: luz, cor, materiais e qualidade de
  representação importam, não apenas a geometria correta.
- A biblioteca deve servir à formação do mantenedor. Delegar código a
  agentes não significa delegar a compreensão e a autoria intelectual.

## 2. Evolução e decisões que não devem ser esquecidas

| Período | Discussão e consequência |
| --- | --- |
| Ago–nov/2026 | Da ideia de aplicativo GNOME à biblioteca Python interativa. Nomes experimentados: Rebimboca, ifclab e ifcgfx; retomada de Rebimboca. |
| Nov/2026 | Escolha de IfcOpenShell + NumPy + pygfx. Sem dependência de toolkit GUI específico no MVP. RenderCanvas para apresentação. |
| Fim de nov | Debate entre `Project`, `Model` e funções de abertura. Abandono de `Project` público. Scene torna-se protagonista; objetos IFC continuam nativos. |
| 02–06/dez | Resolução hierárquica, styles reativos e descriptors próprios. A divisão dos módulos é organizada por responsabilidade. |
| 07/dez | Experimentos com Param e reaktiv; não substituem adequadamente o modelo de herança e/ou acrescentam custo. Preservada a infraestrutura própria. |
| 08–09/dez | Consolidação de `RegistryView`, registros fracos por identidade, títulos inferidos do shell e tipos obrigatórios nos descriptors. |
| 09–10/dez | Debate sobre importadores neutros, geometria agregada, compartilhamento de buffers e uso direto das estruturas pygfx. |
| 10/dez | Renderização de geometrias nativas, materiais indexados, herança reativa e viewport com ciclo de vida explícito. Propagação passa a reportar falhas depois de atualizar os demais dependentes. |

Decisões abandonadas ou adiadas não devem ser ressuscitadas sem motivo:
`Project` público, wrapper público `Model`, uma classe Python de geometria
por elemento IFC, sistema formal de plugins, toolkit GUI obrigatório e
abstração própria de materiais no momento atual. `View` e `Camera`
públicos foram discutidos em fases anteriores, mas não fazem parte da
API implementada hoje. Não supor que uma ideia histórica ainda é uma
exigência.

## 3. Stack e ambientes

- Python como linguagem de coordenação e interação.
- IfcOpenShell como fonte/interpretador IFC, não motor universal da
  biblioteca. NumPy para operações matriciais e buffers.
- pygfx como infraestrutura gráfica sobre WebGPU (com backends
  dependentes de plataforma; Vulkan foi uma motivação de escolha).
- RenderCanvas para integrar desktop e notebooks.
- Poetry para empacotamento/ambiente; Ruff para lint e formatação.
- Fedora/Linux como ambiente de desenvolvimento do mantenedor.
- Shell asyncio, Jupyter e Marimo como ambientes interativos prioritários.
- Zed, agentes de código e Codex como ferramentas de desenvolvimento,
  não como dependências da biblioteca.

Versões anteriormente relatadas: Python >=3.15,<3.16; pygfx >=0.18,<0.19;
IfcOpenShell >=0.9.0.post1,<0.10; NumPy >=2.5.5,<3. São referências
históricas: confirmar no `pyproject.toml` e lockfile reais. Não promover
atualizações ou fixar novas versões com base apenas neste texto.

## 4. API pública implementada

```python
import rebimboca as bim
import pygfx as gfx

cylinder = gfx.cylinder_geometry(radial_segments=16)
style = bim.Style(background="white")
a = bim.Scene(cylinder, style=style, title="Smooth")
b = a.derive(title="Wireframe")

a.material[cylinder] = gfx.MeshPhongMaterial(color="gray")
b.material[cylinder] = gfx.MeshPhongMaterial(wireframe=True)

a.show()
b.show()
```

Exportações em `__all__`: `Scene`, `Style`, `models`, `open`, `scenes`.
`bim.open(path, format=None)` chama IfcOpenShell, registra e devolve um
`ifcopenshell.file` nativo. O usuário pode também abrir diretamente com
IfcOpenShell. Arquivos IFC são aceitos como fontes de Scene e
sua exibição aciona o importador experimental descrito na seção 12.

`Scene(*models, style=None, parent=None, **settings)` recebe modelos
posicionalmente. Sem modelos, herda a tupla do pai quando houver. Uma
atribuição explícita `scene.models = ()` impede a herança. `derive()`
cria uma cena filha; modelos posicionais substituem a composição herdada.
`del scene.models` remove a declaração local. `models` é uma tupla,
não lista; não há fusão implícita entre composições.

`scene.show()` abre ou reutiliza uma viewport; não inicia um novo loop.
`scene.close()` fecha a apresentação sem apagar a cena ou sua câmera.
`scene.title` é local; usa título explícito, nome inferido no shell ou
fallback numerado. `parent` e `style` são vínculos reativos atribuíveis.

API de materiais: `scene.material[cylinder] = gfx.MeshPhongMaterial(...)`.
`Style.material` possui a mesma resolução indexada. Atribuições em grupo
usam a infraestrutura existente de IndexedSetting. A remoção de uma
chave local revela a declaração herdada, se houver. Um material não
declarado em nenhuma fonte usa a aparência IFC ou o fallback gráfico.
`visible` usa a mesma precedência, resolve separadamente, aceita
booleanos e tem fallback gráfico visível. `color`, `opacity` e `edge`
continuam declarativos.

## 5. Arquitetura atual: mapa de módulos

```text
rebimboca/
    __init__.py          API e abertura de arquivos IFC
    __main__.py          shell asyncio e namespace para títulos
    _descriptors.py      declarações, resolução, validação, vínculos
    _registry.py         interface read-only dos registros
    _models.py           registro, validação e resolução de fontes
    _scene.py            composição, hierarquia, reatividade e coordenação
    _graphics.py         reconciliação dos meshes e material padrão
    _viewport.py         canvas, renderer, câmera, iluminação, eventos
    _ifc_importer.py     tessellation e três organizações experimentais
examples/
    materials.py         smooth, flat e wireframe
    aggregate_geometry.py  buffers compartilhados e divisão por material
    show_scene.py        duas cenas vazias com fundos diferentes
    ifc_scene.py         duas representações da mesma fonte IFC
```

O caminho de transformação, não necessariamente a direção dos imports:

```text
fontes originais (IFC ou gfx.Geometry)       declarações (Scene/Style)
               |                                      |
        _models.get_geometries()               descriptors + herança
               |                                      |
               +---------- Scene._mesh_inputs() ------+
                                   |
                        fontes com tuplas de Geometry
                                   |
                         Scene._sync_meshes()
                                   |
                         Viewport.sync_meshes()
                                   |
                             Graphics.sync()
                                   |
                         gfx.Group / gfx.Mesh
                                   |
                        renderer + canvas + câmera
```

Separar a fonte de dados, sua geometria, a configuração da cena e os
objetos de renderização. A cena lógica deve existir mesmo fechada, sem
manter necessariamente o conjunto de meshes. Graphics pertence à
Viewport, que possui a representação concreta de uma cena aberta.

## 6. Infraestrutura de descriptors (implementada)

### Setting

`Setting(value_type, *, default, validate=None, inherit=True, apply=None)` valida
um tipo ou tupla de tipos. `__set_name__` nomeia o descriptor e prepara
o default. `_prepare()` valida e devolve o valor; `_declare()` grava em
`instance._declared[name]` e chama `instance._on_change(name)`.
A validação ocorre antes do armazenamento. Deletar remove apenas a
respectiva declaração local e notifica se ela existia.

`DirectSetting` recebe `default` ou `default_factory`, nunca ambos.
A resolução consulta as fontes por prioridade e retorna o primeiro
valor declarado; se nenhum existe, consulta o default/factory. O
factory é executado ao consultar sem declaração aplicável; não é um
cache por si só. `inherit=False` limita a busca ao próprio objeto e a
notificação ao próprio objeto. Exemplo: `title`.

`IndexedSetting` resolve cada chave independentemente. Seu default é um
mapeamento (vazio por padrão). A leitura devolve `_BoundMapping`, que
atua como uma visão vinculada a uma instância e ao descriptor. Atribuição
por chave é local; atribuição do mapeamento inteiro substitui apenas as
declarações locais, fazendo cópia rasa. Não confundir atribuição de um
mapeamento vazio com suprimir todas as configurações herdadas. `del`
por chave remove a declaração local, não a configuração da fonte.

Chaves são hashable e usam igualdade/hash de dict. Grupos são detectados
por tipos explícitos (`list`, `tuple`, `set`, `frozenset`, `Iterator`,
`KeysView`, `ValuesView`), e não por Iterable genérico, porque arquivos
IFC podem ser iteráveis e ainda assim ser chaves individuais. Grupos
aninhados são rejeitados. Leitura de grupo retorna apenas chaves
resolvidas, edição em grupo notifica no máximo uma vez. Um lookup
individual ausente gera KeyError; `.get()` permite fallback.

Para resolver todos os pares, `_BoundMapping._resolve()` parte de uma
cópia do default, percorre as fontes em ordem inversa à prioridade e
reinsere as chaves repetidas, permitindo que as camadas mais próximas
sobrescrevam as distantes e que a ordem da última escrita seja mantida. Para consulta de uma chave, percorre na ordem direta.
Esse é um exemplo de código matemático/idiomático cujo fluxo deve
continuar legível. Não substituir por framework reativo sem evidência.

### DependencyLink

`DependencyLink(Style)` e `DependencyLink()` (infere a classe owner) são
descriptors de associação, não simples valores herdados. Mantêm
`_dependencies` (referências fortes por nome) e `_dependents` (WeakSet).
Validam tipo ou None, verificam ciclos por busca iterativa sobre todos
os links e atualizam os dois lados. Se dois nomes apontam para a mesma
fonte, remover um só não deve remover indevidamente a referência
reversa. Não armazenar associações nulas. Atribuir o mesmo objeto é
no-op. Deleção equivale a None.

### Fontes e propagação

`_SettingSource` contém `_declared`, `_dependencies`, `_dependents` e
as declarações comuns. `Style` e `Scene` são subclasses dessa base;
não presumir que `Scene` herda diretamente de `Style` na versão atual.
Style resolve apenas suas próprias declarações. Scene resolve assim:

```text
self -> self.style -> parent -> parent.style -> ... -> default
```

`_SettingSource._on_change(name)` percorre a rede de dependentes com
uma pilha e um conjunto `visited`. Cada fonte alcançável é atualizada
uma vez, mesmo em diamantes (por exemplo, filho e pai ligados ao mesmo
Style). Atravessa todos os dependentes, inclusive os que sobrescrevem
localmente a configuração. A otimização por sobrescritas foi adiada.

Na versão mais recente, exceções de `_refresh()` são coletadas durante
a travessia; uma falha é relançada, várias formam `ExceptionGroup`.
Não capturar BaseException. A declaração continua valendo; não há
rollback nem transação gráfica global. A propagação dos demais nós
continua mesmo quando um nó falha. Cada refresh individual ainda pode
falhar parcialmente. Não mascarar erros nem confundir validação com
renderização. `Scene._on_change()` registra modelos declarados antes de
chamar o método da base.

## 7. Scene e Style: contrato e settings

| Setting | Descriptor | Default e estado |
| --- | --- | --- |
| `background` | DirectSetting(object) | `"white"`; validado por gfx.Color, com atalho para default branco para preservar lazy import; renderiza |
| `edge` | DirectSetting(bool) | True; ainda não renderiza |
| `opacity` | DirectSetting((int, float)) | 1.0; ainda não renderiza |
| `color` | IndexedSetting(object) | {}; ainda não renderiza |
| `material` | IndexedSetting(object) | {}; validador de materiais pygfx compatíveis; renderiza |
| `visible` | IndexedSetting(bool) | {}; padrão gráfico visível |
| `models` | DirectSetting(tuple) em Scene | (); validado por `_validate_models`; composição herdada |
| `title` | DirectSetting(str) em Scene | factory de título; inherit=False |
| `style` | DependencyLink(Style) em Scene | None |
| `parent` | DependencyLink() em Scene | None |

`_SettingSource.__setattr__` permite atributos privados e descriptors
escrevíveis conhecidos, rejeitando outros atributos públicos (inclusive
erros de digitação). `_apply_settings` valida que os nomes recebidos são
Settings. Não adicionar estados públicos arbitrários para contornar isso.

Atribuir um material, deletar uma chave, mudar models ou trocar um
vínculo chama `_refresh()` para as cenas abertas. A Scene executa
o callback `apply(scene, changes=None)` depois de armazenar e propagar.
Alterações parciais indexadas levam uma tupla de chaves. `None`
indica reavaliação integral. Ao trocar pai ou estilo a Scene
reavalia callbacks herdáveis distintos em ordem de declaração.
Material, visibilidade e modelos usam o mesmo callback. A primeira
abertura continua explícita em `show()`. A infraestrutura de
descriptors guarda o callback sem conhecer a apresentação.

`_mesh_inputs()` entrega fontes com tuplas ordenadas de Geometry.
`_sync_meshes()` entrega as camadas de material e visibilidade e
enquadra a câmera na primeira composição desenhável. A representação
resolve materiais por fonte, geometria, estilo original ou elemento.

### Títulos e shell

`_automatic_title(scene)` primeiro usa o nome inferido armazenado;
depois consulta um provedor fraco do namespace do shell, escolhe um
identificador público (menor lexicograficamente) cujo valor é a cena e
memoriza esse nome. Sem nome, usa `Untitled 01`, etc., estável; um
fallback não impede a descoberta posterior de um alias. Títulos não
são identificadores e podem repetir. Não usar introspecção frágil de
frames/AST para inferir o nome de uma variável. `repr` deve permanecer
simples: `<Scene 'nome'>`, sem contagem de modelos não solicitada.

## 8. Registros, identidade e ownership

`bim.scenes` e `bim.models` são um painel de controle de objetos vivos
para o ambiente interativo. Não são proprietários dos objetos e não
são responsáveis por compor cenas. Não expor operações destrutivas
como `clear()` que invalidariam apenas o registro.

`RegistryView(Collection)` implementa repr, iteração, tamanho e
pertencimento por identidade (`candidate is item`). Não copia nem
oferece acesso indexado/mutação. As coleções subjacentes são distintas:

- cenas: `WeakSet`, igualdade atual por identidade;
- modelos: `WeakValueDictionary` com `id(model)` como chave interna.
  `_ModelValues(ValuesView).__iter__()` usa diretamente `values()` para
  evitar que um valor fraco desapareça entre a iteração da chave e a
  consulta. Não expor `id()` como ID público de modelo.

Razão: o IfcOpenShell pode fornecer dois proxies Python distintos,
iguais em comparação, para o mesmo arquivo subjacente (ex.: `wall.file`).
Um WeakSet ou WeakKeyDictionary pode colapsá-los e perder a entrada ao
coletar a primeira instância, embora a segunda continue viva. Isso foi
observado em experimento anterior do agente. Não unificar os registros
por simetria estética: a interface já é comum. Se Scene passar a ter
igualdade própria, reavaliar WeakSet, dependentes e visited.

A tupla `Scene.models` retém as fontes fortemente. Settings indexados
retêm suas chaves e valores fortemente; retirar uma geometria da tupla
não apaga seu material declarado. Reintroduzir a geometria recupera a
configuração. Isso é intencional no momento, não um vazamento por si só.
A identidade do registro de objetos vivos não é necessariamente a
mesma identidade adequada para cache IFC, entidades ou materialização.

## 9. Modelos e geometria: o que existe

`_models.py` reconhece `ifcopenshell.file` e `gfx.Geometry`. Usa o
módulo IFC já carregado (`sys.modules`) para não importá-lo só para
validar uma geometria nativa. `_validate_triangles()` exige buffers
CPU-backed não vazios, posições Nx3 float32, índices Nx3 de 32 bits
(signed/unsigned), índices dentro dos limites e, quando presentes,
normais Nx3 float32 com uma normal por posição. Verifica ainda que a
fonte aceita referência fraca. Esse é um subconjunto de Geometry:
point clouds, linhas, buffers GPU-only e outras topologias não estão
suportados no caminho atual.

`get_geometries(model)` devolve uma tupla de referências nativas. Uma
Geometry recebida do usuário volta como o mesmo objeto. Uma fonte vazia
produz uma tupla vazia. A primeira resolução IFC faz a extração e guarda
o resultado pelo tempo de vida do proxy de origem e da configuração
do conversor. O cache usa `id` com referência fraca verificada. O valor
convertido guarda identificadores e arrays, sem reter o arquivo IFC.

A validação min/max dos índices a cada atribuição de models pode
repetir trabalho para modelos grandes. Direção futura: separar a
validação de tipo da integridade dos dados e da compatibilidade de
renderização. Medir antes de introduzir caches ou invalidação. Uma
geometria mutável pode tornar inválidas verificações antigas.

## 10. Representação gráfica implementada

`Graphics` resolve a aparência por região e prepara meshes independentes
por viewport. A chave de reconciliação inclui a identidade da fonte, a
posição da geometria na tupla e a região. Compartilhar uma Geometry
entre fontes não faz suas representações colidirem. Grupos com um
único material usam a Geometry original; os demais usam subconjuntos
de índices, com buffers de posições e normais compartilhados.

Material e fonte podem mudar sem reconstruir o mesh se a referência,
as faces e os domínios dos atributos forem os mesmos. Os novos meshes
são preparados antes de alterar o grupo. Falhas durante desenho de um
frame pertencem ao backend gráfico.

### Viewport e apresentação

`Viewport` cria uma `gfx.Scene` (distinta de `bim.Scene`), um
Background, Graphics, uma luz ambiente e uma direcional, RenderCanvas
(400 x 400), WgpuRenderer e OrbitController. A câmera padrão é
PerspectiveCamera. O enquadramento inicial passa a esfera da caixa
envolvente a `show_object()`, com direção `(-1, 1, -1)` e eixo vertical
`(0, 0, 1)`. Os meshes começam com transformações identidade, então
o enquadramento mede cada buffer de posições uma vez. `sync_meshes` solicita novo quadro se
Graphics.sync detectar alteração ou se `redraw=True` com entradas.
O background compara cores para evitar redesenho redundante. Título
é comparado antes de atualizar o canvas.

A câmera livre é guardada por Scene (`_free_camera`) e reutilizada na
reabertura. `_fitted` registra o primeiro enquadramento com uma
composição não vazia. Trocar materiais não recria mesh, viewport ou
câmera. Adicionar modelos depois do primeiro fit não reenquadra
automaticamente. Não introduzir uma câmera pública antes de discutir
seu papel e sua relação com a cena.

O registro forte privado `_open_viewports` mantém apresentações
abertas vivas. A viewport mantém o callback bound `Scene._viewport_closed`
fortemente, portanto também a cena. A cena permanece no registro fraco
mesmo em `bim.Scene(...).show()` sem variável. Evento de fechamento
remove a viewport de `_open_viewports`, libera o callback e limpa
`Scene._viewport` se for a mesma apresentação. Não tornar `bim.scenes`
forte para resolver o ciclo de vida de uma janela. Verificar o caminho
real de fechamento de cada backend, particularmente notebooks.

### Materiais nativos e mutabilidade

A decisão atual é usar diretamente materiais pygfx, sem `bim.Material`.
O validador aceita famílias de materiais de mesh identificadas no
pygfx instalado (MeshBasicMaterial e outras classes listadas no código).
A atribuição é indexada por fonte; Scene e Style possuem o setting.
Não assumir que qualquer subclasse de gfx.Material funciona com Mesh.

A mesma instância de material pode ser deliberadamente compartilhada.
Substituir a atribuição em uma cena não deve mudar a atribuição em
outras, exceto por herança. Mudar o objeto em si (ex.: `mat.color = ...`)
muda o objeto compartilhado; o descriptor não observa essa mutação.
Reatribuir a instância ao setting solicita redraw das cenas notificadas.
Mutação direta de buffers precisa da notificação apropriada ao pygfx
(ex.: `buffer.update_full()`) e de um quadro solicitado quando necessário.
Não prometer reatividade universal a mutações externas.

## 11. Direção: um IFC agregado, várias representações

Esta é a discussão arquitetural mais recente e importante para a
continuação do projeto. Não confundir com implementação atual.

Inicialmente imaginamos um `ElementGeometry` por elemento IFC, guardado
em um `ModelData`. Depois consideramos três caminhos: armazenamento
por elemento com agregação gráfica, geometria única por modelo, e
chunks quantitativos/espaciais. A geometria agregada foi a referência inicial. Em 11/12, foi adotada
uma comparação controlada entre o agregado, geometrias por estilo e
geometrias por elemento. O agregado permanece o default experimental.
A estrutura semântica IFC é complexa demais para ser imposta como
estrutura de renderização. O foco é desempenho da viewport.

### Evidência experimental anterior (relatada)

Benchmark do Claude com Holter Tower: 60.912 elementos, ~1,57 milhão
de vértices, ~2,59 milhões de triângulos, ~50 MB de geometria básica.
Extração relatada de 233 s com dois threads, em ambiente com GPU por
software. Comparação dos tempos de quadro:

| Elementos | Meshes separados | Agregado |
| ---: | ---: | ---: |
| 500 | 29 ms | 19 ms |
| 2.000 | 88 ms | 28 ms |
| 8.000 | 316 ms | 80 ms |
| 20.000 | 679 ms | 127 ms |

O benchmark também relatou filtragem de índices com NumPy em ~10 ms
para o modelo, picking por offsets em ~0,3 ms e custo de memória de
~25 MB para cores por vértice. São medidas específicas, não garantias
para hardware real, transferência GPU, múltiplas viewports ou outros
modelos. Não há resultado comparável confirmado de cache em disco,
arestas ou transparência. Reproduzir em ambiente real antes de usar
valores como metas de desempenho.

A conclusão não é que agregar tudo é sempre ótimo, mas que o custo de
muitos WorldObjects/meshes é relevante e a agregação merece ser o
ponto de partida. Fragments da That Open Company foi estudado como
referência conceitual para separar elementos semânticos de geometria
renderizável/reutilizável. Não copiar sua arquitetura nem presumir
superioridade de desempenho sem benchmarks comparáveis.

### pygfx como modelo de dados gráficos (decidido)

O pygfx é também o modelo fundamental de dados gráficos da Rebimboca.
Conversores especializados produzem referências geométricas nativas
reutilizáveis, inicialmente `gfx.Geometry`. Cada representação cria
seus objetos gráficos conforme a necessidade. Um mesh tem um único
pai gráfico, enquanto vários meshes podem referenciar a mesma Geometry
com materiais, transformações e visibilidade independentes.

Podemos usar atributos adicionais em Geometry. A localização dos
metadados usados apenas pela CPU, o contrato de fontes compostas e o
registro de conversores continuam em aberto. A seleção semântica cabe
às bibliotecas de origem. Classes e subclasses próprias exigem uma
responsabilidade concreta que as estruturas nativas não atendam.

### Separar fonte, geometria base e grupos gráficos

O importador deve entregar geometria em estruturas pygfx nativas e
informações suficientes para reconhecer as partes de origem. A Scene
continua recebendo a fonte original, não a geometria convertida:

```python
arch = bim.open("architecture.ifc")
a = bim.Scene(arch)
b = a.derive()

walls = arch.by_type("IfcWall")
windows = arch.by_type("IfcWindow")
b.material[walls] = solid
b.material[windows] = wire
```

As duas cenas possuem a mesma composição (`a.models == b.models`),
mas podem possuir quantidades diferentes de meshes. As associações
semânticas não devem exigir que o usuário conheça offsets e buffers.

Exemplo de estrutura conceitual, não contrato definitivo:

```python
positions = ...  # (N, 3), float32
indices = ...  # (F, 3), uint32/int32 compatível
normals = ...  # se disponível/coerente
face_element = ...  # um identificador por triângulo
```

Para mudar a representação de um subconjunto, selecionar índices
com NumPy e criar Geometry derivada com o mesmo `base.positions` e
`base.normals`, mas índices próprios. Os meshes e materiais são
específicos da representação. Não copiar o buffer de vértices apenas
para dividir grupos. Para cores diferentes, investigar cor por
face/vértice antes de multiplicar meshes; materiais incompatíveis
(sólido/wireframe, shader, transparência) podem precisar de grupos
separados. Transparência e ordenação merecem testes próprios.

`examples/aggregate_geometry.py` já demonstra a técnica com cilindro
mais caixa, concatenando posições, normais e índices com deslocamento
correto, e um `face_source` uint32. Uma Geometry base e duas derivadas
compartilham buffers de posições e normais. A cena uniforme recebe
`base`, a cena dividida recebe `*parts`. Isso comprova a possibilidade
técnica de compartilhamento (teste gráfico relatado), mas **não**
demonstra uma única fonte com divisão automática por settings, pois
as composições das cenas são diferentes. Não consolidar a estratégia
de exemplo como API de subelementos da biblioteca.

### Identificadores e metadados (em aberto)

STEP id foi escolhido como ponto de partida para identificar elementos
no contexto de um IFC. Deve ser possível rever o identificador sem
recriar toda a arquitetura. STEP id não é global entre arquivos;
GlobalId tem outro contrato e nem todo objeto IFC possui GlobalId.
Reabertura de IFC e proxies de entidades também merecem investigação.

Opções discutidas:

- offsets por elemento (vertex_start, face_start etc.), compactos,
  permitem picking por busca binária quando os intervalos são contíguos;
- identificador por face, permite máscaras NumPy simples e reordenação
  mais flexível; custa memória (2,59 M faces x 4 bytes ~10,4 MB);
- metadados CPU-only separados ou atributo personalizado de Geometry,
  como `face_source` no exemplo. Não usar gfx.Buffer para tudo sem
  verificar se o dado realmente precisa fazer parte do contrato GPU.

Escolha final ainda aberta. Medir memória, tempo de filtragem,
picking após reordenação e mapeamento de faces filtradas para as
originais. Preservar normais ao dividir índices. Investigar arestas,
precisão float32 em IFC georreferenciado, transformações locais,
instancing/reuso geométrico, culling e cache em disco quando houver
necessidade. Não implementar tudo no primeiro importer.

## 12. Importador IFC experimental e extensibilidade

O importador separa tessellation de organização geométrica. Os três
layouts recebem os mesmos dados extraídos e entregam tuplas ordenadas
de Geometry nativa: agregado, por estilo visual original e por
elemento. A resolução e o picking são comuns aos três layouts. A
configuração de conversores em `_models` é privada e pode ser trocada em
um experimento. A API pública usa o agregado.

A extração usa coordenadas de mundo em float32, índices de 32 bits e
desativa welding para preservar normais e quinas. IfcOpeningElement
fica fora dos objetos visíveis e atua como corte na tessellation dos
hospedeiros. O estilo explícito usa a identidade de IfcSurfaceStyle
quando disponível e preserva RGBA. Faces sem estilo usam o default
gráfico. A tabela de materiais do triangulador é local à forma e seus
índices são remapeados para a tabela da fonte.

Os metadados CPU nas geometrias guardam ID de elemento por intervalo
contíguo e `face_offsets` com sentinela final. Item e estilo continuam
por triângulo. A base que preserva a ordem original dispensa
`face_ids`; nas partições, o mapa é explícito. A viewport conserva a associação
entre mesh, fonte, Geometry base e índices derivados. O picking nativo
entrega uma face local, que pode ser rastreada até essa Geometry e a
tessellation. O STEP id fica contextualizado pela fonte. O material
do usuário precisa habilitar `pick_write`.

No material, a hierarquia prevalece entre camadas. A última declaração
local prevalece sobre interseções de regiões na mesma camada. O
IndexedSetting mantém sua interface por chave. A representação
percorre as camadas em ordem e resolve regiões sobrepostas por
prioridade, inclusive em reafirmações de uma atribuição.

A atualização IFC integral ainda está em aberto. A invalidação deve
substituir a coleção inteira associada ao proxy e propagar a mudança às
cenas que o usam. Para cada layout, isso implica reconstruir a
tessellation e organizar novamente o agregado, os estilos ou elementos.
O cache atual distingue a identidade Python do proxy e da função
conversora. Para um IFC modificado, reabrir o arquivo salvo cria uma
nova origem e uma nova extração. Formato persistente, cache entre
proxies e otimização incremental seguem em investigação.

A tradução de entidades usa o ponteiro nativo do arquivo e o STEP id.
A comparação dos candidatos a cache favoreceu o caminho direto neste
ciclo. Os buffers persistem no cache de conversão existente. As regras
são compiladas por reconciliação, com busca por intervalo de elemento
antes de expandir para as faces que competem com estilo.

O Viadotto amostrado usa coordenadas locais de engenharia na
tessellation, ainda que declare uma transformação cartográfica.
O caso IFC sintético distante confirmou perda de precisão no cast
para float32. Subtrair uma origem em float64 preserva o detalhe na
sondagem. Escolher uma origem compartilhada para fontes independentes,
ajustar o referencial do picking e definir a recuperação de coordenadas
originais ficam para discussão. A conversão de produção preserva o
referencial anterior.

O [relatório de consolidação](benchmarks/consolidation.md) tem protocolo
e dados brutos. Valores históricos da Holter Tower na seção 11 vieram
de outro ambiente. O [guia de arquitetura](ARCHITECTURE.md) acompanha
o código efetivo.

## 13. Direção: Style, defaults e regras semânticas

O mantenedor escolheu material como IndexedSetting e materiais pygfx
nativos. Futuramente deseja mapear classes IFC, propriedades,
classificações, materiais construtivos e outros critérios a materiais
visuais, possivelmente por Style ou defaults.

Alternativas ainda abertas:

- consultas que produzem atribuições indexadas (resultado explícito);
- regras persistentes avaliadas durante a resolução (dinâmicas);
- uma fonte adicional de configuração ou camada separada de
  interpretação semântica.

Não implementar automaticamente nenhuma alternativa. Discutir ordem
de precedência, custo, reatividade e como o usuário entende a regra
responsável por um resultado. A infraestrutura genérica de descriptors
não deve conhecer IFC. Evitar uma DSL de seletores prematura.

Também está em aberto a relação de `color`, `opacity`, `visible`,
`edge` com `material`. Não modificar inadvertidamente um material
compartilhado ao alterar uma configuração de cena. Representações
futuras poderão derivar material próprio ou usar atributos/índices;
precisamos decidir a precedência e a propriedade de cada dado.

### Vocabulário para revisão pessoal

| Forma candidata | Settings e intenção |
| --- | --- |
| Indexados | `material` comportamento base, `color` substituição cromática, `opacity` sobrescrita de opacidade, `visible` participação, `edge` arestas. |
| Diretos | `background` fundo, `lighting` iluminação, `camera` ponto de vista, `clipping` planos de corte, `shadows` sombras, `grid` referência espacial, `axes` eixos, `effects` pós-processamento, `default_material` fallback. |

A tabela é uma direção de API. A opacidade presente continua direta
e declarativa. O significado arquitetônico de `edge` e a divisão entre
Scene e Style seguem abertos. A [sondagem de materiais](benchmarks/material-composition.md)
compara fábricas, compartilhamento e cores por face sem consolidar
uma classe pública Material. Mapeamento por nome e classificação por
paleta ficam como experimentos explícitos do usuário.

## 14. Shell, notebooks e experiência visual

`__main__.py` lança o console nativo `python -q -m asyncio` via
`os.execv`. PYTHONSTARTUP aponta para o próprio arquivo, que, quando
executado como startup sem module spec, importa `bim`, fornece o
namespace para títulos e imprime o banner textual. Não trocar por um
REPL próprio sem um motivo concreto. O ambiente do processo filho e
compatibilidade do startup merecem atenção quando houver evidência.

```bash
poetry run rebimboca
```

Em scripts desktop, o README orienta a preparar viewports e conduzir
`rendercanvas.auto.loop.run()` explicitamente. `show()` não deve
iniciar indiscriminadamente outro event loop. Em notebooks, a última
expressão da célula pode ser `scene.show()` para exibir o canvas.

O agente relatou confirmação de três janelas GLFW, fechamento nativo,
bloqueio de eventos por operações síncronas longas, e necessidade do
loop em scripts. Em Jupyter, kernel real selecionou anywidget; em
Marimo, `App.run()` produziu widget com backend selecionado
explicitamente. A apresentação no navegador não foi confirmada.
Não tratar os ambientes como equivalentes sem testar.

Desempenho percebido inclui abertura da janela, inicialização
WebGPU/renderer, primeiro frame, troca de material, movimento de câmera
 e tempo de extração. Foi observada anteriormente uma primeira abertura
mais lenta e reaberturas rápidas; causa ainda não medida. Não mover
inicialização pesada para import-time sem medir impacto no shell.

A estética interessa: iluminação, sombras/contraste, smooth vs flat,
wireframe, cor e possibilidades de representação arquitetônica (incluindo
cartoon sutil, ilustração e arte generativa). O mantenedor prefere uma
CLI agradável a uma TUI como produto principal. Interfaces Qt/GTK, web,
notebooks customizados ou um harness de ferramentas são possíveis
clientes futuros, não dependências obrigatórias do núcleo. A ideia de
Marimo como ambiente/kernel e o paradigma nodal de ComfyUI foram
explorados apenas conceitualmente. Não transformar isso em roadmap
obrigatório.

## 15. Testes, reprodução e situação atual

O agente anterior relatou 1.142 testes passando após a implementação
gráfica, e 1.143 após a correção da propagação, além de Ruff e
formatação. Também relatou renderização offscreen com frames
diferentes para smooth/flat/wireframe e o agregado. Esses números
são histórico, não alvo e não validação independente. Testes e
configuração completos não foram inspecionados neste mapa. Verificar
na árvore de trabalho real e reportar comandos e resultados atuais.

### Experimento manual mínimo (API existente)

```python
import pygfx as gfx

cylinder = gfx.cylinder_geometry(radial_segments=12)
a = bim.Scene(cylinder)
b = a.derive()
c = a.derive()

smooth = gfx.MeshPhongMaterial(color="gray")
flat = gfx.MeshPhongMaterial(color="gray", flat_shading=True)
wire = gfx.MeshPhongMaterial(color="black", wireframe=True)

a.material[cylinder] = smooth
b.material[cylinder] = flat
c.material[cylinder] = wire

a.show()
b.show()
c.show()
```

Observar três janelas com geometrias iguais e representações distintas.
Alterar `a.background`, sobrescrever `b.background`, deletar a
sobrescrita, substituir `a.material[cylinder]`, deletar os materiais
locais de b/c e verificar a herança. Trocar `a.style`, desassociar
`b.parent`, restaurar a composição e observar as consequências.
Mover câmera e verificar que uma troca de material não a redefine.

Para adicionar uma segunda forma sem sobreposição:

```python
box = gfx.box_geometry()
box.positions.data[:, 0] += 2
box.positions.update_full()
a.models = (cylinder, box)
a.material[box] = wire
```

Se b/c ainda herdarem de a, devem receber a nova composição.
Remover/reintroduzir box deve restaurar seu material declarado.
Reatribuir o material após mutação direta para solicitar frame.
Fechar/reabrir a janela de a deve preservar a câmera. Para cenas
anônimas, verificar `bim.scenes` antes/depois do fechamento e coleta.

Exemplo agregado real:

```python
from examples.aggregate_geometry import make_scenes

uniform, split = make_scenes()
uniform.show()
split.show()
```

Não importar `uniform` e `split` diretamente: o exemplo os cria por
`make_scenes()`. Outro exemplo (`examples.materials`) expõe os objetos
`smooth`, `flat` e `wire`, já preparados para `.show()`.

### Invariantes a preservar em regressões

- Tipo/default inválido é rejeitado antes de modificar `_declared`.
- A resolução local/style/parent/default e deleção por chave funcionam.
- Grupo de chaves recebe uma notificação; IFC iterável pode ser chave
  individual; associação circular é rejeitada antes de mudar vínculos.
- Cada dependente é notificado uma vez em um diamante; falhas não
  interrompem a propagação; exceções são reportadas ao chamador.
- Declaração válida permanece após falha de apresentação; não rollback.
  Uma falha no conversor pode deixar a representação anterior até uma
  atualização válida.
- Registros são fracos e read-only; pertencimento por identidade;
  viewport aberta retém cena anônima até fechamento real.
- Geometria nativa não é copiada; meshes de cenas diferentes são
  distintos; buffers são compartilhados; materiais locais independentes.
- Alterações de composição/style/parent atualizam representação aberta;
  mesh e câmera são preservados quando possível.
- Default material não é um singleton mutável entre todas as viewports.
- Testar API real (não somente mocks), offscreen e janela/navegador
  como níveis distintos. Testes manuais devem ser reproduzíveis.

## 16. Mapa de próximos passos anterior ao ciclo de 11/12

O mapa abaixo registra as propostas anteriores à implementação
experimental da seção 12. A comparação IFC e as verificações de picking
agora têm resultados e protocolo em `benchmarks/`.

| Prioridade | Frente | Critério de avanço |
| --- | --- | --- |
| Imediata | Apropriação do código e testes visuais pelo mantenedor | Entender e prever o fluxo dos settings aos meshes; registrar problemas observados. |
| Próxima discussão | Geometria agregada com múltiplas representações da mesma fonte | Duas cenas com a mesma composição, grupos de faces distintos, buffers compartilhados, sem inventar API pública só para o teste. |
| Próxima discussão | Identidade, metadados, contrato do importer e cache | Escolher representação de identificadores por experimento, definir ciclo de vida e invalidar sem perder associação semântica. |
| Depois | Importador IFC mínimo | Converter modelo real em Geometry agregada com correspondência de origem; medir extração, primeiro frame e memória. |
| Depois | Atualizações de representação por elemento | Picking, visibilidade, isolamento, material/cor, mantendo seleção e buffers coerentes. Ordem depende dos experimentos. |
| Depois | Regras IFC -> representação | Investigar defaults/styles/consultas e precedência. |
| Sob evidência | Otimização | Medir gargalos: CPU, GPU, transferência, draw calls, reatividade, memória, cache. |
| Longo prazo | Novos formatos, câmeras, views, extensões, clientes e integração com agentes | Explorar sem inflar o núcleo ou comprometer a experiência Python. |

Na rodada anterior, o mantenedor explicitou que se apropriou menos da
camada gráfica e quis revisá-la. Ler `examples/materials.py`, `_graphics.py`,
`_models.py`, `_viewport.py`, `_scene.py` nessa ordem é uma estratégia
didática: começa nos efeitos concretos e chega à orquestração.

Pontos de observação, não bugs todos confirmados: crescimento de
`_refresh`, contrato de `_mesh_inputs`, compatibilidade do validador
MeshMaterial, validação repetida de buffers grandes, redraw após
mutação externa, fechamento em notebook, eventual acumulação de
referências em settings, semântica de cache e de reabertura IFC,
identidade de chaves em IndexedSetting. A correção geral de propagação
já existe. Não reabrir problemas resolvidos sem regressão concreta.

## 17. Como colaborar com o mantenedor

O mantenedor valoriza descriptors porque os considera expressivos:
a declaração de um setting torna o comportamento visível na classe.
Gosta de API Python concisa, código matemático/idiomático quando claro,
PEP 8 e limite de 79 colunas. Em discussões anteriores preferiu uma
resolução de herança explícita porque conseguia acompanhar onde os
dados estavam armazenados em cada etapa. Isso não significa rejeitar
abstrações técnicas: significa exigir que elas sejam compreensíveis.

Ao discutir arquitetura, explique responsabilidades, estado armazenado,
fluxo de dados, precedência, ownership e efeitos colaterais. Em
alternativas difíceis, mostre um exemplo de execução como se estivesse
debugando. Distinga os efeitos sobre a API pública dos internos. Evite
respostas que elogiam sem critério, ou propõem uma classe só para
representar cada substantivo do domínio. Use estruturas nativas quando
elas já fornecem o contrato necessário.

Trate o agente como colaborador, não dono da arquitetura. O mantenedor
pode explorar caminhos contraditórios apenas para comparar ideias;
não interpretar cada provocação como decisão. Revisões devem apontar
falhas, custos, limites, o que preservar e por que. Ao implementar,
priorizar alterações cirúrgicas e dar condições ao mantenedor de
estudar e experimentar o que mudou.

Para ampliar repertório, o projeto dialoga com Python, ciência da
computação, arquitetura, arte generativa, HCI/live coding, software
livre, IA, epistemologia e filosofia das ferramentas. Também com a
pesquisa do mantenedor sobre Definições Vinculadas, proveniência e
ciclo de vida da informação (IFC, IDS, bSDD, ISO 19650). Esses vínculos
são contexto intelectual, não requisitos para a biblioteca. Referências
podem enriquecer a compreensão sem virar funcionalidades.

## 18. Referências para consultar quando necessário

- Código, README, testes, exemplos e lockfile do próprio repositório:
  fonte primária do estado atual.
- pygfx: https://docs.pygfx.org/
- RenderCanvas: https://rendercanvas.readthedocs.io/
- IfcOpenShell: https://docs.ifcopenshell.org/
- NumPy: https://numpy.org/doc/
- Python data model (descriptors, mappings, weak references):
  https://docs.python.org/3/reference/datamodel.html
- Fragments (That Open Company): https://github.com/ThatOpen/engine_fragment

Consultar a documentação da versão instalada quando a API ou o
comportamento específico importar. Não assumir que exemplos de outra
versão se aplicam sem verificação.
