# Rebimboca

**Keep BIM simple, stupid!**

*An open-source Python library for exploring the beauty and complexity of BIM.*

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.

## Escolha o ambiente

| Ambiente | Importação | Apresentação | Seleção inicial |
|---|---|---|---|
| Aplicação com canvas próprio | `import rebimboca as bim` | `vista.present(canvas)` | Por vista |
| Console ou script desktop | `import rebimboca.console as bim` | `vista.show()` abre uma janela | Compartilhada na sessão |
| Marimo | `import rebimboca.marimo as bim` | `vista.show()` devolve um widget | Por vista |

Os três ambientes usam os mesmos estilos, seleções, presets e `bim.update(...)`.
Toda vista aceita `present(canvas)`, `render()` e `close()`. Apenas o console
acrescenta `bim.session`. Se seu script usava `import rebimboca as bim` com
`show()` ou `session`, troque a importação pela do ambiente correspondente.

## Primeira vista no console

Com Python 3.15 e Poetry, na raiz do repositório, execute

```sh
poetry install
poetry run rebimboca
```

No console, substitua o caminho pelo do seu arquivo IFC. O comando já
oferece `bim` e os atalhos. A importação também permite usar o exemplo
em um script.

```python
import ifcopenshell as ifc
import rebimboca.console as bim

modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo)
vista.show()

paredes = modelo.by_type("IfcWall")
vista.overlay = bim.presets.ghost @ paredes
```

As paredes ficam translúcidas. Experimente trocar o destaque com a
janela aberta.

```python
vista.overlay = bim.Style(color="tomato") @ paredes
del vista.overlay
```

## Aparência inicial

As vistas usam `bim.presets.default` como base, com fundo cinza-azulado
claro e as aparências do IFC. Use `vista.style` para a representação de
trabalho e `vista.overlay` para estudos temporários.

```python
papel = bim.Style(background="ivory")
vista.style = papel
outra = bim.View(source=modelo, style=papel)

vista.style = bim.Style(papel, background="white")  # Variação local
papel.background = "gray"  # Muda o fundo de quem ainda o herda
vista.overlay = bim.Style(color="tomato") @ paredes
del vista.overlay  # Preserva o fundo branco
vista.style = papel  # Volta a acompanhar o fundo compartilhado
del vista.style  # Volta ao padrão da Rebimboca
```

Atribuir um estilo preserva sua identidade. Editar `vista.style.background`
altera o objeto associado e pode afetar outras vistas. Para uma mudança
local, atribua uma variação à camada desejada.

`None` significa ausência de declaração local. `bim.Style(papel, color=None)`
herda a cor de `papel`. Depois da criação, `estilo.color = None` equivale a
`del estilo.color`. Se o valor vier de `dict.get()`, uma chave ausente pode
remover uma declaração existente.

## Composição

Cada camada aceita um `Style` ou uma restrição criada com `@`. Combine fontes com
`bim.Style(a, b)`. A última fonte vence por propriedade e declarações
locais têm prioridade. A posição de `@` determina o alcance.

```python
azul = bim.Style(color="blue")
geral = bim.Style(azul @ paredes, opacity=0.5)  # Opacidade geral
local = bim.Style(azul, opacity=0.5) @ paredes  # Só nas paredes
vista.overlay = local
```

`@` cria uma restrição imutável. Em `regra = azul @ paredes`, `regra.style`
aponta para o próprio `azul`.

Consulte `local.selection()` para ver os elementos atuais. Para mudar a
opacidade só nesta vista e manter a seleção vinculada, use

```python
vista.overlay = bim.Style(azul, opacity=0.3) @ local.selection
```

No console, acrescente uma intervenção com `vista.overlay = bim.Style(vista.overlay, estudo)`.
Em células reativas, componha sempre a partir de uma base estável.
Use `vista.resolve(elemento)` para consultar as propriedades do padrão,
do estilo de trabalho e do estudo, sem o realce do cursor.

## Seleção

Clique para selecionar, use Shift + clique para adicionar ou retirar
elementos e clique no fundo para limpar. No console, as vistas compartilham
a seleção da sessão por padrão. A cor do realce prevalece sobre a do overlay.

```python
bim.presets.selected.color = "cyan"
vista.overlay = bim.Style(color="tomato") @ bim.session.selection()
bim.session.select()  # Limpa a seleção e revela a cor do estudo
```

Crie uma `ActiveSelection` para vincular apenas algumas vistas.

```python
cursor = bim.ActiveSelection()
planta = bim.View(source=modelo, selection=cursor)
detalhe = bim.View(source=cursor, selection=cursor)
cursor.select(paredes)
cursor.select()  # Limpa apenas esse grupo
```

`@ cursor()` fixa o conjunto atual. `@ cursor` acompanha os próximos
cliques, inclusive em outra vista. `vista.selection` identifica o cursor.
O parâmetro opcional `on_change` recebe um `frozenset` a cada mudança,
mesmo se alguma apresentação falhar ao atualizar. Todas as apresentações
de uma vista compartilham o cursor. No console, use `print(bim.session)` para conferir
o cursor, a quantidade de selecionados e o número de apresentações por vista.

## Apresentações e marimo

No marimo, crie a vista e o widget em uma célula estável. Chamadas
sucessivas de `show()` reutilizam o widget até seu fechamento. O tamanho
é aplicado na criação.

```python
import rebimboca.marimo as bim

planta = bim.View(source=modelo)
planta.show(size=(640, 480))
```

Em uma aplicação com canvas próprio, guarde a apresentação retornada.
Para instalar somente o núcleo a partir deste repositório, use
`poetry install --only main`. Acrescente `-E console` ou `-E marimo`
para instalar as dependências opcionais.

```python
import rebimboca as bim

planta = bim.View(source=modelo)
detalhe = bim.View(source=paredes)
painel = planta.present(canvas)
```

Cada apresentação tem câmera e controles próprios. `painel.view = detalhe`
troca a vista e reenquadra o conteúdo no mesmo canvas. `painel.close()`
fecha esse canvas. `planta.close()` fecha todas as apresentações ainda
ligadas à planta. O ambiente controla o loop de eventos.

No [exemplo marimo](examples/ifc_marimo.py), ajuste o caminho do IFC
e execute `poetry run marimo edit examples/ifc_marimo.py`. As células
que criam as apresentações independem do slider. A célula de efeito
substitui o overlay inteiro sem acumular estudos. Feche as apresentações
antes de substituir a célula que as criou.

## Compartilhar uma consulta

Passe uma função diretamente a `@`, `source` ou `exclude`. Se várias vistas
e estudos usarem o mesmo resultado, `bim.Selection` evita repetir a
consulta inicial.

```python
grupo = bim.Selection(lambda: modelo.by_type("IfcWall"))
detalhe = bim.View(source=grupo)
geral = bim.View(source=modelo, overlay=bim.presets.ghost @ grupo)
atuais = grupo()  # Lê o resultado sem consultar o IFC novamente
```

Após editar o IFC, `bim.update(detalhe, geral)` atualiza as duas vistas com
uma única consulta. O conjunto `atuais` permanece fixo. Se já tiver uma restrição
como `regra = azul @ consulta`, reutilize `regra.selection` diretamente.

Para atualizar um estudo ou uma seleção sem vista, use `bim.update(regra)`
ou `bim.update(grupo)`. Mudanças em uma seleção compartilhada chegam aos
seus consumidores, inclusive de outros ambientes. Uma consulta independente
fica fora desse ciclo. Para atualizar geometria, passe as vistas interessadas.

## Trabalhar no console

Cada interpretador tem uma sessão. Use os registros quando quiser recuperar
um objeto por nome entre comandos. Scripts podem continuar usando variáveis
locais sem registrar nada.

```python
from rebimboca.console import Selection, Style, View, session

session.models["Arquitetura"] = modelo
session.styles["Papel"] = Style(background="ivory")
session.selections["Paredes"] = Selection(lambda: modelo.by_type("IfcWall"))
session.views["Principal"] = View(source=modelo, style=session.styles["Papel"])

vista = session.views["Principal"]
vista.overlay = Style(color="tomato") @ session.selections["Paredes"]
vista.show()
print(session)
session.users(session.styles["Papel"])
del vista.overlay
```

No console `poetry run rebimboca`, `models`, `views`, `styles` e `selections`
são atalhos para os registros. `presets` contém os estilos da biblioteca.
Em scripts, use `bim.presets`. No console, `presets.default` acessa o preset e
`styles["default"]` consulta o registro do usuário.

A sessão mantém cada objeto registrado em memória, com um nome único
por categoria. Para reutilizar um nome, remova a entrada primeiro.
`del session.styles["Papel"]` conserva o estilo aplicado à vista.
Fechar a janela conserva a vista registrada. Nada é salvo em disco.
Para liberar memória, remova também os registros que não usa mais e
as referências restantes, incluindo seleções e variáveis Python.
Use `session.anonymous` para recuperar vistas sem nome. A tupla mantém
essas vistas vivas enquanto estiver guardada.

`session.update()` inclui as vistas vivas do console, os estilos e as
seleções registrados. Um estudo guardado apenas em uma variável e sem
vínculo com essas definições requer `bim.update(estudo)`.
`session.update(modelo)` limita a invalidação geométrica ao IFC informado,
mantendo as consultas da sessão. Nenhuma dessas operações relê o disco.

`session.users(objeto)` encontra vistas vivas, inclusive anônimas e
fechadas, pelos vínculos explícitos e pelos arquivos de origem. Consultas
Python podem ter dependências internas que a sessão não conhece.
Para uma regra criada com `@`, `session.users(regra)` verifica o uso
daquela restrição específica, inclusive em composições.

`vista.explain()` investiga o fundo. Para um elemento, `resolved` mostra
as declarações sem realce e `presented` inclui a seleção. Em `decisions`,
a primeira declaração de cada propriedade vence. A consulta não executa
funções de material nem calcula a cor final dos pixels.

## Geometria e materiais

A vista só solicita a geometria dos elementos visíveis. Um elemento
oculto ou com opacidade zero continua na vista e pode ser selecionado.
Ao revelá-lo pela primeira vez, a Rebimboca pode precisar triangulá-lo.
As vistas de um mesmo arquivo compartilham as geometrias já preparadas.

Para aplicar cor, opacidade ou seleção sem alterar o material original,
a Rebimboca pode precisar reconstruí-lo. Materiais personalizados devem
expor as opções do construtor como atributos compatíveis. Um material
com `pick_write=True` pode ser usado diretamente enquanto não houver
alterações de cor ou opacidade, inclusive as de realce da seleção.

## Recursos

- **Vistas** combinam modelos e elementos. Use `exclude` para retirar partes da vista.
- **Estilos** controlam cor, opacidade, visibilidade e materiais [pygfx](https://pygfx.org/) por elemento ou superfície IFC.
- **Consultas vinculadas** aceitam funções que `bim.update(vista)` reavalia após mudanças no modelo.
- **Renderização fora da tela** produz uma imagem RGBA com `vista.render()`.

A biblioteca está em desenvolvimento. Veja os [exemplos em marimo](examples/) para explorar a API.
