# Rebimboca

**Keep BIM simple, stupid!**

*An open-source Python library for exploring the beauty and complexity of BIM.*

Rebimboca é uma biblioteca Python para explorar modelos IFC em 3D.
Você pode consultar o modelo com [IfcOpenShell](https://ifcopenshell.org/),
destacar elementos e acompanhar as mudanças na janela enquanto escreve código.

## Uma API para scripts, console e Marimo

Use `import rebimboca as bim` nos três ambientes. `vista.show()` usa
o backend escolhido pelo rendercanvas. No desktop abre uma janela.
No Marimo devolve um widget. Para fornecer seu próprio canvas use
`vista.present(canvas)`. Para obter pixels use `vista.render()`.

Nesta branch experimental, substitua as importações de
`rebimboca.console` e `rebimboca.marimo` pela importação acima.
A sessão e seus registros foram removidos. Mantenha referências Python
às definições que quiser reutilizar, inclusive no console.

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
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
vista = bim.View(name="Arquitetura", source=modelo)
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
trabalho e `vista.overlay` para estudos temporários. Cada vista começa com
duas camadas locais distintas: `vista.style` e `vista.overlay` são `Style()`
vazios que não contribuem para a aparência.

```python
papel = bim.Style(background="ivory")
vista.style = papel
outra = bim.View(source=modelo, style=papel)

vista.style = bim.Style(papel, background="white")  # Variação local
papel.background = "gray"  # Muda o fundo de quem ainda o herda
vista.overlay = bim.Style(color="tomato") @ paredes
del vista.overlay  # Preserva o fundo branco e deixa um Style() vazio
vista.style = papel  # Volta a acompanhar o fundo compartilhado
del vista.style  # Volta ao padrão da Rebimboca
```

Em repouso, cada camada é um `Style` local e exclusivo da vista, então é
possível editá-la diretamente sem criar um novo estilo:

```python
del vista.style
vista.style.background = "black"  # A camada vazia continua editável
vista.style.empty  # False depois da declaração
del vista.style
vista.style.empty  # True
```

`None` e `del` têm o mesmo efeito nas camadas: descartam o objeto que estava
naquela camada **só nesta vista** e instalam um `Style()` vazio novo. O
objeto anterior continua intacto para outras vistas que o compartilham. Para
remover um estudo, use `vista.overlay = None` ou `del vista.overlay`; a mesma
regra vale para `vista.style`. Uma camada vazia também pode ser consultada
com `vista.style.empty` e `vista.overlay.empty`.

Atribuir um estilo preserva sua identidade. Editar `vista.style.background`
altera o objeto que está na camada e pode afetar outras vistas que
compartilham esse estilo. Para uma mudança local, atribua uma variação à
camada desejada.

Nas propriedades de um `Style`, `None` significa ausência de declaração
local. `bim.Style(papel, color=None)` herda a cor de `papel`. Depois da
criação, `estilo.color = None` equivale a `del estilo.color`. Se o valor vier
de `dict.get()`, uma chave ausente pode remover uma declaração existente. Um
`Style` está vazio quando não tem fontes nem declarações locais; consulte
`estilo.empty`.

`vista.resolve(None)` e `vista.explain(None)` consultam a vista inteira,
assim como as chamadas sem argumento. Para consultar um elemento, passe-o
explicitamente.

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

Para acrescentar uma intervenção à camada atual, use `vista.overlay = bim.Style(vista.overlay, estudo)`; funciona também quando o overlay está vazio.
Em células reativas, componha sempre a partir de uma base estável.
Use `vista.resolve(elemento)` para consultar as propriedades do padrão,
do estilo de trabalho e do estudo, sem o realce do cursor.

## Seleção

Clique para selecionar, use Shift + clique para adicionar ou retirar
elementos e clique no fundo para limpar. Por padrão, todas as vistas do interpretador compartilham
`bim.selection`, inclusive no Marimo. A cor do realce prevalece sobre a do overlay.

```python
bim.presets.selected.color = "cyan"
vista.overlay = bim.Style(color="tomato") @ bim.selection()
bim.selection.set()  # Limpa a seleção e revela a cor do estudo
```

Crie uma `Selection` para vincular apenas algumas vistas.

```python
cursor = bim.Selection()
planta = bim.View(source=modelo, selection=cursor)
detalhe = bim.View(source=cursor, selection=cursor)
cursor.set(paredes)
cursor.set()  # Limpa apenas esse grupo
```

`@ cursor()` fixa o conjunto atual. `@ cursor` acompanha os próximos
cliques, inclusive em outra vista. `vista.selection` identifica o cursor.
O parâmetro opcional `on_change` recebe um `frozenset` a cada mudança,
mesmo se alguma apresentação falhar ao atualizar. Todas as apresentações
de uma vista compartilham o cursor. Use `print(bim.views)` para conferir as
apresentações e o número de selecionados de cada cursor. Para isolar um
painel passe `selection=bim.Selection()`. Limpe o cursor ao abandonar
um modelo se ele ainda contiver entidades daquele arquivo.

## Apresentações e marimo

No marimo, crie a vista e o widget em uma célula estável. Chamadas
sucessivas de `show()` reutilizam o widget até seu fechamento. O tamanho
é aplicado na criação.

```python
import rebimboca as bim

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

Passe uma função sem argumentos a `source`, `exclude` ou `@` para manter
a consulta vinculada. Passe o resultado da chamada para fixar os elementos.

```python
def paredes_atuais():
    return modelo.by_type("IfcWall")


detalhe = bim.View(source=paredes_atuais)
regra = bim.presets.ghost @ paredes_atuais
geral = bim.View(source=modelo, overlay=regra)
fixa = bim.View(source=paredes_atuais())

bim.users(paredes_atuais)  # Encontra detalhe e geral sem executar a função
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

Para renovar todas as consultas vivas, inclusive estudos temporariamente
fora das vistas, use `bim.update()`. Com arquivos IFC como argumentos,
`bim.update(modelo)` limita a invalidação geométrica aos arquivos indicados,
mas ainda reavalia todas as consultas. Uma consulta inválida pode interromper
essa operação. Prefira `bim.update(vista)` para investigações independentes.
Nenhuma dessas operações relê o disco.

## Encontrar o trabalho em andamento

```python
papel = bim.Style(name="Papel", background="ivory")
estudo = bim.Style(papel, bim.presets.ghost @ paredes)
planta = bim.View(name="Planta", source=modelo, style=estudo)

print(bim.views)
print(bim.styles)
print(bim.users(papel))
assert bim.views["Planta"] is planta
assert bim.styles["Papel"] is papel
```

Os inventários são iteráveis de leitura e usam referências fracas.
`name` é opcional, local e definido na construção. Pode se repetir,
inclusive durante a reexecução de células. A consulta por nome levanta
`KeyError` se não houver resultado e `ValueError` se houver mais de um.
Para comparar homônimos use `[v for v in bim.views if v.name == "Planta"]`.

Uma variável mantém o objeto vivo. Uma vista também mantém seus estilos,
e uma janela desktop aberta mantém sua vista. Fechar a janela preserva a
definição enquanto houver outras referências. Dar um nome por si só não
conserva nem salva o objeto. Listas de resultados e conjuntos devolvidos
por `bim.users()` mantêm referências enquanto estiverem guardados.

No console iniciado com `poetry run rebimboca`, digite `views` e `styles`
para ver também as variáveis atuais, inclusive aliases e modelos IFC
reconhecidos na fonte da vista. O resumo de estilos omite camadas vazias
anônimas sem variável, que continuam disponíveis na iteração. Esses nomes
são pistas de leitura. A busca entre colchetes usa somente `name`.
As listas mostram as definições atuais, sem reconstruir expressões
Python anteriores. `bim.presets` contém os estilos compartilhados.

`bim.users(objeto)` encontra vistas vivas por estilo, seleção, consulta, restrição
exata ou arquivo de origem. Uma função pode ocultar outros vínculos.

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
