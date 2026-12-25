# Rebimboca

*A tiny Python library for exploring the beauty and complexity of BIM.*

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.
Para uma visão ampla das possibilidades, veja o [tutorial](TUTORIAL.md).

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
projeto = bim.Project(models=modelo, name="Obra")
vista = bim.View(project=projeto, name="Arquitetura")
vista.show()

paredes = modelo.by_type("IfcWall")
vista.style = bim.presets.ghost @ paredes
```

Em um script comum, importe a biblioteca do mesmo jeito:

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
projeto = bim.Project(models=modelo, name="Obra")
vista = bim.View(project=projeto, name="Arquitetura")
vista.show()
```

As paredes ficam translúcidas. Experimente trocar o destaque com a
janela aberta.

```python
vista.style = bim.Style(color="tomato") @ paredes
del vista.style
```

Pense em `Style` como uma ficha de apresentação reutilizável. A `View` é a
prancha: escolhe quais elementos entram (`source`) e qual ficha é a
representação (`style`). Combine fichas com `|`.

## Aparência inicial

As vistas usam `bim.presets.default` como base, com fundo cinza-azulado
claro e as aparências do IFC. Use `vista.style` para a representação de
trabalho e para estudos temporários.

```python
papel = bim.Style(name="Papel", background="ivory")
vista.style = papel
outra = bim.View(project=projeto, name="Outra", style=papel)

vista.style = bim.Style(papel, background="white")  # Variação local
papel.background = "gray"  # Muda o fundo de quem ainda o herda
vista.style = papel | (bim.Style(color="tomato") @ paredes)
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

Cada camada aceita um `Style` ou uma restrição criada com `@`. Combine
estilos com `|`: o último vence por propriedade e declarações locais têm
prioridade. A posição de `@` determina o alcance.

```python
maquette = bim.Style(name="Maquette", background="ivory")
estudo = maquette | bim.presets.ghost | bim.presets.highlight @ clash_elements
vista.style = estudo

azul = bim.Style(color="blue")
geral = bim.Style(azul @ paredes, opacity=0.5)  # Opacidade geral
local = bim.Style(azul, opacity=0.5) @ paredes  # Só nas paredes
vista.style = local
```

Cada `|` devolve um `Style` novo; editar qualquer estilo de origem continua
afetando a composição. `@` cria uma restrição imutável. Em
`regra = azul @ paredes`, `regra.style` aponta para o próprio `azul`.

Consulte `local.selection()` para ver os elementos atuais. Para mudar a
opacidade só nesta vista e manter a seleção vinculada, use

```python
vista.style = bim.Style(azul, opacity=0.3) @ local.selection
```

Para acrescentar uma intervenção a uma composição existente, use
`vista.style = base | estudo`. Em células reativas, componha sempre a partir
de uma base estável. Use `vista.resolve(elemento)` para consultar as
propriedades do padrão e do estilo, sem o realce do cursor.

## Seleção

Clique para selecionar, use Shift + clique para adicionar ou retirar
elementos e clique no fundo para limpar. As vistas de um mesmo `Project`
compartilham `projeto.selection`; vistas avulsas usam `bim.selection` como
cursor padrão. A cor do realce prevalece sobre a do estilo.

```python
bim.presets.selected.color = "cyan"
vista.style = bim.Style(color="tomato") @ projeto.selection()
projeto.selection.set()  # Limpa a seleção e revela a cor do estilo
```

Use `selectable=False` num `Style` para impedir que o clique do mouse
atinja esses elementos. O clique atravessa e pode selecionar o que
estiver atrás. A seleção programática continua funcionando e recebe o
realce normal. Por padrão, os elementos são selecionáveis, e estilos
superiores podem restaurar `selectable=True`.

```python
estudo = bim.Style(selectable=False) @ paredes
vista.style = estudo
vista.style = estudo | (bim.Style(selectable=True) @ portas)
projeto.selection.set(paredes)  # Seleção programática continua válida
```

Crie uma `Selection` para vincular apenas algumas vistas.

```python
cursor = bim.Selection()
planta = bim.View(project=projeto, name="Planta", selection=cursor)
detalhe = bim.View(
    project=projeto, name="Detalhe", source=cursor, selection=cursor
)
cursor.set(paredes)
cursor.set()  # Limpa apenas esse grupo
```

`@ cursor()` fixa o conjunto atual. `@ cursor` acompanha os próximos
cliques, inclusive em outra vista. `vista.selection` identifica o cursor.
O parâmetro opcional `on_change` recebe um `frozenset` a cada mudança,
mesmo se alguma apresentação falhar ao atualizar. Todas as apresentações
de uma vista compartilham o cursor. Use `print(projeto.views)` para conferir as
apresentações e o número de selecionados de cada cursor. Para isolar um
painel passe `selection=bim.Selection()`. Limpe o cursor ao abandonar
um modelo se ele ainda contiver entidades daquele arquivo.

## Apresentações e Marimo

No Marimo, crie a vista e o widget em uma célula estável. Chamadas
sucessivas de `show()` reutilizam o widget até seu fechamento. O tamanho
é aplicado na criação.

```python
import rebimboca as bim

planta = bim.View(project=projeto, name="Planta")
planta.show(size=(640, 480))
```

Em uma aplicação com canvas próprio, guarde a apresentação retornada.
Para instalar somente o núcleo a partir deste repositório, use
`poetry install --only main`. Acrescente `-E console` ou `-E marimo`
para instalar as dependências opcionais.

```python
import rebimboca as bim

planta = bim.View(project=projeto, name="Planta")
detalhe = bim.View(project=projeto, name="Detalhe", source=paredes)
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


detalhe = bim.View(project=projeto, name="Detalhe", source=paredes_atuais)
regra = bim.Style(bim.presets.ghost @ paredes_atuais)
geral = bim.View(project=projeto, name="Geral", style=regra)
fixa = bim.View(project=projeto, name="Fixa", source=paredes_atuais())

projeto.users(paredes_atuais)  # Encontra detalhe e geral sem executar a função
projeto.update(paredes_atuais)  # Reavalia os vínculos e preserva fixa
```

Cada uso direto avalia a função na criação. Em uma mesma atualização,
a Rebimboca executa a função uma única vez. Para compartilhar também a
avaliação inicial, use `bim.View(project=projeto, source=regra.selection)`. Leia o resultado
armazenado com `regra.selection()` ou `detalhe.source`.

Use a mesma função ao consultar ou atualizar seus vínculos. Redefinir uma
função cria outro objeto. A Rebimboca reconhece os vínculos explícitos,
sem inspecionar o código de outras funções. Se uma entrada reúne várias
consultas, atualizar uma delas reavalia a entrada inteira.

Use `projeto.update(regra)` para atualizar um estudo sem vista. Para atualizar
também a geometria após editar o IFC, use `projeto.update(detalhe, geral)`.

`projeto.update()` renova as consultas das vistas e estilos registrados no
projeto. Com arquivos IFC como argumentos, `projeto.update(modelo)` limita a
invalidação geométrica aos arquivos indicados, mas ainda reavalia as consultas
do projeto. Uma consulta inválida pode interromper essa operação. Prefira
`projeto.update(vista)` para investigações independentes. Nenhuma dessas
operações relê o disco.

## Encontrar o trabalho em andamento

```python
projeto = bim.Project(models=modelo, name="Obra")
papel = bim.Style(
    name="Papel",
    description="Fundo marfim para a prancha",
    background="ivory",
)
estudo = papel | (bim.presets.ghost @ paredes)
planta = bim.View(
    project=projeto,
    name="Planta",
    description="Pavimento térreo com paredes em ghost",
    style=estudo,
)

print(projeto.views)
print(projeto.users(papel))
assert projeto.views["Planta"] is planta
assert planta.style is estudo
```

O `Project` é o registro formal do trabalho aberto: ele possui os modelos
IFC e a seleção padrão, e expõe o inventário de leitura das vistas. Estilos
vivem nas próprias vistas e composições; não há um catálogo
separado de estilos no projeto.
`View(project=projeto, ...)` usa `projeto.models` como matéria-prima
padrão quando `source` é omitido; `source` continua aceitando um modelo, uma
lista de modelos ou elementos como override. Fontes estáticas precisam usar
modelos registrados no projeto (ou elementos deles); o vínculo é validado na
criação da view e na atribuição de `source`. `projeto.add_model(modelo)`
registra outro arquivo e atualiza as vistas que herdam a fonte padrão. Não há
fábricas `projeto.view()`/`projeto.style()`: a relação explícita é
`bim.View(project=projeto, ...)`.

Os inventários são iteráveis de leitura e usam referências fracas.
`name` é um rótulo curto, opcional, local e definido na construção. Pode
se repetir, inclusive durante a reexecução de células. A consulta por
nome levanta `KeyError` se não houver resultado e `ValueError` se houver
mais de um. Para comparar homônimos use
`[v for v in projeto.views if v.name == "Planta"]`.

`description` é texto livre opcional em projetos, vistas e estilos. Pode
ser alterado depois e não interfere na resolução, na busca por nome, no
título da janela nem no resumo do console.

Uma variável mantém uma view ou estilo vivo; uma janela desktop aberta
mantém sua vista. Fechar a janela preserva a definição enquanto houver
outras referências. Dar um nome por si só não conserva nem salva o objeto.
Listas de resultados e conjuntos devolvidos por `projeto.users()` mantêm
referências enquanto estiverem guardados.

No console iniciado com `poetry run rebimboca`, a biblioteca fica
disponível como `bim`. Crie um projeto com `projeto = bim.Project(...)` e
consulte `projeto.views`; esse inventário mostra as vistas vivas do projeto.
A busca entre colchetes usa somente `name`. As listas mostram as definições
atuais, sem reconstruir expressões Python anteriores. `bim.presets` contém
os estilos compartilhados.

`projeto.users(objeto)` encontra vistas vivas do projeto por estilo, seleção,
consulta, restrição exata ou arquivo de origem. Uma função pode ocultar outros
vínculos.

Não há `projeto.styles` nem `register`: estilos são valores declarativos
associados às vistas e composições. `projeto.users(estilo)` encontra as vistas
do projeto que usam um estilo, mesmo que ele esteja aninhado em outra
composição. Views são registradas ao nascer com
`bim.View(project=projeto, ...)`.

`projeto.update(vista)` atualiza explicitamente a vista e suas dependências;
`projeto.update(modelo)` inclui as vistas e estilos registrados e limita a
invalidação geométrica ao arquivo; `projeto.update()` reavalia o conjunto
registrado no projeto. `bim.update()` continua disponível como operação de
baixo nível sobre os objetos vivos e consultas derivadas; prefira
`projeto.update()` no uso normal.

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

Para aplicar cor, opacidade, selecionabilidade ou seleção sem alterar o
material original, a Rebimboca pode precisar reconstruí-lo. Materiais
personalizados devem expor as opções do construtor como atributos
compatíveis. Um material com `pick_write=True` pode ser usado diretamente
enquanto não houver alterações de cor, opacidade ou `selectable`,
inclusive as de realce da seleção.

Os materiais padrão usam sombreamento suave (`smooth`). Para escolher o
modo de iluminação ou declarar um material reutilizável, use
`bim.Material`; ele embrulha um material pygfx e mantém as vistas ligadas
atualizadas quando `shading` muda:

```python
material = bim.Material("smooth")  # ou "flat"
vista.style = bim.Style(color="#9ecbff", material=material) @ paredes
material.shading = "flat"
material.pygfx  # material pygfx subjacente, para acesso avançado
```

Materiais padrão com opacidade menor que 1 usam composição independente
da ordem. A opacidade continua por elemento e não há teto acumulado:
várias superfícies translúcidas sobrepostas podem ficar opacas. Materiais
personalizados controlam seu próprio modo de transparência.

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
`projeto.update(view)`. Um `Setting(..., volatile=True)` volta a notificar
quando o mesmo valor ou callable é reatribuído. Para aceitar funções como
dados, declare o tipo como `object` ou `collections.abc.Callable`;
`callable` como `rule` é rejeitado.

## Recursos

- **Projetos** registram modelos, vistas, estilos e a seleção padrão.
- **Vistas** combinam modelos e elementos.
- **Estilos** controlam cor, opacidade, visibilidade, seleção por mouse
  e materiais do [pygfx](https://pygfx.org/) por elemento ou superfície
  IFC. Subclasses de `Style` podem declarar novos `Setting`s.
- **Consultas vinculadas** aceitam funções que `projeto.update(vista)`
  reavalia após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os
[exemplos em Marimo](examples/) para explorar a API.
