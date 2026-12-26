# Rebimboca

*A tiny Python library for exploring the beauty and complexity of BIM.*

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.
Para uma visão ampla das possibilidades, veja o [tutorial](TUTORIAL.md).
Para acompanhar a API até os módulos, veja o
[mapa da arquitetura](ARCHITECTURE.md).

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

No console, substitua o caminho pelo do seu arquivo IFC. O comando já
importa a biblioteca como `bim`:

```python
import ifcopenshell as ifc

modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo, name="Arquitetura")
vista.show()

paredes = modelo.by_type("IfcWall")
vista.style = bim.presets.ghost @ paredes
```

Em um script comum, importe a biblioteca do mesmo jeito:

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo, name="Arquitetura")
vista.show()
```

As paredes ficam translúcidas. Experimente trocar o destaque com a
janela aberta.

```python
vista.style = bim.Style(color="tomato") @ paredes
del vista.style
```

Pense em `Style` como uma ficha de apresentação reutilizável. A `View` é a
prancha: escolhe quais elementos entram (`source`) e quais fichas compõem
a representação (`style`).

## Aparência inicial

As vistas usam `bim.presets.default` como base, com fundo cinza-azulado
claro e as aparências do IFC. Use `vista.style` para a representação de
trabalho e para estudos temporários.

```python
papel = bim.Style(name="Papel", background="ivory")
vista.style = papel
outra = bim.View(source=modelo, name="Outra", style=papel)

vista.style = bim.Style(papel, background="white")  # Variação local
papel.background = "gray"  # Muda o fundo de quem ainda o herda
vista.style = papel, bim.Style(color="tomato") @ paredes
vista.style = papel  # Volta a acompanhar o fundo compartilhado
del vista.style  # Volta ao padrão da Rebimboca
```

Sem atribuição, `vista.style` vale `None`. A vista usa
`bim.presets.default` como base. Para iniciar um estudo, atribua por exemplo
`vista.style = bim.Style(opacity=0.5)`. Para removê-lo, use
`vista.style = None` ou `del vista.style`.

A View aceita estilos; os settings pertencem ao `Style`. Atribuir um estilo
preserva sua identidade. Editar `vista.style.background` altera o objeto
associado e pode afetar outras vistas. Para uma mudança local, crie um
`Style` local:

```python
ajustes = bim.Style()
vista.style = ajustes
ajustes.background = "black"  # Local, porque ajustes é seu
```

A leitura de um atributo mostra apenas a declaração local.
Se `filho = bim.Style(papel)`, então `filho.background` vale `None`,
enquanto `filho.resolve()` inclui o fundo herdado. Para propriedades
de um elemento, use `filho.resolve(elemento)`.

`None` significa ausência de declaração local. `bim.Style(papel, color=None)`
herda a cor de `papel`. Depois da criação, `estilo.color = None` equivale a
`del estilo.color`. Se o valor vier de `dict.get()`, uma chave ausente pode
remover uma declaração existente.

`vista.resolve(None)` e `vista.explain(None)` consultam a vista inteira,
assim como as chamadas sem argumento. Para consultar um elemento, passe-o
explicitamente.

## Composição

A vista aceita um estilo, uma restrição ou uma tupla desses objetos.
A última declaração aplicável vence por propriedade. Comente uma linha
para retirar uma intervenção durante o estudo.

```python
maquette = bim.Style(name="Maquette", background="ivory")
vista.style = (
    maquette,
    bim.presets.ghost @ paredes,
    # bim.presets.highlight @ portas,
)

azul = bim.Style(color="blue")
geral = bim.Style(azul @ paredes, opacity=0.5)  # Opacidade geral
local = bim.Style(azul, opacity=0.5) @ paredes  # Só nas paredes
vista.style = local
```

A vista mantém a própria tupla. Ela não tem settings, então atribuir
`vista.style.background` nesse caso gera `AttributeError`. Mesmo com
uma única entrada, `(maquette,)` continua sendo uma tupla. Para criar
uma definição editável com prioridade local, use
`bim.Style(maquette, bim.presets.ghost @ paredes, background="white")`.
Para reutilizar uma tupla de regras, use `bim.Style(*regras)`.
As fontes continuam compartilhadas em ambos os casos.

`@` cria uma restrição imutável. Em
`regra = azul @ paredes`, `regra.style` aponta para o próprio `azul`.
O mesmo operador restringe um `Material` a elementos ou superfícies IFC;
restrições sucessivas, como `vidro @ janelas @ vidros`, mantêm todos os
alcances vivos.

Consulte `local.selection()` para ver os elementos atuais. Para mudar a
opacidade só nesta vista e manter a seleção vinculada, use

```python
vista.style = bim.Style(azul, opacity=0.3) @ local.selection
```

Para acrescentar uma intervenção a uma tupla de regras, use
`vista.style = (*regras, estudo)`. Em células reativas, componha sempre a partir
de uma base estável. Use `vista.resolve(elemento)` para consultar as
propriedades do padrão e do estilo, sem o realce do cursor.

## Contexto e transparência

```python
ghost = bim.presets.ghost
vista.style = ghost @ entorno
vista.style = bim.Style(ghost, selectable=True) @ entorno
vista.style = bim.Style(opacity=0.25) @ entorno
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
vista.style = bim.Style(color="tomato") @ bim.selection()
bim.selection.set()  # Limpa a seleção e revela a cor do estilo
```

Use `selectable=False` num `Style` para impedir que o clique do mouse
atinja esses elementos. O clique atravessa e pode selecionar o que
estiver atrás. A seleção programática continua funcionando e recebe o
realce normal. Por padrão, os elementos são selecionáveis, e estilos
superiores podem restaurar `selectable=True`.

```python
estudo = bim.Style(selectable=False) @ paredes
vista.style = estudo
vista.style = estudo, bim.Style(selectable=True) @ portas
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
recompõe `vista.style` a partir da base sem acumular estudos. Feche as
apresentações antes de substituir a célula que as criou.

## Compartilhar uma consulta

Passe uma função sem argumentos a `source` ou `@` para manter
a consulta vinculada. Passe o resultado da chamada para fixar os elementos.

```python
def paredes_atuais():
    return modelo.by_type("IfcWall")


detalhe = bim.View(name="Detalhe", source=paredes_atuais)
regra = bim.Style(bim.presets.ghost @ paredes_atuais)
geral = bim.View(source=modelo, name="Geral", style=regra)
fixa = bim.View(name="Fixa", source=paredes_atuais())

bim.update(paredes_atuais)  # Reavalia os vínculos e preserva fixa
```

Cada uso direto avalia a função na criação. Em uma mesma atualização,
a Rebimboca executa a função uma única vez. Para compartilhar também a
avaliação inicial, use `bim.View(source=regra.selection)`. Leia o resultado
armazenado com `regra.selection()` ou `detalhe.source`.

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
papel = bim.Style(
    name="Papel",
    description="Fundo marfim para a prancha",
    background="ivory",
)
estudo = bim.Style(papel, bim.presets.ghost @ paredes)
planta = bim.View(
    source=modelo,
    name="Planta",
    description="Pavimento térreo com paredes em ghost",
    style=estudo,
)

print(planta)
assert planta.style is estudo
```

Guarde vistas e estilos em variáveis ou em um dicionário Python.
`name` identifica a vista na janela e `description` registra sua intenção.
Para inspecionar o estudo no console, use `print(planta)`,
`print(planta.style)` e `planta.selection()`.

`vista.explain()` investiga o fundo. Para um elemento, `resolved` mostra
as declarações sem realce e `presented` inclui a seleção. Em `decisions`,
a primeira declaração de cada propriedade vence. Para investigar o
acabamento de uma superfície, use
`vista.explain(elemento, surface=superficie)["appearance"]`. A consulta
não executa funções de material nem calcula a cor final dos pixels.

## Geometria e materiais

A vista só solicita a geometria dos elementos visíveis. Um elemento
oculto ou com opacidade zero continua na vista e pode ser selecionado
programaticamente. Ao revelá-lo pela primeira vez, a Rebimboca pode
precisar triangulá-lo.
As vistas de um mesmo arquivo compartilham as geometrias já preparadas.

Para aplicar cor, opacidade, selecionabilidade ou seleção sem alterar o
material original, a Rebimboca pode precisar reconstruí-lo. Materiais
personalizados devem expor as opções do construtor como atributos
compatíveis. Um material com `pick_write=True` pode ser usado diretamente
enquanto não houver alterações de cor, opacidade ou `selectable`,
inclusive as de realce da seleção.

Os materiais padrão usam sombreamento suave (`smooth`). Para descrever
acabamentos reutilizáveis e combiná-los, use `bim.Material`; ele é uma
definição declarativa com `color`, `opacity`, `shading` (`"smooth"` ou
`"flat"`), `blend` (`"auto"`, `"solid"`, `"blend"`, `"weighted_blend"`,
`"dither"` ou `"bayer"`) e `side` (`"front"`, `"back"` ou `"both"`)
editáveis. As vistas ligadas são atualizadas quando um valor muda.
`bim.Material("flat")` continua aceito como atalho para `shading`.

`Material` compõe fontes e aceita restrições por elemento ou por
superfície IFC. `Style.material` aceita um `Material`, uma restrição, uma
tupla desses objetos, um material pygfx ou um intérprete de superfícies.
A tupla é preservada; `bim.Material(*regras)` compila as mesmas regras
numa definição editável.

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
papel = bim.Style(background="white")
papel.material = argila, regra
vista = bim.View(source=modelo, style=papel)
vidro.opacity = 0.5  # Atualiza as vistas ligadas
```

O vidro herda `flat` de `argila`; onde `regra` não se aplica, vale
`argila`. `papel.material = bim.Material(argila, regra)` produz o mesmo
desenho. Camadas de `Style` preservam decisões materiais anteriores quando
uma regra posterior não é aplicável. Um material pygfx ou um intérprete
é uma decisão nativa para a superfície e substitui as camadas inferiores:
um intérprete recebe a superfície IFC (ou `None`) e pode devolver `None`,
um `Material`, uma restrição, uma tupla ou um material pygfx. Se devolver
`None`, vale a aparência IFC; se devolver um `Material`, suas regras voltam
a compor com as declarações aplicáveis. Use
`vista.explain(janela, surface=superficie)["appearance"]` para inspecionar
a resolução sem executar o intérprete.

`Style.color` e `Style.opacity` pertencem ao estudo e prevalecem sobre
`Material.color` e `Material.opacity` independentemente da ordem entre as
camadas. Materiais padrão com opacidade efetiva menor que 1 usam
`weighted_blend`. A opacidade continua por elemento e não há teto
acumulado: várias superfícies translúcidas sobrepostas podem ficar
opacas. Materiais personalizados controlam seu próprio modo de
transparência.

`argila.pygfx` cria uma cópia pygfx independente para acesso avançado a
cada leitura. Um `Material` com restrições ou fontes contextuais exige um
contexto e rejeita `.pygfx`. Para controlar um material nativo diretamente,
atribua a instância a `Style.material`.

## Extensões para hosts e plugins

Você não precisa criar subclasses de `Style` para usar a Rebimboca. Esta
seção é para quem publica um host, material ou plugin com novas
propriedades. Um plugin deve preferir expor objetos prontos ou presets,
para que o usuário final não precise instanciar a subclasse.

Uma subclasse de `Style` declara um esquema com novos `Setting`s tipados,
de escopo por elemento ou por vista:

```python
class SectionStyle(bim.Style):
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


estudo = SectionStyle(line_width=2.5, hatch="diagonal")
estudo.resolve(parede)  # {"line_width": 2.5, "hatch": "diagonal"}
```

Um `Setting` customizado só muda algo quando existe um consumidor que
leia `view.resolve(elemento)` ou `view.resolve()` para settings de vista.
A `Presentation` padrão interpreta apenas os settings nativos (`visible`,
`selectable`, `opacity`, `color`, `background` e `material`); um host
customizado pode interpretar `hatch`, por exemplo.

`Setting` guarda o tipo ou validador, o escopo e metadados opcionais
`default` e `doc`, somente leitura. `default` é metadado para o consumidor:
`resolve` não injeta valores ausentes, e os fallbacks da apresentação
padrão continuam fixos no núcleo. `has_default` distingue um `default`
omitido de um `None` explícito.

Nomes de `Setting` não podem começar com `_` nem colidir com atributos ou
métodos existentes de `Style`; é permitido redeclarar um `Setting` da
herança. Settings de uma subclasse são aceitos como palavras-chave no
construtor dessa subclasse — `Style` base não os conhece.

Funções armazenadas em settings customizados são dados: `resolve`,
`explain` e `repr` não as executam. A apresentação padrão interpreta
apenas o setting `material` durante o redesenho, inclusive em
`bim.update(view)`. Um `Setting(..., volatile=True)` volta a notificar
quando o mesmo valor ou callable é reatribuído. Para aceitar funções como
dados, declare o tipo como `object` ou `collections.abc.Callable`;
`callable` como `rule` é rejeitado.

## Recursos

- **Vistas** combinam modelos e elementos.
- **Estilos** controlam cor, opacidade, visibilidade, seleção por mouse
  e materiais do [pygfx](https://pygfx.org/) por elemento ou superfície
  IFC. Subclasses de `Style` podem declarar novos `Setting`s.
- **Consultas vinculadas** aceitam funções que `bim.update(vista)`
  reavalia após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os
[exemplos em Marimo](examples/) para explorar a API.
