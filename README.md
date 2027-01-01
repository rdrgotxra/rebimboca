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
importa a Rebimboca como `bim`, o IfcOpenShell como `ifc` e as bibliotecas
`style` (`s`), `material` (`m`), `scene` e `camera` (`c`).

```python
modelo = ifc.open("projeto.ifc")
vista = bim.View(modelo, name="Arquitetura")
vista.show()

paredes = modelo.by_type("IfcWall")
vista.style = s.ghost @ paredes
```

## Representações prontas

Escolha o conteúdo em `vista.source`, a representação em `vista.style`
e o ponto de vista em `vista.camera`. No console, explore `s.` e `c.`.

```python
vista.style = s.maquette, s.ghost @ paredes, s.hidden @ "IfcRoof", s.night
vista.camera = c.isometric
noturna = bim.Style(s.maquette, s.night)
vista.style = noturna @ paredes
assert vista.resolve() == s.default.resolve()
vista.style = noturna @ paredes, s.night
assert vista.resolve() == s.night.resolve()
vista.camera = c.top
```

`noturna @ paredes` aplica apenas os acabamentos da maquete às paredes.
Para iluminar a vista inteira, acrescente `s.night` sem restrição.
`s.night @ paredes` sozinho não contribui com nenhuma propriedade.
A última declaração aplicável vence **por propriedade**. A câmera é independente.

| Catálogo | Objetos |
|---|---|
| `s` | `maquette`, `ghost`, `hidden`, `visible`, `highlight`, `alert`, `selected`, `default`, `night`, `studio`, `cardboard`, `acrylic`, `glass`, `wood`, `concrete` |
| `m` | `cardboard`, `acrylic`, `glass`, `wood`, `concrete` |
| `scene` | `night`, `studio` |
| `c` | `isometric`, `top` |

Explore acabamentos em `m` e ambientações em `scene`. Os dois catálogos
compartilham os estilos de `s`. Use `@` para localizar um acabamento e
aplique a iluminação sem restrição:

```python
assert m.wood is s.wood and scene.studio is s.studio
vista.style = s.maquette, m.wood(roughness=0.8) @ "IfcDoor", scene.studio
```

`s.maquette` aplica papelão às partes opacas ou sem acabamento e
acrílico com opacidade 0,35 às superfícies com transparência IFC positiva.
Para uma intervenção local, use `s.maquette @ paredes`. Os materiais
são aproximações visuais por cor e acabamento, sem texturas.

Os presets são estilos compartilhados. Para criar uma variação, chame o
objeto com as propriedades desejadas. `s.wood(color="sienna")` equivale a
`bim.Style(s.wood, color="sienna")`. A nova cor pertence só à variação;
as demais propriedades continuam seguindo o original. O mesmo vale para câmeras.

```python
madeira = s.wood(color="sienna")
vista.style = noturna, madeira @ "IfcDoor", s.ghost(opacity=0.4) @ paredes
vista.camera = c.isometric(zoom=1.5)
assert madeira.composition == (s.wood,)
assert madeira.declared == {"color": "sienna"}
del madeira.color
assert madeira.resolve()["color"] == s.wood.color
del vista.camera
del vista.style
```

Em scripts e notebooks, importe as bibliotecas que quiser usar ou acesse
os objetos por `bim.style.ghost`, `bim.camera.top` e assim por diante.

```python
import ifcopenshell as ifc
import rebimboca as bim
from rebimboca import camera as c
from rebimboca import style as s

modelo = ifc.open("projeto.ifc")
vista = bim.View(
    modelo, name="Arquitetura", style=s.maquette, camera=c.isometric
)
vista.show()
paredes = modelo.by_type("IfcWall")
```

Com a janela aberta, guarde uma referência para editar a apresentação
das paredes sem remontar o estudo. Experimente uma linha de cada vez.

```python
existente = bim.Style(color="tomato", selectable=False)
vista.style = s.maquette, existente @ paredes
existente.opacity = 0.4
existente.visible = False
existente.visible = True
del existente.opacity
del vista.style
```

## Migração de scripts

`bim.Style` reúne acabamento, participação e ambiente. Converta as antigas
definições de `Material`, `Behavior` e `Environment` em estilos. Passe as
bases por posição, na ordem desejada, e as propriedades pelo nome.
Por exemplo, `bim.Style(tinta, clique, background="ivory")` aplica as duas
bases e declara o fundo. Use `vista.camera` para o ponto de vista.
O catálogo `s` reúne os presets. `bim.presets` conserva os sete nomes originais.

## Aparência inicial

A vista usa a aparência do IFC e o fundo de `bim.style.default`.
Para experimentar outro fundo sem alterar o estudo, especialize um estilo:

```python
papel = bim.Style(name="Papel", background="ivory")
outra = bim.View(modelo, style=papel)
fundo = papel(background="white")
vista.style = bim.Style(s.ghost @ paredes, fundo)
papel.background = "gray"
del fundo.background  # Volta a herdar o cinza
del vista.style  # Restaura o fundo padrão
```

`bim.View(modelo, outro, consulta)` reúne fontes posicionais. A forma
`source=...` continua disponível separadamente. `vista.name = "Revisão"`
atualiza o título da janela.

Os canais `style` e `camera` começam em `()`. Use `None` ou `del` para limpar cada um.
`vista.resolve()` reúne o ambiente padrão e os ajustes da vista.
`estudo.resolve()` inclui as propriedades globais e o conteúdo irrestrito.
Com um elemento, inclui também o conteúdo aplicável. Em uma vista,
`vista.resolve(elemento)` retorna apenas as propriedades de conteúdo.
`declared` mostra as declarações locais de um estilo ou câmera.

`None` significa ausência de declaração local. `bim.Style(papel, background=None)`
herda o fundo de `papel`. Depois da criação, `ambiente.background = None` equivale a
`del ambiente.background`. Se o valor vier de `dict.get()`, uma chave ausente pode
remover uma declaração existente.

`vista.resolve(None)` e `vista.explain(None)` consultam a vista inteira,
assim como as chamadas sem argumento. Para consultar um elemento, passe-o
explicitamente.

## Luz, acabamento e malha

Experimente com a janela aberta:

```python
sol = bim.Style(ambient_intensity=0.5, sun_direction=(3, -4, 8))
tinta = bim.Style(color="ivory", opacity=1, shininess=80, specular="white")
vista.style = bim.Style(tinta, sol, highlightable=False)
sol.sun_direction = (-3, 4, 2)
tinta.model = "unlit"
tinta.wireframe = True
tinta.wireframe_thickness = 2
```

| Setting | Padrão de desenho | Efeito |
|---|---|---|
| `Style.ambient_color`, `ambient_intensity` | `"white"`, `1.4` | Luz ambiente uniforme |
| `Style.sun_color`, `sun_intensity` | `"white"`, `2` | Luz direcional |
| `Style.sun_direction` | `(3, -4, 8)` normalizado | Direção da cena para o sol; Z positivo fica acima |
| `Style.model` | `"phong"` | `"unlit"` usa a cor sem iluminação |
| `Style.shininess`, `specular` | `30`, `"#494949"` | Concentração e cor do brilho Phong |
| `Style.emissive`, `emissive_intensity` | `"black"`, `1` | Emissão Phong; não ilumina outros elementos |
| `Style.wireframe`, `wireframe_thickness` | `False`, `1` | Mostra só a triangulação, incluindo diagonais; espessura em pixels |
| `Style.highlightable` | `True` | Permite o realce automático do cursor |

Intensidades e `shininess` aceitam valores finitos não negativos. A espessura
mínima é `0.01`. A direção deve ter três componentes e comprimento não nulo.
`bim.Style(model="pbr", roughness=0.35, metallic=0.8)` usa o modelo
metallic-roughness do `MeshStandardMaterial` do pygfx. Os dois fatores
aceitam valores de 0 a 1, com padrões 0,5 e 0. `metallic` corresponde a
`metalness` no pygfx. Phong continua sendo o padrão. Os três modelos
preservam os valores declarados mesmo quando estão inativos.

Com `model="unlit"`, as declarações Phong ficam guardadas. Volte a
`"phong"` para recuperar o efeito. O mesmo vale para a espessura ao
reativar a malha. `resolve()` mostra declarações, sem preencher os padrões.

Para emitir luz própria mesmo com as luzes da cena apagadas, basta definir
a cor. O preto padrão conserva a aparência inicial.

```python
sinal = bim.Style(emissive="red")
vista.style = bim.Style(*vista.style, sinal @ paredes)
sinal.emissive_intensity = 0  # Apaga sem perder a cor
del sinal.emissive_intensity  # Recupera a intensidade herdada ou 1
```

No console, `help(bim.Style)` lista os parâmetros e `help(bim.Style.blend)`
mostra os modos de composição. Para investigar um resultado:

| Consulta | O que mostra |
|---|---|
| `sinal.emissive` | Declaração local ou `None` |
| `sinal.resolve()` | Declarações locais e herdadas, inclusive as inativas |
| `vista.explain(elemento, surface=superficie)["appearance"]["effective"]` | Aparência usada no desenho para um `IfcSurfaceStyle`, com padrões e realce aplicáveis |

## Sombras solares

```python
del vista.style  # Remove a malha sem iluminação do exemplo anterior
sol = bim.Style(shadows=True, sun_direction=(3, -4, 5), ambient_intensity=0.5)
paredes = modelo.by_type("IfcWall")
participacao = bim.Style()
vista.style = bim.Style(
    bim.Style(color="ivory", opacity=1), participacao @ paredes, sol
)
participacao.cast_shadow = False  # Desliga a projeção das paredes
participacao.receive_shadow = False  # Deixam também de receber sombras
del participacao.cast_shadow  # Voltam a projetar
sol.shadows = False
```

| Setting | Padrão | Efeito |
|---|---|---|
| `Style.shadows` | `False` | Ativa as sombras da luz direcional |
| `Style.shadow_bias` | `0.0001` | Deslocamento de profundidade normalizado, não negativo |
| `Style.cast_shadow` | Automático | Só superfícies opacas projetam sombra por padrão |
| `Style.receive_shadow` | `True` | Recebe sombras nas superfícies Phong e PBR |

O mapa nativo do pygfx 0.18 cobre o conjunto visível com 1024 × 1024 pixels.
Se surgirem manchas, aumente `shadow_bias`
aos poucos. Valores altos podem separar a sombra da base do objeto.
Confira se há uma superfície para receber a sombra: a vista não cria piso.

O sol precisa estar ligado. A luz ambiente permanece uniforme.
Superfícies `unlit` podem projetar sombras, mas não recebem iluminação.
A opacidade vem do IFC ou de `Style.opacity` quando declarado. Uma cor
com canal alfa menor que 1 também deixa o sol passar. O realce automático
da seleção preserva a sombra original. Para forçar uma sombra sólida, use
`bim.Style(cast_shadow=True) @ "Vidro"` com o nome exato do acabamento.
`del participacao.cast_shadow` restaura a herança ou a decisão automática.
O preset `ghost` desativa a projeção explicitamente. O modo `wireframe`
projeta a silhueta dos triângulos quando a projeção está ativa.

Este é um estudo visual: a sombra é binária, sem transmissão parcial
pelo vidro. A direção solar é manual, sem cálculo de posição por data e local.

## Composição

`vista.style` aceita um estilo, uma tupla plana ou `None`. A leitura sempre
retorna uma tupla. `del vista.style` restaura a representação inicial e
preserva a câmera. As bases posicionais são estilos, com ou sem restrições.
As declarações locais têm prioridade sobre todas as bases. Cada propriedade
herda o último valor aplicável, inclusive `False` e `0`.

```python
sol = bim.Style(shadows=True, sun_intensity=3)
maquete = bim.Style(s.maquette, sol)
vista.style = maquete, s.hidden @ "IfcSlab"
vista.style += (bim.Style(sun_intensity=1),)
assert vista.resolve()["shadows"] is True
estudo = bim.Style(*vista.style)
```

Para controlar o acabamento de cada grupo, guarde referências aos materiais:

```python
argila = bim.Style(color="ivory", opacity=1, shading="flat")
vidro = bim.Style(color="lightblue", opacity=0.3)
janelas = modelo.by_type("IfcWindow")
pilares = modelo.by_type("IfcColumn")

regras = argila, vidro @ janelas, bim.Style(color="#ffb000") @ pilares
maquete = bim.Style(*regras, name="Maquete")
vista.style = maquete
vidro.opacity = 0.5
```

`maquete.composition` guarda as regras na ordem escrita. Para substituir uma
fonte, recomponha o estudo e atribua-o à vista. Edições em `vidro` alcançam
todos os usos. Para modificar só uma variação:

```python
azul = vidro(color="steelblue")
assert azul.composition == (vidro,)
assert azul.declared == {"color": "steelblue"}
fachada = bim.Style(argila, azul @ janelas)
```

A última declaração aplicável vence por propriedade:

```python
porcelana = bim.Style(color="ivory", shading="flat")
alerta = s.alert @ paredes
vista.style = porcelana, alerta  # Paredes em alerta
vista.style = alerta, porcelana  # Paredes em marfim
```

O sombreamento continua plano em ambos os casos. Em `bim.Style(argila, vidro)`, o vidro fornece a cor e
a opacidade e a argila fornece `shading`. Em `bim.Style(vidro, argila)`,
a argila fornece as três. Declarações locais vêm depois das fontes.
Comente uma linha para retirar uma intervenção.

```python
portas = modelo.by_type("IfcDoor")
maquette = bim.Style(argila, vidro @ janelas, name="Maquette")
vista.style = (
    maquette,
    s.ghost @ paredes,
    # s.highlight @ portas,
)

azul = bim.Style(color="blue")
geral = bim.Style(azul @ paredes, opacity=0.5)  # Opacidade geral
local = azul(opacity=0.5) @ paredes  # Só nas paredes
vista.style = bim.Style(*vista.style, local)
```

A vista mantém a própria tupla, mesmo com uma única entrada, `(maquette,)`.
Use `bim.Style(*regras)` para dar um nome ao conjunto ou restringi-lo
inteiro. As fontes continuam compartilhadas em ambos os casos.

`@` cria uma restrição imutável. Em
`regra = azul @ paredes`, `regra.source` aponta para o próprio `azul`.

Cada `@` de uma contribuição deve encontrar o elemento, a superfície
ou o nome exato de um `IfcSurfaceStyle`. Em `azul @ janelas @ "Vidro"`,
a janela pode satisfazer o primeiro alvo e o acabamento o segundo.
`regra.selections` conserva todos os vínculos na ordem escrita.
`regra.selection` só existe com um alvo. `fachada @ edificio` distribui a
restrição pelas fontes de conteúdo. O recorte exclui o ambiente, inclusive herdado.

Em `@`, uma string pode corresponder à classe IFC (incluindo subclasses,
sem distinguir maiúsculas), ao `GlobalId`, `Tag`, número STEP (`"#42"` ou
`"42"`), nome do tipo ou nome de um material associado, inclusive herdado.
Nomes e identificadores exigem correspondência exata. O nome do produto
não entra na busca. Uma correspondência de produto vale para todas as suas
faces; `IfcSurfaceStyle.Name` também pode corresponder só à superfície.
Se houver coincidência entre nomes ou arquivos, passe a entidade desejada
ou encadeie outra condição, como `vidro @ "ifcwindow" @ acabamento`.


Para editar a opacidade de um estudo, guarde o material de ajuste:

```python
transparencia = bim.Style(opacity=0.5)
vista.style = bim.Style(maquete, transparencia)
transparencia.opacity = 0.3
del transparencia.opacity  # Volta a valer a opacidade de cada acabamento
```

Consulte `local.selection()` para ver os elementos atuais. Para mudar a
opacidade só nesta vista e manter a seleção vinculada, use

```python
vista.style = bim.Style(*vista.style, azul(opacity=0.3) @ local.selection)
```

Para acrescentar uma intervenção a uma tupla de regras, use
`vista.style += (vidro @ janelas,)`. Em células reativas, componha sempre a partir
de uma base estável. Use `vista.resolve(elemento)` para consultar as
propriedades do conteúdo, sem o realce do cursor.

## Consultar atributos nos estilos

`bim.element()` e `bim.surface()` aceitam um caminho do seletor do
IfcOpenShell (`get_element_value`) ou uma função Python de um argumento.
A função recebe o próprio elemento ou `IfcSurfaceStyle`. Assim, o mesmo
estilo pode ser usado em vários arquivos.

```python
nome = bim.element("Name")
externa = bim.element("Pset_WallCommon.IsExternal")
vista.style = s.alert @ (nome == "Fachada norte")
vista.style = bim.Style(
    *vista.style, bim.Style(selectable=False) @ "IfcWall" @ externa
)
```

Use uma consulta booleana em `@` ou compare um valor com uma constante
usando `==`, `!=`, `<`, `<=`, `>` ou `>=`. Encadeie `@` para exigir várias
condições. Nos atributos de conteúdo, a consulta também pode fornecer o
valor de uma propriedade. Use `.map(função)` para transformá-lo.

```python
def transparencia(superficie):
    for item in superficie.Styles:
        if item.is_a("IfcSurfaceStyleShading"):
            return getattr(item, "Transparency", None) or 0
    return 0


t = bim.surface(transparencia)
papelao = bim.Style(color="#c4a77d", model="pbr", roughness=0.95)
acrilico = bim.Style(
    color="#c6e3eb", roughness=0.12, opacity=t.map(lambda x: 1 - x)
)
maquete = bim.Style(papelao, acrilico @ (t > 0))
vista.style = maquete
```

Se o sombreamento for o primeiro componente do acabamento, o caminho
`bim.surface("Styles.0.Transparency")` lê o valor IFC diretamente.
`None` indica dado ausente: a comparação não se aplica, `.map()` pula
o valor e a propriedade mantém a contribuição anterior. `0` e `False`
são valores válidos. Uma face sem acabamento IFC usa as regras gerais.

`vista.resolve(elemento)` omite propriedades cuja decisão depende de
uma consulta de superfície. `vista.explain(elemento)` marca essas decisões
com `status="pending"`. Passe `surface=acabamento` para avaliar o par.
Em `decisions`, as entradas seguem a prioridade da mais alta à mais baixa.
O campo `status` explica o resultado de cada contribuição:

| `status` | Significado |
|---|---|
| `winner` | Determinou o valor apresentado, incluindo eventual realce da seleção. |
| `overridden` | Uma contribuição de prioridade maior prevaleceu. |
| `waiting` | O valor aguarda uma decisão de prioridade maior. |
| `missing` | A consulta retornou `None`; a próxima contribuição pode valer. |
| `pending` | Falta o alvo necessário para decidir a propriedade. |
| `unevaluated` | A prioridade dispensou a execução da consulta. |

Nos três últimos casos, `value` é `None`. Para uma consulta declarada
como valor, `query` conserva a expressão. `resolved` continua mostrando
o resultado antes do realce da seleção.

Use funções sem efeitos colaterais. Elas são
avaliadas durante a resolução: uma função que lê geometria pode custar caro
e roda antes da tesselação da apresentação. Prefira `element` quando o
valor não varia por acabamento; uma consulta de superfície faz o desenho
resolver propriedades por acabamento. Resultados são compartilhados por
alvo durante a preparação do quadro; cada chamada direta a `resolve` ou
`explain` faz uma nova leitura. Após editar dados externos ou o IFC, use
`vista.update()`.

Expressões de consulta não são valores comuns: não podem ser usadas como
booleano, chave de dicionário ou em comparações encadeadas do Python
(`1 <= valor < 10`). Compare com uma constante e encadeie condições com
`@`: `regra @ (valor >= 1) @ (valor < 10)`.

## Contexto e transparência

`s.ghost` combina aparência e interação. Para uma variação local:

```python
entorno = vista.source - paredes
vista.style = s.ghost @ entorno
interativo = s.ghost(opacity=0.5, selectable=True)
vista.style = interativo @ entorno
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
cursor padrão. `s.default` compõe um ambiente com `s.selected @ bim.selection`.
Cada vista usa seu próprio cursor para o realce automático. Quando a regra
vencedora de uma propriedade depende desse cursor, a declaração explícita
prevalece. Por exemplo, `bim.Style(color="red") @ vista.selection`
mantém a cor vermelha e recebe opacidade 1. Uma cor geral ou aplicada a uma
captura `vista.selection()` continua sujeita ao realce.
Use `bim.Style(highlightable=False)` para preservar as cores de uma análise
ao clicar. A seleção e as regras explícitas com `@ vista.selection` continuam
ativas. Essa opção também pode ser restrita a uma superfície.

```python
bim.style.selected.color = "cyan"
vista.style = bim.Style(
    *vista.style, bim.Style(color="tomato") @ bim.selection()
)
bim.selection.set()  # Limpa a seleção e revela a cor do estilo
```

Use `selectable=False` num `Style` para impedir que o clique do mouse
atinja esses elementos. O clique atravessa e pode selecionar o que
estiver atrás. A seleção programática continua funcionando e recebe o
realce normal. Por padrão, os elementos são selecionáveis, e estilos
superiores podem restaurar `selectable=True`.

```python
portas = modelo.by_type("IfcDoor")
estudo = bim.Style(selectable=False) @ paredes
vista.style = bim.Style(
    *vista.style, estudo, bim.Style(selectable=True) @ portas
)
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

`Camera` segue as mesmas regras de herança e edição de `Style`.
A apresentação enquadra a geometria visível e usa o centro dos limites como
pivô quando faltam posição e alvo. `direction` aponta do observador para a cena.
Com `position` e `target`, esses dois pontos definem a direção.

```python
base = bim.Camera(projection="perspective", fov=45)
orbita = bim.Camera(base, target=vista.selection)
vista.camera = orbita
vista.camera = bim.Camera(orbita, zoom=1.2)
base.projection = "orthographic"  # Preserva fov para a próxima perspectiva
orbita.direction = (0, 0, -1)
orbita.up = (0, 1, 0)
del vista.camera  # Volta à navegação livre
```

`target` aceita coordenadas de mundo, um produto, um conjunto, `vista.source`,
a seleção viva ou `vista.selection()` para congelar os membros. O alvo usa o
centro dos limites das partes visíveis do conjunto. Se ele ficar vazio, cada
apresentação conserva o último centro válido durante o vínculo. `width` e
`height` dimensionam a projeção; `depth_range` define os planos de recorte.

A navegação por mouse preserva as declarações. Para sincronizar a navegação entre vistas abertas,
atribua a mesma câmera diretamente às duas, com as mesmas propriedades
efetivas. `render()` cria outra apresentação a partir da declaração.
Sem câmera declarada, cada apresentação usa sua câmera livre.
`vista.explain()["camera"]` mostra os valores declarados efetivos e suas origens.

No [exemplo Marimo](examples/ifc_marimo.py), ajuste o caminho do IFC
e execute `poetry run marimo edit examples/ifc_marimo.py`. As duas vistas
compartilham o sol, as sombras e a seleção. À direita, ajuste a opacidade, a malha e a
iluminação das paredes (`Style`). Experimente desativar o realce e
manter o clique (`Style`). Os controles editam as mesmas referências sem recriar o
estilo. Feche as apresentações antes de substituir a célula que as criou.

## Compor o conteúdo da vista

`vista.source` é uma expressão vinculada. Chame `vista.source()` para
capturar os membros atuais em um `frozenset`. A expressão aceita operações
com entidades, listas, tuplas, geradores, arquivos, consultas e cursores.

Em `material @ "IfcWall"`, a string identifica uma classe IFC. Nas operações
de conjunto, strings são itens literais. Para obter as paredes selecionadas,
use `cursor & modelo.by_type("IfcWall")`. Para removê-las da fonte, use
`vista.source - modelo.by_type("IfcWall")`.

```python
terreno = modelo.by_type("IfcSite")
edificio = vista.source - terreno
argila = bim.Style(color="ivory")
vista.style = bim.Style(*vista.style, argila @ edificio)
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
geral = bim.View(modelo, style=s.highlight @ recorte)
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
regra = s.ghost @ paredes_atuais
geral = bim.View(source=modelo, name="Geral", style=regra)
fixa = bim.View(name="Fixa", source=paredes_atuais())

bim.update()  # Reavalia os vínculos e preserva fixa
```

Cada uso direto avalia a função na criação. Em uma mesma atualização,
a Rebimboca executa a função uma única vez. Para compartilhar também a
avaliação inicial, use `bim.View(source=regra.selection)`. Leia o resultado
armazenado com `regra.selection()` ou `detalhe.source()`.

Use a mesma função ao consultar ou atualizar seus vínculos. Redefinir uma
função cria outro objeto. A Rebimboca reconhece os vínculos explícitos,
sem inspecionar o código de outras funções. Se uma entrada reúne várias
consultas, atualizar uma delas reavalia a entrada inteira.

`detalhe.update()` atualiza as entradas e a geometria da vista, incluindo
consumidores de dados compartilhados. `bim.update()` reavalia todas as
consultas vivas. `bim.update(modelo)` limita a verificação geométrica ao
arquivo indicado e também reavalia todas as consultas. Nenhuma dessas
operações relê o disco.

Se uma consulta de seleção falhar, a atualização é cancelada antes de
publicar os novos conjuntos. A exceção identifica a função. Fechar a
janela preserva os vínculos da vista enquanto ela estiver em uso.

Se o IFC em memória continua igual, a vista reutiliza os triângulos. Qualquer
edição no arquivo, inclusive de metadados, pode exigir nova triangulação.
Durante reconstruções longas no desktop GLFW, o título indica o progresso
e é possível navegar pela cena anterior. Os cliques de seleção ficam
suspensos até o fim da atualização. A chamada continua síncrona: o próximo
comando já pode consultar o resultado.

## Inspecionar o trabalho em andamento

```python
papel = bim.Style(
    name="Papel",
    description="Fundo marfim para a prancha",
    background="ivory",
)
estudo = bim.Style(s.ghost @ paredes, papel)
planta = bim.View(
    source=modelo,
    name="Planta",
    description="Pavimento térreo com paredes em ghost",
    style=estudo,
)

print(planta)
assert planta.style == (estudo,)
```

Guarde vistas e estilos em variáveis ou em um dicionário Python.
`name` identifica a vista na janela e `description` registra sua intenção.
Para inspecionar o estudo no console, use `print(planta)`,
`print(planta.style)` e `planta.selection()`.

`vista.resolve()` e `vista.explain()` consultam as propriedades globais.
`vista.resolve(elemento, surface=superficie)` reúne as declarações de
conteúdo de materiais e comportamentos sem o realce automático. Omita `surface`
para consultar só o elemento. A consulta não enumera suas superfícies.

Em `vista.explain(elemento, surface=superficie)`, `resolved` mostra o
resultado sem realce e `presented` inclui a seleção. `decisions` reúne
as declarações por propriedade, em ordem de prioridade. A primeira
entrada vence. Cada entrada indica `layer`, `definition`, `value` e o
caminho completo em `path`, inclusive quando a mesma definição aparece
em mais de um lugar.

## Geometria e materiais

`visible`, `selectable` e `opacity` podem variar entre superfícies do
mesmo elemento. Por exemplo, `bim.Style(selectable=False) @ "Vidro"`
permite clicar através do vidro e selecionar o caixilho. Ocultar uma
superfície preserva o elemento em `vista.source` e na seleção programática.
As vistas de um mesmo arquivo compartilham as geometrias já preparadas.

### Compor acabamentos

`Style` pode declarar apenas uma propriedade. Uma composição distribui os acabamentos pelo modelo. Por exemplo, para destacar os
vidros das janelas de um modelo aberto em `modelo`, selecione primeiro os
acabamentos pelo vocabulário do próprio arquivo.

```python
janelas = modelo.by_type("IfcWindow")
vidros = [
    s
    for s in modelo.by_type("IfcSurfaceStyle")
    if "vidro" in (s.Name or "").lower()
]
argila = bim.Style(color="ivory", shading="flat")
vidro = bim.Style(color="lightblue", opacity=0.3, blend="weighted_blend")
regra = vidro @ janelas @ vidros
papel = bim.Style(argila, regra)
vista = bim.View(
    source=modelo,
    style=papel(background="white"),
)
```

Para distribuir um material pelo nome exato do acabamento, use
`vidro @ "Vidro claro"`. A comparação usa `IfcSurfaceStyle.Name`,
distingue maiúsculas e inclui todos os arquivos da vista. Para limitar
a aplicação, use `vidro @ janelas @ "Vidro claro"` ou passe a própria
entidade de superfície. Sem correspondência,
a regra não altera o acabamento.

O vidro recebe `flat` da primeira camada. `vista.style = regra`
mantém o IFC onde a regra não se aplica. Editar
`vidro.opacity` atualiza todas as vistas ligadas. Para uma leitura por
superfície, consulte `vista.explain(janela, surface=superficie)["appearance"]`.
Em `appearance`, `resolved` reúne declarações de materiais e comportamentos e
acompanha `presented`, inclusive o realce. Para consultar o par sem realce,
use `vista.resolve(janela, surface=superficie)`.
Com uma entidade `IfcSurfaceStyle`, `original` mostra cor e opacidade de
origem e `effective` inclui o acabamento final com o realce aplicável.
A consulta aceita o par sem triangular para verificar se a superfície pertence
ao elemento. O resultado descreve as propriedades enviadas ao renderer,
antes de iluminação e sobreposição de pixels.

Além dos [ajustes de luz e malha](#luz-acabamento-e-malha), `Style` aceita
`visible` e `selectable`. `Style` aceita `color`, `opacity`, `shading` (`smooth` ou `flat`),
`side` (`front`, `back` ou `both`) e `blend` (`auto`, `solid`, `blend`,
`weighted_blend`, `dither` ou `bayer`). A cor e a opacidade ausentes vêm da superfície
IFC. Assim, `bim.Style(shading="flat")` mantém o vidro translúcido.
Para uma maquete branca e opaca, declare `bim.Style(color="white",
opacity=1)`. O sombreamento padrão é suave e mostra os dois lados.
Sem `blend` explícito, usa
`weighted_blend` quando translúcida e `auto` nos demais casos.

Em `bim.Style(bim.Style(color='red'), vidro)`, a cor vem de `vidro`.
Inverta a ordem para obter vermelho com a mesma opacidade do vidro.
A opacidade ainda pode acumular entre superfícies. Para um contexto de
cobertura uniforme, veja `s.ghost` e os [experimentos](benchmarks/README.md).

`argila.pygfx` constrói uma prévia nativa independente a cada leitura.
Sem IFC, a base é branca e opaca. Na prévia, a escrita de picking fica
desligada. Na vista, `Style` controla o clique e a visibilidade;
ambos ficam habilitados por padrão.
Use `Style(*regras)` para compor uma tupla. Converta
uma tabela de acabamentos em `tuple(m @ s for s, m in tabela.items())`. Instâncias
pygfx e funções intérpretes são rejeitadas na atribuição.
Veja os [limites da composição](ARCHITECTURE.md#7-materiais-e-contexto).

## Extensões para hosts e plugins

Você não precisa criar subclasses de definições para usar a Rebimboca. Esta
seção é para quem publica um host, material ou plugin com novas
propriedades. Um plugin deve preferir expor objetos prontos ou presets,
para que o usuário final não precise instanciar a subclasse.

Uma subclasse de `Style` pode declarar novos `Setting`s de conteúdo:

```python
class SectionStyle(bim.Style):
    line_width = bim.Setting(
        float,
        default=1.0,
        doc="Espessura da linha no host.",
    )
    hatch = bim.Setting(
        str,
        default="solid",
        doc="Padrão de hachura no host.",
    )


estudo = SectionStyle(line_width=2.5, hatch="diagonal")
estudo.resolve()  # {"line_width": 2.5, "hatch": "diagonal"}
```

Por padrão, `Setting` atua no conteúdo. Consulte as propriedades com
`vista.resolve(elemento, surface=superficie)`. Use `bim.Setting(float, scene=True)`
para uma condição global consultada com `vista.resolve()`. Propriedades globais
só participam por caminhos sem `@` e recusam consultas por elemento ou superfície.
A apresentação padrão interpreta as propriedades nativas. Cabe ao host
interpretar extensões como `hatch`.

`Setting` guarda o tipo ou validador e metadados opcionais
`default` e `doc`, somente leitura. `default` é metadado para o consumidor:
`resolve` não injeta valores ausentes, e os fallbacks da apresentação
padrão continuam fixos no núcleo. `has_default` distingue um `default`
omitido de um `None` explícito.

Nomes de `Setting` não podem começar com `_` nem colidir com atributos ou
métodos existentes da classe; é permitido redeclarar um `Setting` da
herança. Settings de uma subclasse são aceitos como palavras-chave no
construtor dessa subclasse.

Funções armazenadas em settings customizados são dados: `resolve`,
`explain` e `repr` não as executam. Reatribuir a mesma função não dispara
uma segunda notificação. Para aceitar funções como
dados, declare o tipo como `object` ou `collections.abc.Callable`;
`callable` como `rule` é rejeitado.

## Recursos

- **Vistas** combinam modelos e elementos.
- **Estilos** organizam materiais e comportamentos.
- **Ambientes** definem condições compartilhadas da cena.
- **Consultas vinculadas** aceitam funções que `vista.update()`
  reavalia após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os
[exemplos em Marimo](examples/) para explorar a API.
