# Rebimboca — Considerações sobre a revisão arquitetural

A análise confirma que o núcleo implementado corresponde, em grande parte, às decisões arquiteturais registradas no mapa de contexto.

Os testes com entidades IFC reais são especialmente relevantes, pois verificam pressupostos que sustentaram diversas decisões de implementação.

Entretanto, é importante distinguir quatro categorias:

- Defeitos funcionais.
- Melhorias de infraestrutura.
- Limitações intencionais.
- Novas decisões de API.

Nem todas as oportunidades identificadas precisam ser resolvidas imediatamente.

## 1. Testes automatizados

Concordo integralmente com a necessidade de transformar as afirmações do mapa de contexto em testes executáveis.

O sistema de Specs possui uma implementação relativamente pequena, mas uma semântica consideravelmente rica. Alterações aparentemente inocentes podem modificar o comportamento da herança.

Os testes devem proteger sobretudo os contratos arquiteturais, não detalhes circunstanciais da implementação.

Consideraria prioritários:

- Precedência entre fontes.
- Style de uma derivada prevalecendo sobre declarações locais da ancestral.
- Alterações em Styles compartilhados.
- Substituição de Styles vinculados.
- Herança dos Styles ancestrais quando não existe Style próprio.
- Distinção entre ausência, False e None.
- Remoção idempotente de declarações.
- Substituição integral de mappings locais.
- Consultas e atribuições coletivas.
- Herança e substituição dos modelos.
- Materialização de mappings provenientes de outras Scenes.
- Funcionamento de um _BoundMap previamente obtido após alterações nas fontes.
- Utilização de entidades e modelos IFC como chaves.

Também considero interessante distinguir testes da infraestrutura declarativa, que não precisam de IfcOpenShell, de testes de integração com objetos IFC reais.

A adoção de pytest é razoável, mas não obrigatória. A biblioteca padrão já oferece unittest.

O ponto fundamental é estabelecer contratos verificáveis.

## 2. Style de uma Scene derivada prevalecendo sobre o pai

Esse comportamento é deliberado.

Considere:

```python
maquette = bim.Style(background="white")
technical = bim.Style(background="gray")

building = bim.Scene(arch, style=maquette)
building.background = "blue"

detail = building.derive(style=technical)
```

O resultado esperado é:

```python
building.background  # "blue"
detail.background    # "gray"
```

A precedência não é definida globalmente pela natureza da fonte — declaração local versus Style —, mas pela proximidade da fonte em relação à Scene consultada.

A ordem é:

```text
Detail
Style de Detail
Building
Style de Building
Default
```

Isso permite que o usuário redefina a expressão visual de uma Scene derivada por meio de um Style, sem precisar conhecer individualmente todas as declarações de suas ancestrais.

Se todas as declarações locais de todas as Scenes prevalecessem sobre os Styles, a aplicação de um Style em uma derivada poderia produzir resultados consideravelmente menos previsíveis.

Portanto, concordo com a necessidade de documentar e testar esse conflito, mas não de alterar sua resolução.

## 3. Impossibilidade de interromper a herança de Styles ancestrais

Não considero isso necessariamente uma lacuna arquitetural.

A Scene derivada não herda apenas determinadas categorias de informações. Ela herda a especificação de representação construída pelas suas fontes.

```python
detail = building.derive(style=None)
```

Significa que Detail não possui um Style diretamente vinculado. Não significa que Detail interrompe a herança de declarações provenientes dos Styles ancestrais.

Essa distinção é importante.

Introduzir uma operação para ignorar exclusivamente os Styles ancestrais significaria estabelecer uma nova política de resolução.

Por exemplo:

- Herda declarações locais, mas não Styles.
- Herda modelos, mas não características visuais.
- Herda determinados atributos, mas não outros.

Todas essas possibilidades são tecnicamente viáveis, mas modificam o modelo de derivação.

Atualmente, a derivação possui uma regra bastante simples: aquilo que não foi particularizado continua sendo recebido das fontes ancestrais.

Se o usuário desejar uma Scene completamente independente, mas com os mesmos modelos, já poderá escrever:

```python
raw = bim.Scene(*building.models)
```

Essa Scene não receberá as declarações de Building. Evidentemente, também não manterá um vínculo vivo com seus modelos.

Caso futuramente exista uma necessidade concreta de preservar determinadas relações de herança e interromper outras, poderemos discutir mecanismos específicos.

Por enquanto, considero preferível preservar a simplicidade da derivação.

## 4. Validação dos parâmetros nomeados

A observação sobre a redação do documento está correta.

O texto deve ser corrigido para:

> Os nomes dos parâmetros fornecidos em `**specs` são verificados contra os descriptors definidos na classe. Somente atributos associados a DirectSpec ou IndexedSpec são admitidos nessa inicialização.

Isso não significa que os valores sejam validados como instâncias desses descriptors.

Existe ainda uma pequena ressalva à própria análise: na implementação atual, `Scene(background=DirectSpec("white"))` pode ser aceito, pois DirectSpec não valida semanticamente o valor atribuído.

A operação não é semanticamente apropriada, mas sua rejeição ainda não está implementada.

É importante distinguir comportamento atualmente aceito pelo código de comportamento pretendido pela API.

## 5. Proteção contra erros de digitação

Concordo que este é provavelmente o problema mais relevante da implementação atual para a experiência do usuário.

A Rebimboca utiliza atribuições como principal instrumento de interação.

```python
scene.backgroud = "blue"
```

Não produzir erro nem efeito visual constitui um modo de falha particularmente inconveniente.

A proposta de restringir atribuições públicas a DirectSpec, IndexedSpec e properties é mais adequada que a verificação anterior baseada exclusivamente em hasattr.

```python
def __setattr__(self, name, value):
    if name.startswith("_"):
        return object.__setattr__(self, name, value)

    attr = getattr(type(self), name, None)

    if isinstance(attr, (DirectSpec, IndexedSpec, property)):
        return object.__setattr__(self, name, value)

    raise AttributeError(
        f"{type(self).__name__} has no writable attribute {name!r}"
    )
```

Essa abordagem também protege os métodos contra substituições acidentais.

Entretanto, ela estabelece uma política de extensibilidade: Scenes e Styles deixam de aceitar atributos públicos arbitrários.

Minha recomendação é adotar essa restrição, mediante aprovação do desenvolvedor.

Não introduziria agora um mecanismo de escape para atributos personalizados. Isso resolveria uma necessidade ainda não demonstrada.

Também manteria as mensagens de erro em inglês, conforme o restante da implementação.

## 6. Detecção de grupos de chaves

A identificação de que `dict.keys()` não funciona é pertinente.

Entretanto, discordo da solução proposta de interpretar automaticamente objetos não hasháveis como grupos.

A hashabilidade responde se um objeto pode atuar como chave de uma estrutura baseada em hashing. Ela não responde se aquele objeto representa uma coleção de entidades.

Um objeto não hashável pode:

- Representar uma entidade individual.
- Não ser iterável.
- Ser iterável por razões completamente diferentes de uma seleção.
- Representar uma coleção aninhada.
- Possuir uma semântica própria de igualdade.

O próprio problema que motivou `_GROUPS` demonstra o risco de inferir a intenção do usuário a partir de propriedades técnicas genéricas dos objetos.

A regra atual é deliberadamente explícita.

```python
_GROUPS = (
    list,
    tuple,
    set,
    frozenset,
    Iterator,
)
```

Uma extensão mais conservadora seria acrescentar `KeysView`, de `collections.abc`, caso se deseje oferecer suporte às views de chaves de mappings.

```python
from collections.abc import Iterator, KeysView

_GROUPS = (
    list,
    tuple,
    set,
    frozenset,
    Iterator,
    KeysView,
)
```

Outros tipos poderiam ser incorporados conforme necessidades concretas.

O objetivo não deve ser reconhecer o maior número possível de coleções, mas reconhecer inequivocamente aquelas que representam grupos para a API da Rebimboca.

Não utilizaria hashabilidade como mecanismo de classificação.

## 7. Validação dos modelos

Concordo com a distinção entre validações estruturais e validações de domínio.

Entretanto, é necessário considerar onde essa validação deve acontecer.

Atualmente:

```python
models = DirectSpec(())
```

DirectSpec é uma infraestrutura genérica. Não deve conhecer IfcOpenShell.

Validar os modelos apenas durante `Scene.__init__()` seria insuficiente, pois o usuário também pode escrever:

```python
scene.models = (arch, structure)
```

Portanto, a validação precisa contemplar a criação e as atribuições posteriores.

Isso pode futuramente justificar um mecanismo genérico de validação nos descriptors, uma especialização ou uma infraestrutura pertencente à Scene.

Não escolheria antecipadamente nenhuma dessas alternativas.

Também separaria três questões:

| Questão | Natureza |
|---|---|
| Aceitar somente modelos IFC | Contrato de tipo. |
| Aceitar somente determinada estrutura de coleção | Contrato de armazenamento. |
| Eliminar ou rejeitar modelos duplicados | Política de composição. |

A terceira não é necessariamente consequência das duas primeiras.

Considero a validação importante antes de integrar a extração geométrica, mas não introduziria uma infraestrutura genérica de validadores exclusivamente para atender models sem antes estudar como as demais especificações serão validadas.

## 8. Proveniência das declarações

A ausência de uma consulta de proveniência é real.

Entretanto, não é evidente que uma nova infraestrutura seja necessária neste momento.

Para DirectSpec, descobrir a origem é relativamente simples.

Para IndexedSpec, cada chave pode possuir uma origem diferente.

Uma solução futura precisará distinguir:

- Scene local.
- Style diretamente vinculado.
- Scene ancestral.
- Style ancestral.
- Default.
- Ausência de declaração.

Também precisará evitar duplicar a própria lógica de resolução, pois uma divergência entre o valor resolvido e a origem informada seria particularmente problemática.

A proveniência poderá ser bastante útil para depuração, inspeção e futuras ferramentas de exploração.

Não a considero, entretanto, uma prioridade equivalente aos testes automatizados ou à proteção contra erros de digitação.

Manteria essa possibilidade registrada até que a necessidade se manifeste.

## 9. Identidade de _BoundMap

Concordo com a observação.

```python
scene.color is scene.color  # False
```

Cada acesso pode produzir um novo objeto intermediário.

Isso não implica cópia ou duplicação das declarações.

```python
colors = scene.color

scene.color[wall] = "red"

colors[wall]  # "red"
```

O objeto permanece vinculado à instância e ao descriptor, consultando dinamicamente suas fontes.

A identidade estável de _BoundMap não é um requisito arquitetural.

Criar um cache de objetos intermediários exclusivamente para garantir identidade introduziria armazenamento adicional sem benefício demonstrado.

Documentaria o comportamento, mas não alteraria a implementação.

## 10. Rascunhos e higiene do repositório

Concordo com a necessidade de distinguir claramente implementações atuais de experimentações anteriores.

A pasta examples deve apresentar exemplos compatíveis com a API vigente.

Caso os rascunhos ainda possuam valor histórico ou didático, podem ser preservados em um espaço explicitamente identificado como experimental ou histórico.

Não devem ser tratados como implementações alternativas atualmente válidas.

A decisão entre mover ou eliminar esses arquivos pertence ao desenvolvedor.

## 11. Uma consideração adicional: Scene como contexto

Uma reflexão posterior ao mapa de contexto reforçou a decisão de não implementar acumulação automática de modelos.

Na prática, adicionar e remover modelos pode produzir resultados visuais semelhantes aos de exibir e ocultar esses modelos.

Entretanto, são operações conceitualmente distintas.

```python
scene.models = (arch, structure)
```

Estabelece o universo de informações disponíveis.

```python
scene.visible[structure] = False
```

Particulariza a representação desse universo.

O fluxo de trabalho recomendado pode ser:

```python
building = bim.Scene(arch, structure, electrical)

maquette = building.derive()
technical = building.derive()

maquette.visible[structure] = False
maquette.visible[electrical] = False

technical.visible[electrical] = False
```

A Scene inicial funciona como um contexto compartilhado, enquanto as derivadas experimentam diferentes formas de representá-lo.

Isso permite que a Scene raiz desempenhe o papel conceitual de um projeto sem a necessidade de introduzir uma entidade Project.

O conceito de projeto emerge da organização do trabalho, não de uma obrigação arquitetural da biblioteca.

Essa perspectiva reduz a prioridade de métodos especializados para adicionar e remover modelos.

Também reforça a separação entre contexto e representação.

Importante: a interpretação gráfica das declarações de visibilidade de modelos inteiros ainda deverá ser implementada. Atualmente, o sistema de Specs apenas registra e resolve essas declarações.

## 12. Redundância entre propriedades e métodos

Também foi discutida a possibilidade de oferecer métodos como:

```python
scene.hide(walls)
scene.unhide(walls)
```

A preferência atual é não introduzi-los.

As operações fundamentais já são expressas por:

```python
scene.visible[walls] = False
scene.visible[walls] = True
del scene.visible[walls]
```

Essas três expressões distinguem ocultação, exibição explicitamente declarada e restabelecimento da herança.

A introdução de hide e unhide poderia criar um vocabulário operacional paralelo ao declarativo, sem acrescentar capacidades.

A direção preferida é reservar métodos para ações e propriedades para declarações.

Isso não constitui uma proibição absoluta de métodos de conveniência futuros, mas estabelece um critério para sua introdução.

## 13. Recomendações e prioridades

| Proposta | Avaliação |
|---|---|
| Testes automatizados | Prioridade alta. |
| Documentar conflitos de precedência | Aprovar. |
| Interromper herança de Styles ancestrais | Não implementar atualmente. |
| Corrigir redação do mapa | Aprovar. |
| Restringir atribuições públicas desconhecidas | Recomendar, mediante aprovação. |
| Detectar grupos por hashabilidade | Não aprovar. |
| Acrescentar suporte explícito a KeysView | Considerar. |
| Validar models | Discutir junto à integração IFC. |
| Introduzir infraestrutura de proveniência | Adiar. |
| Garantir identidade estável de _BoundMap | Não implementar. |
| Documentar identidade de _BoundMap | Aprovar. |
| Expor resolved() publicamente | Não implementar. |
| Organizar rascunhos | Recomendar, mediante aprovação. |

A afirmação de que todas essas propostas preservam integralmente a API precisa ser relativizada.

Restringir atributos, ampliar as categorias de grupos e validar modelos são decisões que modificam o conjunto de operações aceitas pela biblioteca. Podem ser melhorias desejáveis, mas não são exclusivamente refatorações internas.

## 14. Consideração final

O núcleo atual não apresenta, segundo as verificações relatadas, problemas que exijam uma revisão de sua arquitetura fundamental.

Minha recomendação é consolidar seu comportamento por meio de testes, proteger os modos de interação mais importantes e evitar que a infraestrutura declarativa continue crescendo antes de sua integração com a representação gráfica.

A próxima etapa deverá fornecer informações concretas sobre quais limitações realmente importam.

A Rebimboca não tem como produto final um sistema sofisticado de configuração. Seu produto é a representação arquitetônica programável.

O sistema de Specs deve continuar pequeno o suficiente para servir a esse propósito, sem se tornar um projeto independente dentro da biblioteca.

**Escrever é declarar. Ler é resolver. Remover é deixar herdar.**
