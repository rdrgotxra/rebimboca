# REBIMBOCA — Mapa de contexto arquitetural

## 1. Identidade do projeto

A Rebimboca é uma biblioteca Python voltada à exploração, experimentação e representação de modelos IFC.

Seu objetivo não é substituir o IfcOpenShell, mas oferecer uma camada de alto nível que permita ao arquiteto experimentar diferentes formas de representação de seus projetos por meio de código.

A biblioteca deve favorecer:

- Experimentação e live coding.
- Clareza e previsibilidade da API.
- Uso natural dos recursos da linguagem Python.
- Minimalismo arquitetural.
- Representação visual como atividade criativa.
- Desenvolvimento incremental, orientado por necessidades concretas.

O produto central da Rebimboca é a Scene e sua representação, não o sistema de configuração que a sustenta.

## 2. Filosofia da API

A API deve ser predominantemente declarativa.

```python
scene.background = "white"
scene.color[walls] = "red"
scene.visible[doors] = False
```

O usuário descreve como deseja que sua representação seja, em vez de executar uma sequência de comandos para transformá-la.

A sintaxe deve aproveitar o significado que as operações já possuem em Python:

| Sintaxe | Intenção |
|---|---|
| `scene.x = value` | Declarar ou substituir uma informação. |
| `scene.x[key] = value` | Particularizar uma informação. |
| `scene.x[keys] = value` | Particularizar várias informações. |
| `del scene.x` | Remover uma declaração local. |
| `del scene.x[key]` | Remover uma particularização local. |
| `scene.x` | Consultar a especificação resolvida. |
| `scene.derive()` | Realizar uma ação que estabelece uma relação. |

Métodos públicos devem, preferencialmente, expressar ações por meio de verbos.

O princípio consolidado é:

**Escrever é declarar. Ler é resolver. Remover é deixar herdar.**

A futura interpretação das declarações constituirá outra responsabilidade.

Não se deve confundir minimalismo da API com ausência de complexidade interna. A complexidade necessária deve ser absorvida pela biblioteca, sem ser transferida desnecessariamente ao usuário.

## 3. Estrutura atual dos arquivos

```text
rebimboca/
├── __init__.py
├── _specs.py
│   ├── DirectSpec
│   ├── IndexedSpec
│   └── _BoundMap
└── _scene.py
    ├── _Specs
    ├── Style
    └── Scene
```

### __init__.py

Expõe exclusivamente, nesta implementação:

```python
from ._scene import Scene, Style

__all__ = ["Scene", "Style"]
```

### _specs.py

Contém a infraestrutura genérica de armazenamento, acesso e resolução de declarações.

Não deve possuir conhecimento específico sobre IFC, geometria, representação gráfica ou viewport.

### _scene.py

Contém o vocabulário de especificações e as entidades que o utilizam.

Scene é o conceito central do módulo, justificando que Style e _Specs também estejam nele.

A divisão dos arquivos é intencional. Não há necessidade atual de separar cada classe em seu próprio módulo.

## 4. Nomenclatura consolidada

Os nomes atuais são resultado de extensas discussões e devem ser preservados.

| Nome | Significado |
|---|---|
| `DirectSpec` | Descriptor cuja unidade de resolução é o atributo inteiro. |
| `IndexedSpec` | Descriptor cuja unidade de resolução é cada chave. |
| `_BoundMap` | Mapping vinculado a uma instância e a um IndexedSpec. |
| `_Specs` | Vocabulário compartilhado por Style e Scene. |
| `_declared` | Armazenamento das declarações locais. |
| `_sources()` | Fontes consultadas durante a resolução. |
| `_resolved()` | Materialização interna de um mapping resolvido. |

DirectSpec e IndexedSpec descrevem estratégias de acesso e resolução, não necessariamente tipos de dados.

Uma tupla de modelos pode ser um DirectSpec, assim como uma string ou um número.

Os nomes anteriores Setting, ValueSpec, MappedSpec, MapSpec, ReplaceSpec e MergeSpec foram reconsiderados. A nomenclatura atual é intencional.

### Convenção de underscores

Os módulos `_specs.py` e `_scene.py` são internos.

DirectSpec e IndexedSpec não possuem underscore porque constituem a interface interna de `_specs.py` utilizada por outro módulo.

_BoundMap e _Specs possuem underscore porque são detalhes internos de implementação.

Scene e Style são entidades públicas.

## 5. Modelo de classes

```text
           _Specs
           /    \
        Style   Scene
```

Style e Scene são classes irmãs. Scene não herda de Style.

DirectSpec e IndexedSpec também são classes independentes, sem herança entre elas e sem uma classe-base comum.

A pequena duplicação de código entre os descriptors foi considerada preferível à introdução de uma abstração adicional sem benefício concreto.

_BoundMap herda de `collections.abc.Mapping`.

Não deve herdar automaticamente de MutableMapping, pois existe uma diferença semântica entre a leitura de informações herdadas e a modificação exclusivamente local.

## 6. Responsabilidades das entidades

### _Specs

Define o vocabulário compartilhado e inicializa o armazenamento de declarações.

```python
class _Specs:
    background = DirectSpec("white")
    edge = DirectSpec(True)
    opacity = DirectSpec(1.0)
    color = IndexedSpec({})
    visible = IndexedSpec({})
```

Também oferece a implementação básica de `_sources()`, que fornece a própria instância.

### Style

Representa um conjunto reutilizável de declarações de representação.

```python
style = bim.Style(
    background="white",
    edge=False,
)
```

Styles podem ser compartilhados por diferentes Scenes.

Alterações em um Style devem ser percebidas pelas Scenes vinculadas a ele durante a resolução subsequente de suas especificações.

Isso não significa que notificações automáticas ao renderer estejam implementadas.

Style não possui modelos, parent ou outros Styles vinculados.

Style ser atualmente uma classe com `pass` não constitui um problema arquitetural. Sua existência estabelece uma entidade semanticamente distinta de Scene.

### Scene

É a entidade protagonista da Rebimboca.

Possui:

- O vocabulário compartilhado de _Specs.
- Especificações próprias, como models.
- Um Style opcional.
- Uma Scene ancestral opcional.
- Capacidade de originar Scenes derivadas.

```python
class Scene(_Specs):
    models = DirectSpec(())
```

Futuramente, Scene deverá integrar as operações necessárias à representação e à interação gráfica, podendo delegar responsabilidades internas a outros módulos.

## 7. Criação e derivação

A API consolidada utiliza instanciação direta e um método verbal para derivação.

```python
import rebimboca as bim

style = bim.Style(
    background="white",
    edge=False,
)

building = bim.Scene(
    architecture,
    structure,
    style=style,
)

detail = building.derive(
    background="gray",
)
```

Não utilizar atualmente:

```python
bim.scene()
scene.scene()
bim.create_scene()
scene.create_scene()
scene.branch()
```

Essas alternativas foram discutidas. A escolha final foi `bim.Scene()` e `scene.derive()`.

A derivação não representa uma cópia da Scene.

Ela estabelece uma relação viva de herança, permitindo que a Scene derivada particularize determinadas informações e continue recebendo as demais de sua ancestral.

```python
building.background = "blue"

detail = building.derive()

detail.background  # "blue"
```

O parent permanece privado e é estabelecido durante a criação.

Não existe API pública para substituir o parent posteriormente.

## 8. Relações entre Scene e Style

Existem dois tipos distintos de relação:

- Vertical: uma Scene deriva de outra Scene.
- Transversal: uma Scene utiliza um Style.

```text
Building ─────────── Style A
    │
    ├── Detail ───── Style B
    │      │
    │      └── Interior
    │
    └── Maquette ─── Style A
```

Um Style pode ser compartilhado por várias Scenes.

Uma Scene não pode ser utilizada como Style.

Essas restrições evitam introduzir um grafo arbitrário de dependências e a necessidade imediata de mecanismos complexos de detecção de ciclos.

### Vínculo com Style

`style` é uma property convencional.

```python
scene.style = maquette
scene.style = technical
scene.style = None
```

Não é um DirectSpec.

A razão é estrutural: Style é uma fonte de informações, enquanto os descriptors resolvem informações provenientes das fontes.

Transformar Style em DirectSpec introduziria uma dependência circular entre a resolução de `style` e `_sources()`.

A leitura de `scene.style` retorna exclusivamente o Style diretamente vinculado àquela Scene.

Uma Scene derivada pode ter `style == None` e ainda assim receber declarações provenientes do Style de sua ancestral.

## 9. Armazenamento das declarações

Cada instância possui um único dicionário de declarações locais.

```python
self._declared = {}
```

Exemplo:

```python
{
    "background": "white",
    "color": {
        wall_a: "red",
        wall_b: "blue",
    },
    "visible": {
        structure: False,
    },
}
```

O dicionário contém somente informações explicitamente declaradas naquela instância.

Não deve conter automaticamente valores herdados ou defaults materializados.

Os defaults pertencem aos descriptors.

Não existe armazenamento permanente das informações resolvidas.

A resolução ocorre sob demanda.

## 10. Ordem de resolução

A precedência consolidada é:

```text
Scene local
    ↓
Style diretamente vinculado
    ↓
Scene ancestral
    ↓
Style da Scene ancestral
    ↓
Demais ancestrais e seus Styles
    ↓
Default do descriptor
```

A implementação de `_sources()` em Scene é iterativa:

```python
def _sources(self):
    scene = self

    while scene is not None:
        yield scene

        if scene._style is not None:
            yield scene._style

        scene = scene._parent
```

O método fornece objetos que atuam como fontes, não os respectivos dicionários.

Style fornece apenas a si próprio por meio da implementação herdada de _Specs.

Os defaults são consultados exclusivamente após o esgotamento das fontes.

Não devem mascarar declarações provenientes de outras fontes.

## 11. DirectSpec

DirectSpec resolve o atributo integralmente.

```python
background = DirectSpec("white")
models = DirectSpec(())
```

Ao ler um atributo, percorre `_sources()` e retorna a primeira declaração encontrada.

Na ausência de declarações, retorna seu default.

Ao escrever, altera somente `_declared` da instância.

Ao remover, elimina somente a declaração local.

```python
building.background = "blue"

detail = building.derive()

detail.background = "red"
detail.background  # "red"

del detail.background

detail.background  # "blue"
```

### Por que a leitura é resolvida?

A leitura exclusivamente local foi extensamente discutida e posteriormente descartada.

O principal motivo foi a experiência de descoberta da biblioteca.

Um usuário que cria uma Scene, observa um fundo branco na viewport e consulta:

```python
scene.background
```

deve receber `"white"`, não `None` ou AttributeError.

O usuário não precisa compreender o armazenamento interno para consultar uma especificação elementar.

A mesma lógica vale para Scenes derivadas.

A assimetria entre leitura resolvida e escrita local é intencional e possui precedentes no próprio sistema de atributos do Python.

Não introduzir um namespace `local` neste momento.

## 12. IndexedSpec e _BoundMap

IndexedSpec resolve informações individualmente por chave.

```python
color = IndexedSpec({})
visible = IndexedSpec({})
```

IndexedSpec.__get__ retorna um _BoundMap associado à instância e ao descriptor.

Isso é necessário porque o descriptor resolve inicialmente o acesso ao atributo, antes que Python execute a indexação subsequente.

```python
scene.color[wall]
```

É conceitualmente equivalente a:

```python
mapping = scene.color
mapping[wall]
```

O descriptor é compartilhado pelas instâncias. Portanto, não pode armazenar em si mesmo a instância que realizou o último acesso.

_BoundMap estabelece esse vínculo sem possuir uma cópia das declarações.

É um intermediário dinâmico.

### Leitura individual

```python
scene.color[wall]
```

Retorna a primeira declaração encontrada para a chave, conforme a ordem das fontes.

Se não existir declaração nem entrada correspondente no default, lança KeyError.

```python
scene.color.get(wall)          # None, se ausente
scene.color.get(wall, "gray")  # Fallback explícito
```

A decisão de retornar KeyError preserva as convenções de Mapping.

### Leitura coletiva

```python
scene.color[walls]
```

Retorna um dict contendo somente as declarações resolvidas existentes para as chaves solicitadas.

Exemplo:

```python
walls = [wall_a, wall_b, wall_c]

scene.visible[wall_a] = True
scene.visible[wall_b] = False

scene.visible[walls]
```

Resultado:

```python
{
    wall_a: True,
    wall_b: False,
}
```

wall_c não aparece porque não possui declaração resolvida.

Não retornar None para chaves ausentes em consultas coletivas, não criar uma chave "others" e não reduzir informações heterogêneas a um indicador como "mixed".

O usuário pode realizar agregações utilizando Python convencional.

O dict retornado é um snapshot, não outro mapping vinculado.

### Escrita individual e coletiva

```python
scene.color[wall] = "red"
scene.color[walls] = "red"
```

Ambas alteram exclusivamente as declarações locais correspondentes.

As demais declarações locais permanecem intactas.

### Remoção individual e coletiva

```python
del scene.color[wall]
del scene.color[walls]
```

Remove exclusivamente as declarações locais correspondentes.

A remoção é idempotente.

Se uma chave possuir declaração herdada, ela voltará a prevalecer.

### Atribuição integral

```python
scene.color = {
    wall_a: "red",
    wall_b: "blue",
}
```

Substitui integralmente o mapping local.

Não realiza merge com as declarações locais anteriores.

Entretanto, as chaves não particularizadas continuam herdando normalmente.

```python
scene.color = {}
```

Não impede a herança. Apenas estabelece um mapping local vazio.

```python
del scene.color
```

Remove o mapping local.

Os dois últimos exemplos possuem o mesmo resultado resolvido, embora o armazenamento local seja diferente.

## 13. Chaves individuais e grupos

A implementação diferencia explicitamente chaves individuais de grupos.

```python
_GROUPS = (
    list,
    tuple,
    set,
    frozenset,
    Iterator,
)
```

Essa escolha é intencional.

Não utilizar genericamente Iterable para detectar grupos, porque objetos do IfcOpenShell também podem ser iteráveis sem representar uma seleção de elementos.

Uma entidade IFC ou um modelo IFC deve poder atuar como chave individual.

Grupos aninhados não são admitidos atualmente.

Grupos vazios não produzem declarações.

As operações coletivas validam e materializam suas chaves antes de alterar o armazenamento local.

## 14. Interface de Mapping

_BoundMap herda de Mapping e oferece:

```python
scene.color[wall]
scene.color.get(wall)
scene.color.keys()
scene.color.items()
scene.color.values()

wall in scene.color
len(scene.color)
dict(scene.color)
```

A iteração e as consultas coletivas representam o mapping resolvido, não exclusivamente o mapping local.

Uma chave existe no mapping quando possui uma declaração resolvida ou uma entrada no default.

Uma declaração com False ou None não equivale à ausência da chave.

O método `__contains__` foi explicitamente implementado para impedir que grupos sejam confundidos com chaves individuais.

`items()` e `values()` retornam visões de um snapshot resolvido, não visões vivas da Scene.

## 15. Models

Models é um DirectSpec exclusivo de Scene.

Não existe uma estratégia cumulativa de resolução.

```python
building = bim.Scene(architecture, structure)

detail = building.derive()

detail.models  # (architecture, structure)
```

Modelos posicionais fornecidos durante a derivação substituem a coleção herdada.

```python
detail = building.derive(structure)

detail.models  # (structure,)
```

Também são válidas:

```python
detail.models = (architecture,)
detail.models = ()
del detail.models
```

A tupla vazia representa explicitamente uma Scene sem modelos.

A remoção restabelece a herança.

Na criação e derivação, os modelos são argumentos posicionais. O argumento nomeado `models=` é rejeitado na implementação atual.

Não implementar métodos de adição ou remoção de modelos neste momento.

Se for necessário compor uma coleção, o usuário pode recorrer ao Python:

```python
scene.models += (electrical,)
```

Isso materializa uma declaração local, deixando de acompanhar a coleção herdada.

A implementação atual não realiza validação semântica dos modelos nem eliminação automática de duplicatas.

### Contexto compartilhado versus visibilidade

A ideia de acumular modelos automaticamente durante a derivação foi descartada.

A direção preferida é estabelecer um contexto de modelos e experimentar diferentes representações desse contexto.

```python
building = bim.Scene(architecture, structure, electrical)

maquette = building.derive()
technical = building.derive()

maquette.visible[structure] = False
maquette.visible[electrical] = False

technical.visible[electrical] = False
```

Models define aquilo que está disponível para representação.

Visible declara condições de visibilidade.

Ocultar um modelo não equivale a removê-lo do contexto da Scene.

## 16. Visibilidade

O atributo `hidden` foi deliberadamente substituído por `visible`.

```python
scene.visible[wall] = False
scene.visible[door] = True
scene.visible[structure] = False
```

Visible é uma propriedade booleana e foi considerado mais natural do que hidden ou visibility.

O sistema de Specs aceita modelos e entidades como chaves.

Entretanto, ainda não interpreta as consequências hierárquicas dessas declarações.

Por exemplo:

```python
scene.visible[structure] = False
scene.visible[column] = True
```

A infraestrutura atual resolve ambas as declarações independentemente.

Ainda não decide se a coluna deverá aparecer quando seu modelo estiver oculto.

A política de precedência entre diferentes escalas de objetos IFC deverá ser discutida quando a integração gráfica estiver em desenvolvimento.

Não incorporar essa interpretação diretamente aos descriptors.

## 17. Declarações, resolução e estado

Existem três níveis conceituais de informação:

1. Declarações locais.
2. Declarações resolvidas entre fontes.
3. Estado interpretado da representação.

A API atual expõe o segundo nível por meio dos próprios atributos.

A arquitetura prevê a possibilidade futura de um namespace:

```python
scene.state.visible[wall]
scene.state.color[wall]
scene.state.models
scene.state.background
```

State seria necessário quando a declaração resolvida não for suficiente para determinar a representação.

Exemplos futuros:

```python
scene.visible[wall]        # KeyError
scene.state.visible[wall]  # True
```

```python
scene.color[wall]        # KeyError
scene.state.color[wall]  # Cor interpretada do IFC
```

```python
scene.visible[column]        # True
scene.state.visible[column]  # False, dependendo da política hierárquica
```

State poderá interpretar:

- Relações hierárquicas entre objetos IFC.
- Materiais e estilos existentes no próprio IFC.
- Condições implícitas de representação.
- Combinações entre diferentes especificações.

Não existe necessidade atual de expor todos os níveis por meio de namespaces públicos distintos.

`local` e `resolved` não devem ser introduzidos agora.

State é uma direção arquitetural futura, não uma funcionalidade faltante da implementação entregue.

## 18. Defaults e ausência de informações

Os defaults são definidos nos descriptors:

```python
background = DirectSpec("white")
opacity = DirectSpec(1.0)
models = DirectSpec(())
```

Eles não são inseridos automaticamente em `_declared`.

Também não existe um Style padrão obrigatório.

A leitura direta utiliza o default apenas quando nenhuma fonte oferece uma declaração.

None não possui significado especial de remoção.

```python
scene.background = None
```

É uma atribuição explícita, não equivalente a:

```python
del scene.background
```

A validação de quais especificações podem aceitar None deverá ocorrer posteriormente, se necessária.

A leitura indexada de uma chave ausente lança KeyError.

## 19. Inicialização e validação

Style, Scene e derive aceitam especificações por argumentos nomeados.

```python
style = bim.Style(
    background="white",
    edge=False,
)

scene = bim.Scene(
    architecture,
    style=style,
    opacity=0.8,
)

detail = scene.derive(
    background="gray",
)
```

Os parâmetros nomeados são validados como instâncias de DirectSpec ou IndexedSpec.

Nomes desconhecidos produzem TypeError.

Não implementar ainda validações semânticas específicas para cores, opacidade, tipos IFC ou outros valores de representação.

O vínculo com Style aceita exclusivamente Style ou None.

## 20. Desempenho e resolução de mappings

_BoundMap possui um método interno:

```python
_resolved()
```

Ele materializa o mapping resolvido em um único dict.

A implementação percorre as fontes em ordem inversa de precedência, aplicando suas declarações sobre uma cópia do default.

Isso produz o mesmo resultado da resolução individual por chave.

Não existe cache permanente desse mapping.

A revisão independente identificou uma diferença de desempenho entre:

```python
dict(scene.color)
```

e:

```python
dict(scene.color.items())
```

A primeira operação consulta individualmente as chaves.

A segunda aproveita uma materialização única realizada por `items()`.

Segundo os testes relatados pelo Claude, com 20 mil chaves e profundidade cinco:

- `dict(mapping)`: aproximadamente 12 ms.
- `dict(mapping.items())`: aproximadamente 0,6 ms.

Esses números são específicos do teste realizado.

A recomendação atual é manter `_resolved()` privado e utilizar uma resolução coletiva eficiente internamente quando necessário.

Não introduzir um método público `resolved()` apenas por desempenho.

A viewport não deverá necessariamente recalcular todas as declarações a cada frame.

Movimentos de câmera, por exemplo, não implicam alteração das especificações.

## 21. Atribuição de mappings entre Scenes

A seguinte operação é válida:

```python
detail.color = building.color
```

Ela materializa as declarações resolvidas de building e as registra localmente em detail.

Não estabelece um novo vínculo vivo.

O mesmo acontece com:

```python
detail.color = detail.color
```

As chaves resolvidas naquele momento tornam-se declarações locais.

Entretanto, isso não congela toda a herança.

Novas chaves adicionadas posteriormente às fontes ancestrais continuam sendo herdadas, desde que não tenham particularizações locais.

O comportamento é intencional e deve ser documentado, não corrigido como se fosse um defeito.

## 22. Questões encontradas na revisão independente

A implementação foi submetida a uma revisão pelo Claude, que relatou testes com modelos e entidades reais do IfcOpenShell.

Segundo esse relato:

- Entidades IFC funcionaram como chaves.
- Modelos IFC funcionaram como chaves.
- Entidades de arquivos distintos com o mesmo ID não colidiram.
- Geradores funcionaram como grupos de chaves.
- Modelos IFC não foram expandidos indevidamente em entidades.
- A resolução indexada correspondeu ao resultado esperado em 2.000 estruturas aleatórias submetidas a 40 operações cada.

Esses resultados foram relatados por outra IA e não reproduzidos independentemente pelo GPT com IfcOpenShell.

Além das questões de desempenho e materialização já documentadas, foram identificados dois pontos de atenção.

### Proteção contra erros de digitação

Atualmente:

```python
scene.backgroud = "blue"
```

Cria um atributo Python comum, sem efeito sobre as especificações da Scene.

Foi sugerida uma implementação de `__setattr__` em _Specs para restringir atributos públicos desconhecidos.

A proposta é interessante porque a atribuição é a principal forma de interação com a biblioteca.

Entretanto, uma guarda baseada apenas em `hasattr(type(self), name)` ainda permite sobrescrever métodos existentes.

A proteção precisa ser refinada antes de ser incorporada.

Também é necessário considerar se o usuário deverá poder criar atributos próprios em uma Scene.

Esta modificação ainda não está implementada nem definitivamente aprovada.

### Ordem de inicialização

Atualmente, Scene estabelece `_parent` e `style` antes de chamar `super().__init__()`, que inicializa `_declared`.

Isso funciona na implementação presente.

Poderá se tornar uma fragilidade quando setters passarem a disparar notificações de mudanças.

A ordem de inicialização deverá ser reconsiderada junto ao futuro sistema de notificações, evitando atualizações durante a construção incompleta de uma Scene.

Não constitui um erro funcional demonstrado atualmente.

## 23. Escopo deliberadamente adiado

Não antecipar as seguintes funcionalidades:

| Funcionalidade | Situação |
|---|---|
| State | Direção futura. |
| Namespace local | Não necessário atualmente. |
| Namespace resolved | Não necessário atualmente. |
| Descriptor cumulativo | Descartado por ora. |
| Adição e remoção especializada de modelos | Adiada. |
| Interpretação da hierarquia IFC | Adiada. |
| Viewport | Fora desta implementação. |
| Geometria | Fora desta implementação. |
| Câmeras | Fora desta implementação. |
| Seleção gráfica | Fora desta implementação. |
| Notificações de mudanças | Adiadas. |
| Atualização reativa do renderer | Adiada. |
| Agrupamento de alterações | Em aberto. |
| Cache e invalidação | Não implementar antecipadamente. |

A herança viva atualmente significa que novas consultas refletem mudanças nas fontes.

Não significa que exista um sistema de eventos capaz de atualizar automaticamente uma viewport.

## 24. Abordagens arquiteturais descartadas

Não reintroduzir sem uma justificativa concreta e uma nova discussão:

- Project como entidade pública obrigatória.
- View como entidade pública central.
- Scene herdando de Style.
- Scene sendo utilizável como Style.
- Herança entre DirectSpec e IndexedSpec.
- Uma classe Spec genérica apenas para eliminar pequenas duplicações.
- Acumulação automática dos modelos durante a derivação.
- Merge implícito na atribuição integral de mappings.
- Leitura exclusivamente local como comportamento padrão.
- Defaults materializados em todas as instâncias.
- Style padrão obrigatório.
- Retorno de None para chaves indexadas ausentes.
- Namespace público resolved.
- Interpretação do IFC dentro dos descriptors.

Muitas dessas alternativas já foram consideradas viáveis tecnicamente, mas descartadas em favor de maior clareza conceitual.

## 25. Orientações para continuidade agentiva

Ao trabalhar sobre a Rebimboca:

1. Inspecionar os arquivos reais antes de propor modificações.
2. Preservar a semântica da API consolidada.
3. Distinguir defeitos funcionais de decisões arquiteturais intencionais.
4. Não interpretar funcionalidades adiadas como requisitos imediatamente pendentes.
5. Evitar criar abstrações para necessidades hipotéticas.
6. Não introduzir dependências específicas do IFC nos descriptors.
7. Preferir mecanismos nativos do Python quando forem suficientes.
8. Explicitar consequências de mudanças sobre herança, armazenamento e API pública.
9. Testar alterações de comportamento, preferencialmente também com objetos reais do IfcOpenShell.
10. Não renomear classes, módulos ou atributos consolidados sem discutir previamente a necessidade.

O desenvolvedor deseja compreender e se apropriar da arquitetura do código. Soluções devem ser legíveis, explicáveis e compatíveis com um processo de aprendizagem, não apenas tecnicamente sofisticadas.

## 26. Síntese arquitetural

A arquitetura atual pode ser compreendida como uma sequência de responsabilidades:

```text
Usuário
    │
    │ declara
    ▼
Scene e Style
    │
    │ armazenam localmente
    ▼
_declared
    │
    │ resolução por _sources()
    ▼
DirectSpec / IndexedSpec / _BoundMap
    │
    │ fornecem declarações resolvidas
    ▼
Futura interpretação do estado
    │
    │ interpreta o contexto IFC
    ▼
Futuro renderer
    │
    │ materializa
    ▼
Representação arquitetônica
```

A implementação atual termina na resolução das declarações.

Seu valor está em estabelecer um núcleo pequeno, coerente e suficientemente expressivo para sustentar as próximas etapas de desenvolvimento.

**Escrever é declarar. Ler é resolver. Remover é deixar herdar. Interpretar será uma responsabilidade adicional.**

A complexidade deve permanecer na biblioteca, enquanto a expressão do arquiteto deve permanecer natural na API.
