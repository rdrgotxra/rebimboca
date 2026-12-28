# Rebimboca

*A tiny Python library for exploring the beauty and complexity of BIM.*

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.
Para uma visão ampla das possibilidades, veja o [tutorial](TUTORIAL.md).
Para acompanhar a API até os módulos, veja o [mapa da arquitetura](ARCHITECTURE.md).

## Uma API para scripts, console e Marimo

Use `import rebimboca as bim` nos três ambientes. `vista.show()` usa
o backend escolhido pelo rendercanvas. No desktop abre uma janela.
No Marimo devolve um widget. Para fornecer seu próprio canvas use
`vista.present(canvas)`. Para obter pixels use `vista.render()`; para
gravar um PNG use `vista.save("vista.png", size=(1200, 800))`.

## Primeira vista no console

Com Python 3.15 e Poetry, na raiz do repositório, execute

```sh
poetry install
poetry run rebimboca
```

No console, substitua o caminho pelo do seu arquivo IFC. O console já
importa a Rebimboca como `bim` e o IfcOpenShell como `ifc`.

```python
modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo, name="Arquitetura")
vista.show()

paredes = modelo.by_type("IfcWall")
vista.layers = bim.presets.ghost @ paredes
```

Em um script comum, importe as duas bibliotecas explicitamente.

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
paredes = modelo.by_type("IfcWall")
vista = bim.View(
    source=modelo, name="Arquitetura", layers=bim.presets.ghost @ paredes
)
vista.show()
```

As paredes ficam translúcidas. Experimente trocar o destaque com a
janela aberta.

```python
vista.layers = bim.Display(color="tomato") @ paredes
del vista.layers
```

A `View` escolhe quais elementos entram (`source`) e quais camadas compõem
a representação (`layers`). `Style` reúne camadas para reutilizá-las.

## Aparência inicial

As vistas usam `bim.presets.default` como base, com fundo cinza-azulado
claro e as aparências do IFC. Use `vista.layers` para a representação de
trabalho e para estudos temporários.

```python
papel = bim.Environment(name="Papel", background="ivory")
vista.layers = papel
outra = bim.View(source=modelo, name="Outra", layers=papel)

vista.layers = bim.Environment(papel, background="white")  # Variação local
papel.background = "gray"  # Muda o fundo de quem ainda o herda
vista.layers = papel, bim.Display(color="tomato") @ paredes
vista.layers = papel  # Volta a acompanhar o fundo compartilhado
del vista.layers  # Volta ao padrão da Rebimboca
```

Sem atribuição, `vista.layers` vale `None`. A vista usa
`bim.presets.default` como base. Para iniciar um estudo, atribua por exemplo
`vista.layers = bim.Display(opacity=0.5)`. Para removê-lo, use
`vista.layers = None` ou `del vista.layers`.

A atribuição preserva a identidade do objeto. Com um `Environment`
atribuído diretamente, editar `vista.layers.background` pode afetar
outras vistas. Para limitar a mudança a esta vista, crie uma definição local:

```python
ajustes = bim.Environment(papel)
vista.layers = ajustes
ajustes.background = "black"  # Local, porque ajustes é seu
```

A leitura de um atributo mostra apenas a declaração local.
Se `filho = bim.Environment(papel)`, então `filho.background` vale `None`,
`filho.declared` vale `{}`, `filho.bases` vale `(papel,)` e
`filho.resolve()` inclui o fundo herdado.

`None` significa ausência de declaração local. `bim.Environment(papel, background=None)`
herda o fundo de `papel`. Depois da criação, `filho.background = None` equivale a
`del filho.background`. Se o valor vier de `dict.get()`, uma chave ausente pode
remover uma declaração existente.

`vista.resolve(None)` e `vista.explain(None)` consultam a vista inteira,
assim como as chamadas sem argumento. Para consultar um elemento, passe-o
explicitamente.

## Composição

`vista.layers` aceita `Style`, `Display`, `Environment`, `Material`,
restrições ou uma tupla plana dessas contribuições. Experimente na vista e depois passe
as mesmas regras a `Style` para dar um nome e um fundo ao estudo:

```python
argila = bim.Material(color="ivory", opacity=1, shading="flat")
vidro = bim.Material(color="lightblue", opacity=0.3)
janelas = modelo.by_type("IfcWindow")
pilares = modelo.by_type("IfcColumn")

vista.layers = argila
regras = argila, vidro @ janelas, bim.presets.highlight @ pilares
vista.layers = regras
fundo = bim.Environment(background="white")
maquete = bim.Style(fundo, *regras, name="Maquete")
vista.layers = maquete
vidro.opacity = 0.5
```

`maquete.layers` é uma tupla fixa na ordem escrita. `Style` não tem
`declared` nem settings. Para substituir uma camada, recomponha o estudo.
Edições em `vidro` alcançam todos os usos. `Display`, `Environment` e
`Material` aceitam bases da própria família, inclusive restrições para
`Display` e `Material`. `Environment` é global e rejeita `@`.
`maquete.resolve()` inclui as declarações irrestritas, inclusive o fundo.
`maquete.resolve(elemento)` considera as restrições e omite o fundo.
Em `maquete @ paredes`, as camadas globais são ignoradas.

A última declaração aplicável vence por propriedade em cada domínio.
`Display.color` e `Display.opacity` prevalecem sobre os acabamentos em
qualquer posição. Comente uma linha para retirar uma intervenção.

```python
maquette = bim.Style(bim.Environment(background="ivory"), name="Maquette")
vista.layers = (
    maquette,
    bim.presets.ghost @ paredes,
    # bim.presets.highlight @ portas,
)

azul = bim.Display(color="blue")
geral = bim.Display(azul @ paredes, opacity=0.5)  # Opacidade geral
local = bim.Display(azul, opacity=0.5) @ paredes  # Só nas paredes
vista.layers = local
```

A vista mantém a própria tupla. Mesmo com uma única entrada, `(maquette,)`
continua sendo uma tupla. Para variar o fundo, use
`vista.layers = maquette, bim.Environment(background="white")`.
Para reutilizar uma tupla de regras, use `bim.Style(*regras)`.
As definições continuam compartilhadas em ambos os casos.

`@` cria uma restrição imutável. Em
`regra = azul @ paredes`, `regra.source` e `regra.style` apontam para `azul`.

Consulte `local.selection()` para ver os elementos atuais. Para mudar a
opacidade só nesta vista e manter a seleção vinculada, use

```python
vista.layers = bim.Display(azul, opacity=0.3) @ local.selection
```

Para acrescentar uma intervenção a uma tupla de regras, use
`vista.layers = (*regras, estudo)`. Em células reativas, componha sempre a partir
de uma base estável. Use `vista.resolve(elemento)` para consultar as
propriedades do padrão e do estilo, sem o realce do cursor.

### Migração da API anterior

| Antes | Agora |
|---|---|
| `View(style=estudo)` e `vista.style` | `View(layers=estudo)` e `vista.layers` |
| `Style(color="red")` | `Display(color="red")` |
| `Style(base, background="white")` | `Style(base, Environment(background="white"))` |
| `Style.sources` | `Style.layers` |
| `Material.sources` | `Material.bases` |

## Contexto e transparência

```python
ghost = bim.presets.ghost
vista.layers = ghost @ entorno
vista.layers = bim.Style(ghost, bim.Display(selectable=True)) @ entorno
vista.layers = bim.Display(opacity=0.25) @ entorno
```

O primeiro estudo substitui os acabamentos por uma silhueta clara sem
iluminação. O clique atravessa o contexto. O segundo permite selecioná-lo.
No terceiro, as superfícies preservam seus acabamentos e a transparência
pode se acumular.

O preset usa uma máscara Bayer do pygfx com cobertura de 25%. Todos os
elementos compartilham o padrão em coordenadas de tela. Com o mesmo tom
e opacidade, as sobreposições mantêm o mesmo peso. Superfícies opacas à
frente ocultam o contexto. O padrão pode ficar visível conforme a escala
de renderização. As divisões internas perdem contraste. A máscara não
simula vidro nem ordena camadas translúcidas de cores diferentes.

## Seleção

Clique para selecionar, use Shift + clique para adicionar ou retirar
elementos e clique no fundo para limpar. As vistas usam `bim.selection` como
cursor padrão. A cor do realce prevalece sobre a do estilo.

```python
bim.presets.selected.color = "cyan"
vista.layers = bim.Display(color="tomato") @ bim.selection()
bim.selection.set()  # Limpa a seleção e revela a cor do estilo
```

Use `selectable=False` num `Display` para impedir que o clique do mouse
atinja esses elementos. O clique atravessa e pode selecionar o que
estiver atrás. A seleção programática continua funcionando e recebe o
realce normal. Por padrão, os elementos são selecionáveis, e estilos
superiores podem restaurar `selectable=True`.

```python
estudo = bim.Display(selectable=False) @ paredes
vista.layers = estudo
vista.layers = estudo, bim.Display(selectable=True) @ portas
bim.selection.set(paredes)  # Seleção programática continua válida
```

Crie uma `Selection` para vincular apenas algumas vistas.

```python
cursor = bim.Selection()
planta = bim.View(source=modelo, name="Planta", selection=cursor)
detalhe = bim.View(name="Detalhe", source=cursor, selection=cursor)
cursor.set(paredes)
cursor.set()  # Limpa apenas esse grupo
```

`@ cursor()` fixa o conjunto atual. `@ cursor` acompanha os próximos
cliques, inclusive em outra vista. `vista.selection` identifica o cursor.
O parâmetro opcional `on_change` recebe um `frozenset` a cada mudança,
mesmo se alguma apresentação falhar ao atualizar. Todas as apresentações
de uma vista compartilham o cursor. Use `len(vista.selection())` para
conferir o número de selecionados. Para isolar um
painel passe `selection=bim.Selection()`. Limpe o cursor ao abandonar
um modelo se ele ainda contiver entidades daquele arquivo.

## Apresentações e Marimo

No Marimo, crie a vista e o widget em uma célula estável. Chamadas
sucessivas de `show()` reutilizam o widget até seu fechamento. O tamanho
é aplicado na criação.

```python
import rebimboca as bim

planta = bim.View(source=modelo, name="Planta")
planta.show(size=(640, 480))
```

Em uma aplicação com canvas próprio, guarde a apresentação retornada.
Para instalar somente o núcleo a partir deste repositório, use
`poetry install --only main`. Acrescente `-E console` ou `-E marimo`
para instalar as dependências opcionais.

```python
import rebimboca as bim

planta = bim.View(source=modelo, name="Planta")
detalhe = bim.View(name="Detalhe", source=paredes)
painel = planta.present(canvas)
```

Sem `vista.camera`, cada apresentação tem sua câmera livre e controles
próprios, com enquadramento automático. `painel.view = detalhe` troca a vista
e reenquadra o conteúdo no mesmo canvas. `painel.close()` fecha esse canvas.
`planta.close()` fecha todas as apresentações ainda ligadas à planta. O
ambiente controla o loop de eventos.

## Câmera

Uma `Camera` é uma declaração de POV e projeção em coordenadas de mundo
(IFC), independente de canvas e apresentações:

```python
camera = bim.Camera(
    "perspective",
    position=(8, -8, 6),
    target=(0, 0, 2),
    up=(0, 0, 1),
    fov=45,
    zoom=1,
)
vista.camera = camera
outra_vista.camera = camera  # compartilha o mesmo POV
camera.look_at((0, 0, 0))  # atualiza as duas vistas
vista.camera = None  # volta à câmera livre da apresentação
```

A projeção pode ser `"orthographic"` ou `"perspective"`, escolhida na
criação. Para ortográfica, use `width`, `height`, `zoom` e opcionalmente
`depth_range`; para perspectiva, `fov`. A câmera expõe `position`, `target`,
`up`, `pov`, `look_at`, `set_pov`, `get_state`/`set_state` e os métodos
`show_object`, `show_pos` e `show_rect` do pygfx. `camera.pygfx` dá acesso
avançado ao objeto subjacente, sem notificação automática se ele for mutado
diretamente.

Uma câmera atribuída é autoritativa: não é reenquadrada automaticamente ao
abrir a vista, mudar a fonte ou chamar `render()`. Views e apresentações que
compartilham a mesma `Camera` são sincronizadas quando o POV muda pelo código
ou pelo OrbitController. Remover a câmera (`vista.camera = None` ou
`del vista.camera`) devolve cada apresentação à sua câmera livre local.

No [exemplo Marimo](examples/ifc_marimo.py), ajuste o caminho do IFC
e execute `poetry run marimo edit examples/ifc_marimo.py`. As células
que criam as apresentações independem do slider. A célula de efeito
recompõe `vista.layers` a partir da base sem acumular estudos. Feche as
apresentações antes de substituir a célula que as criou.

## Compor o conteúdo da vista

`vista.source` é uma expressão vinculada. Chame `vista.source()` para
capturar os membros atuais em um `frozenset`. A expressão aceita operações
com entidades, listas, tuplas, geradores, arquivos, consultas e cursores.

```python
terreno = modelo.by_type("IfcSite")
edificio = vista.source - terreno
argila = bim.Material(color="ivory")
vista.layers = argila @ edificio
detalhe = bim.View(source=edificio)
```

A regra deixa o terreno fora da intervenção. Para remover o terreno da
própria vista, use `vista.source -= terreno`. Essa edição substitui apenas
a fonte dessa vista. O detalhe continua seguindo as entradas da expressão
anterior. Use `len(vista.source)`, `elemento in vista.source` ou percorra
a expressão diretamente. Para comparar conjuntos use `vista.source() == alvos`
quando `alvos` for um conjunto.

### Excluir a seleção atual do modelo

```python
vista.source = modelo - bim.selection()
bim.selection.set()
```

A exclusão conserva os elementos selecionados no momento da chamada.
Limpar o cursor não os traz de volta. O modelo continua vinculado a
`bim.update(modelo)`. Para acompanhar também os próximos cliques, use
`modelo - bim.selection`. Para preservar um recorte existente da vista,
use `vista.source -= bim.selection()`.

A chamada `()` captura apenas aquele operando. Com dois resultados
capturados, `vista.source() - bim.selection()` devolve outro conjunto
imutável. Os operadores `-`, `&` e `|` também aceitam entidades e coleções.
Entre dois objetos externos, como duas listas, valem as regras de Python.

## Compor seleções

```python
foco = bim.Selection()
recorte = foco & paredes
detalhe = bim.View(source=recorte)
geral = bim.View(source=modelo, layers=bim.presets.highlight @ recorte)
foco.set(paredes)
```

A expressão acompanha o cursor. Como fonte, ela atualiza o conteúdo de
`detalhe` imediatamente. Como restrição, ela é avaliada ao resolver o estilo.
Se for consultar muitos elementos em um laço, capture `atuais = recorte()`
uma vez antes do laço. Cada chamada independente pode recalcular o conjunto.
O frozenset capturado preserva aquele instante. Durante uma consulta isolada,
`vista.resolve(elemento)` testa apenas os candidatos relevantes nas
expressões de seleção. O desenho compartilha a avaliação dos conjuntos
completos durante a passagem.

## Compartilhar uma consulta

Passe uma função sem argumentos a `source` ou `@` para manter
a consulta vinculada. Passe o resultado da chamada para fixar os elementos.

```python
def paredes_atuais():
    return modelo.by_type("IfcWall")


detalhe = bim.View(name="Detalhe", source=paredes_atuais)
regra = bim.presets.ghost @ paredes_atuais
geral = bim.View(source=modelo, name="Geral", layers=regra)
fixa = bim.View(name="Fixa", source=paredes_atuais())

bim.update(paredes_atuais)  # Reavalia os vínculos e preserva fixa
```

Cada uso direto avalia a função na criação. Em uma mesma atualização,
a Rebimboca executa a função uma única vez. Para compartilhar também a
avaliação inicial, use `bim.View(source=regra.selection)`. Leia o resultado
armazenado com `regra.selection()` ou `detalhe.source()`.

Use a mesma função ao consultar ou atualizar seus vínculos. Redefinir uma
função cria outro objeto. A Rebimboca reconhece os vínculos explícitos,
sem inspecionar o código de outras funções. Se uma entrada reúne várias
consultas, atualizar uma delas reavalia a entrada inteira.

Use `bim.update(regra)` para atualizar um estudo sem vista. Para atualizar
também a geometria após editar o IFC, use `bim.update(detalhe, geral)`.

Com `bim.update()`, todas as consultas vivas são reavaliadas.
`bim.update(modelo)` limita a invalidação geométrica ao arquivo indicado
e também reavalia todas as consultas. Para limitar as consultas, passe
uma vista ou função. Vistas que compartilham dados alterados podem ser
atualizadas juntas. Nenhuma dessas operações relê o disco.

## Inspecionar o trabalho em andamento

```python
papel = bim.Environment(
    name="Papel",
    description="Fundo marfim para a prancha",
    background="ivory",
)
estudo = bim.Style(papel, bim.presets.ghost @ paredes)
planta = bim.View(
    source=modelo,
    name="Planta",
    description="Pavimento térreo com paredes em ghost",
    layers=estudo,
)

print(planta)
assert planta.layers is estudo
```

Guarde vistas e estilos em variáveis ou em um dicionário Python.
`name` identifica a vista na janela e `description` registra sua intenção.
Para inspecionar o estudo no console, use `print(planta)`,
`print(planta.layers)` e `planta.selection()`.

`vista.explain()` investiga o fundo. Para um elemento, `resolved` mostra
as declarações sem realce e `presented` inclui a seleção. Em `decisions`,
a primeira declaração de cada propriedade vence. A consulta não executa
funções de material nem calcula a cor final dos pixels.

## Geometria e materiais

A vista só solicita a geometria dos elementos visíveis. Um elemento
oculto ou com opacidade zero continua na vista e pode ser selecionado
programaticamente. Ao revelá-lo pela primeira vez, a Rebimboca pode
precisar triangulá-lo.
As vistas de um mesmo arquivo compartilham as geometrias já preparadas.

### Compor acabamentos

`Material` descreve uma superfície. `Style` distribui acabamentos e `Display` pode
sobrepor uma cor ou opacidade de estudo. Por exemplo, para destacar os
vidros das janelas de um modelo aberto em `modelo`, selecione primeiro os
acabamentos pelo vocabulário do próprio arquivo.

```python
janelas = modelo.by_type("IfcWindow")
vidros = [
    s
    for s in modelo.by_type("IfcSurfaceStyle")
    if "vidro" in (s.Name or "").lower()
]
argila = bim.Material(color="ivory", shading="flat")
vidro = bim.Material(color="lightblue", opacity=0.3, blend="weighted_blend")
regra = vidro @ janelas @ vidros
papel = bim.Style(argila, regra, bim.Environment(background="white"))
vista = bim.View(source=modelo, layers=papel)
```

Para distribuir um material pelo nome exato do acabamento, use
`vidro @ "Vidro claro"`. A comparação usa `IfcSurfaceStyle.Name`,
distingue maiúsculas e inclui todos os arquivos da vista. Para limitar
a aplicação, use `vidro @ janelas @ "Vidro claro"` ou passe a própria
entidade de superfície. A string não é uma consulta IFC e não procura
nomes de produtos ou de materiais construtivos. Sem correspondência,
a regra não altera o acabamento.

O vidro herda `flat`. Usar `bim.Material(argila, regra)` como fonte
produz o mesmo desenho e permite editar o composto. `vista.layers = regra`
mantém o IFC onde a regra não se aplica. Editar
`vidro.opacity` atualiza todas as vistas ligadas. Para uma leitura por
superfície, consulte `vista.explain(janela, surface=superficie)["appearance"]`.
Com uma entidade IfcSurfaceStyle, `original` mostra cor e opacidade de
origem, `resolved` mostra as declarações materiais aplicáveis e `effective`
inclui as intervenções da vista e o realce da seleção. A consulta aceita
o par informado sem triangular para verificar se a superfície pertence
ao elemento. O resultado descreve as propriedades enviadas ao renderer,
antes de iluminação e sobreposição de pixels.

`Material` aceita `color`, `opacity`, `shading` (`smooth` ou `flat`),
`side` (`front`, `back` ou `both`) e `blend` (`auto`, `solid`, `blend`,
`weighted_blend`, `dither` ou `bayer`). A cor e a opacidade ausentes vêm da superfície
IFC. Assim, `bim.Material(shading="flat")` mantém o vidro translúcido.
Para uma maquete branca e opaca, declare `bim.Material(color="white",
opacity=1)`. O sombreamento padrão é suave e mostra os dois lados.
Sem `blend` explícito, usa
`weighted_blend` quando translúcida e `auto` nos demais casos.

`Display.color` e `Display.opacity` substituem os respectivos valores do
acabamento independentemente da ordem entre estilo de estudo e material.
A opacidade ainda pode acumular entre superfícies. Para um contexto de
cobertura uniforme, veja `bim.presets.ghost` e os [experimentos](benchmarks/README.md).

`argila.pygfx` constrói uma cópia gráfica independente a cada leitura.
Um composto que contém restrições exige resolução contextual e rejeita
`.pygfx`. Na migração de `Style(material=m)`, use `Style(m)` ou atribua
`m` diretamente à vista. Para uma tupla use `Style(*regras)`. Converta
uma tabela de acabamentos em `tuple(m @ s for s, m in tabela.items())`. Instâncias
pygfx e funções intérpretes são rejeitadas na atribuição.
Veja os [limites da composição](ARCHITECTURE.md#7-materiais-e-contexto).

## Extensões para hosts e plugins

Você não precisa criar subclasses para usar a Rebimboca. Esta
seção é para quem publica um host, material ou plugin com novas
propriedades. Um plugin deve preferir expor objetos prontos ou presets,
para que o usuário final não precise instanciar a subclasse.

Para propriedades por elemento, declare `Setting`s em uma subclasse de
`Display`. Para propriedades globais, use `Environment` e o escopo `"view"`.

```python
class SectionDisplay(bim.Display):
    line_width = bim.Setting(
        float,
        "element",
        default=1.0,
        doc="Espessura da linha no host.",
    )
    hatch = bim.Setting(
        str,
        "element",
        default="solid",
        doc="Padrão de hachura no host.",
    )


estudo = SectionDisplay(line_width=2.5, hatch="diagonal")
estudo.resolve(parede)  # {"line_width": 2.5, "hatch": "diagonal"}
```

Um `Setting` customizado só muda algo quando existe um consumidor que
leia `view.resolve(elemento)` ou `view.resolve()` para settings de vista.
A `Presentation` padrão interpreta apenas os settings nativos (`visible`,
`selectable`, `opacity`, `color` e `background`) e as fontes materiais; um host
customizado pode interpretar `hatch`, por exemplo.

`Setting` guarda o tipo ou validador, o escopo e metadados opcionais
`default` e `doc`, somente leitura. `default` é metadado para o consumidor:
`resolve` não injeta valores ausentes, e os fallbacks da apresentação
padrão continuam fixos no núcleo. `has_default` distingue um `default`
omitido de um `None` explícito.

Nomes de `Setting` não podem começar com `_` nem colidir com atributos ou
métodos existentes da definição; é permitido redeclarar um `Setting` da
herança. Settings de uma subclasse são aceitos como palavras-chave no
construtor dessa subclasse.

Funções armazenadas em settings customizados são dados: `resolve`,
`explain` e `repr` não as executam. Reatribuir a mesma função não dispara
uma segunda notificação. Para aceitar funções como
dados, declare o tipo como `object` ou `collections.abc.Callable`;
`callable` como `rule` é rejeitado.

## Recursos

- **Vistas** combinam modelos e elementos.
- **Estilos** combinam intervenções por elemento (`Display`), fundo
  (`Environment`) e acabamentos por superfície IFC (`Material`).
- **Consultas vinculadas** aceitam funções que `bim.update(vista)`
  reavalia após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os
[exemplos em Marimo](examples/) para explorar a API.
