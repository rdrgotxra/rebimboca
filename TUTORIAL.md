# Rebimboca: tutorial de possibilidades

A Rebimboca é uma biblioteca Python para explorar modelos IFC visualmente.
Ela foi pensada para quem trabalha com arquitetura, engenharia, gestão de
projetos ou desenvolvimento de ferramentas: a mesma base atende desde uma
investigação rápida no console até uma aplicação própria com canvas.

O ponto central é simples: você descreve **o que quer ver** com objetos
Python e a Rebimboca mantém a representação viva enquanto você programa.
O modelo IFC continua sendo a fonte dos dados; a `View` é uma leitura
possível desse modelo.

> Algumas ideias deste tutorial ainda são possibilidades em construção.
> Elas estão marcadas como tal quando não fazem parte da infraestrutura atual.

## 1. A primeira vista

Com Python, Poetry e o pacote instalado:

```sh
poetry install
poetry run rebimboca
```

O console já disponibiliza a Rebimboca como `bim` e o IfcOpenShell como
`ifc`, além das cinco bibliotecas de objetos prontos. Comece em
`modelo = ifc.open(...)`. Em scripts, inclua os imports.

```python
import ifcopenshell as ifc
import rebimboca as bim
from rebimboca import behavior, camera, environment, material, style

modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo, name="Arquitetura")
vista.show()
```

Também pode escrever `bim.View(modelo, outro_modelo)` e editar `vista.name`. Use `name` para identificar
a janela e `description` para explicar a intenção da vista.

A mesma vista pode rodar em três ambientes:

- **Desktop**: `vista.show()` abre uma janela.
- **Marimo**: `vista.show()` devolve um widget; alterações de `style`
  atualizam a apresentação aberta.
- **Script/headless**: `vista.render()` ou `vista.save()` produzem uma
  imagem sem abrir janela.

## 2. O modelo mental: prancha e ficha

Para usar bem a Rebimboca, vale separar quatro conceitos.

| Conceito | Metáfora | O que faz |
|---|---|---|
| `View` | prancha | escolhe quais elementos entram e qual estilo aplica |
| `Style` | ficha de apresentação | organiza as contribuições em ordem |
| `Material` | acabamento | define a aparência |
| `Behavior` | participação | controla visibilidade e clique |
| `Environment` | ambiente | define o fundo |
| `Selection` | cursor de seleção | guarda os elementos clicados e pode ser compartilhado entre vistas |

O fundo inicial vem de `environment.default`. A vista conserva a aparência
original do IFC onde o estilo não a substitui.

```python
paredes = modelo.by_type("IfcWall")
vista.environment = bim.Environment(background="#f5f2ec")
maquette = bim.Style(material=bim.Material(shading="flat"))

# Estudo temporário: paredes translúcidas
vista.style = maquette, (style.ghost @ paredes)

# Trocar por outro destaque
vista.style = maquette
vista.material = bim.Material(color="tomato") @ paredes

# Remover o destaque, preservando a representação de trabalho
del vista.material
```

**Dica:** use uma tupla para experimentar sem estragar a base. Guarde
`maquette` numa variável e reatribua `vista.style` a partir dela.

## 3. A ficha de apresentação (`Style`)

Um `Style` é uma composição ordenada sem Settings próprios. Você pode criar fichas pequenas
e combiná-las. Passe os estilos de referência em ordem, depois os ajustes locais:

```python
azul = bim.Material(color="blue")
geral = bim.Style(
    material=(azul @ paredes, bim.Material(opacity=0.5))
)  # opacidade geral
local = bim.Material(azul, opacity=0.5) @ paredes  # só nas paredes
vista.material = local
```

As regras de composição são simples:

1. **A última declaração aplicável vence** por propriedade entre materiais e comportamentos:
   `vista.style = base, ajuste` aplica `ajuste` depois de `base`.
2. **A declaração local vence sua fonte**:
   `bim.Material(azul, color="red")` declara vermelho localmente.
3. **`@` restringe a aplicação**:
   `estilo @ elementos` aplica todas as contribuições ao conjunto.
   O ambiente e estilos que o incluem, mesmo indiretamente, rejeitam `@`.
4. **A tupla preserva as referências.** Ela não possui declarações locais.
   Para criar uma ficha com ajustes próprios, use
   `bim.Style(maquette, ghost, material=bim.Material(opacity=0.5))`.

Use `Behavior` para as três primeiras propriedades e `Material` para as demais:

- `visible`: mostra ou esconde a parte atingida;
- `selectable`: controla se um clique nessa parte seleciona o elemento;
- `highlightable`: permite o realce automático sem alterar a seleção;
- `opacity`: opacidade que substitui a original;
- `color`: cor uniforme sobre a aparência IFC.

`Environment` define o fundo e as luzes da vista inteira. Experimente
apagar as luzes e alternar entre emissão própria e uma cor uniforme:

```python
cena = bim.Environment(
    background="black", ambient_intensity=0, sun_intensity=0
)
acabamento = bim.Material(color="ivory", emissive="tomato")
vista.environment = cena
vista.material = acabamento
acabamento.emissive_intensity = 0  # Apaga, preservando a cor de emissão
del acabamento.emissive_intensity  # Volta à intensidade padrão 1
acabamento.model = "unlit"  # Marfim, mesmo no escuro
acabamento.wireframe = True  # Triângulos da geometria IFC
acabamento.wireframe = False
del acabamento.model  # Phong volta a usar a emissão
del vista.environment
```

Para comparar sombras, escolha uma direção oblíqua e observe o encontro
entre paredes e lajes. Experimente cada linha com a janela aberta:

```python
sol = bim.Environment(
    shadows=True, sun_direction=(3, -4, 4), ambient_intensity=0.4
)
paredes_ao_sol = bim.Behavior()
vista.environment = sol
vista.material = bim.Material(color="ivory", opacity=1)
vista.behavior = paredes_ao_sol @ paredes
sol.sun_direction = (-3, 4, 4)
paredes_ao_sol.cast_shadow = False
paredes_ao_sol.receive_shadow = False
del vista.environment
```

Para experimentar um acabamento, use `Material` diretamente na vista.
Para combinar famílias, use `bim.Style(material=tinta, behavior=clique)`. Para materiais, use `vista.material`:

```python
argila = bim.Material(color="ivory", shading="flat")
vista.material = argila
regras = argila, bim.Material(color="#ff6347") @ paredes
vista.material = regras
estudo = bim.Style(material=regras)
vista.environment = bim.Environment(background="linen")
del vista.material
vista.style = estudo
assert estudo.material == regras
assert vista.resolve() == {"background": "linen"}
```

As fontes são fixas. Para experimentar outra composição, reatribua
`vista.style`. Para ajustar a argila em todos os usos, edite `argila.color`.
Nas paredes, a cor de `alert` vence e o sombreamento continua `flat`.
Inverta as fontes em `vista.material = regras[1], argila`
e as paredes voltam ao marfim.

`bim.Material(model="pbr", roughness=0.35, metallic=0.8)` usa o modelo
metallic-roughness do `MeshStandardMaterial` do pygfx. Os dois fatores
aceitam valores de 0 a 1, com padrões 0,5 e 0. `metallic` corresponde a
`metalness` no pygfx. Phong continua sendo o padrão. Os três modelos
preservam os valores declarados mesmo quando estão inativos.

Os nomes em minúsculas dão acesso a objetos prontos. Aplique cada um ao
canal correspondente. Para criar uma variação, use o construtor da família:

```python
vista.style = style.maquette
vista.material = bim.Material(material.wood, roughness=0.8) @ "IfcDoor"
vista.behavior = behavior.hidden @ "IfcRoof"
vista.environment = environment.studio
vista.camera = camera.isometric
```

A maquete usa `material.cardboard` e troca o acabamento das partes
transparentes por `material.acrylic`. Para voltar à navegação livre e
realçar as paredes sobre um contexto claro:

```python
del vista.material
del vista.behavior
del vista.environment
del vista.camera
vista.style = style.ghost, style.highlight @ paredes
```

O realce troca a cor. As paredes ainda herdam a opacidade e o comportamento
de `style.ghost`. Para manter as paredes com o acabamento IFC, use
`vista.style = style.ghost @ (vista.source - paredes)`.

Os presets são compartilhados. Para editar uma variação de `ghost`,
acrescente referências próprias e ajuste-as com a vista aberta:

```python
acabamento = bim.Material(opacity=0.6)
interacao = bim.Behavior(selectable=True)
vista.style = (
    bim.Style(style.ghost, material=acabamento, behavior=interacao) @ paredes
)
interacao.selectable = False
acabamento.opacity = 0.4
del interacao.selectable  # Volta a seguir o preset
```

## 4. Explorando o IFC

A Rebimboca não esconde o IfcOpenShell. Você consulta o modelo como
quiser e passa as entidades para a vista:

```python
paredes = modelo.by_type("IfcWall")
portas = modelo.by_type("IfcDoor")
janelas = modelo.by_type("IfcWindow")

vista.style = bim.Style(
    (style.ghost @ paredes),
    material=bim.Material(color="#ff9e64", opacity=0.8) @ janelas,
)
```

Também é possível buscar um elemento específico pelo IFC:

```python
elemento = modelo.by_guid("25BYCZtVr0381o19W$b0n3")
vista.style = style.alert @ elemento
```

**Dica:** ao receber um arquivo, a vista filtra produtos sem representação
gráfica e exclui espaços e volumes de abertura. Uma consulta direta ao
modelo pode encontrar mais entidades do que a vista contém; isso é normal.

### Quando usar `source` em vez de esconder

- `bim.View()` começa vazia. Atribua `vista.source` para preenchê-la.
- `source` aceita um modelo, vários modelos ou elementos IFC.
- Usar elementos em `source` é útil para uma vista focada: reduz o
  universo percorrido, a memória e o trabalho de triângulo, além de deixar
  o enquadramento restrito àqueles elementos.
- Use `Behavior(visible=False)` ou `ghost` para manter o conteúdo na vista
  e apenas mudar a aparência ou a visibilidade visual.

```python
# Vista focada apenas em um conjunto
detalhe = bim.View(name="Paredes", source=paredes)

# Vista com um subconjunto de modelos
estrutura = bim.View(name="Estrutura", source=[modelo_estrutural])
```

### Uma fonte ligada ao cursor

```python
cursor = bim.Selection()
detalhe = bim.View(source=cursor)
cursor.set("parede", "terreno")
detalhe.source -= ("terreno",)
assert cursor() == {"parede", "terreno"}
assert detalhe.source() == {"parede"}

fixa = bim.View(source=detalhe.source())
viva = bim.View(source=detalhe.source)
cursor.set("porta")
assert fixa.source() == {"parede"}
assert viva.source() == {"porta"}
```

As operações `-=`, `&=` e `|=` em `source` recompõem só aquela vista.
Em `selection` elas editam o cursor compartilhado. Trocar a fonte de
`detalhe` depois da composição preserva o vínculo de `viva` com o cursor
original. Para congelar a própria vista, use `detalhe.source = detalhe.source()`.

### Retirar da vista o que você acabou de selecionar

Depois de selecionar elementos pelo mouse, execute no console

```python
retirados = vista.selection()
vista.source -= retirados
vista.selection.set()
```

Para partir de todo o modelo, use `vista.source = modelo - retirados`.
Para restaurar todo o conteúdo, use `vista.source = modelo`. Essas
operações preservam o arquivo IFC.

## 5. Seleção como linguagem compartilhada

Clique seleciona; Shift + clique adiciona ou retira um elemento; clicar no
fundo limpa a seleção. Por padrão, todas as vistas compartilham `bim.selection`.

```python
bim.selection.set(paredes)  # seleção programática
print(bim.selection())  # conjunto atual
bim.selection.set()  # limpa
```

Seleções e conjuntos de elementos podem ser combinados com operadores de
conjunto. O resultado acompanha a seleção, de qualquer lado que ela esteja:

```python
paredes_selecionadas = bim.selection & paredes
paredes_marcadas = paredes & bim.selection
selecionados_sem_portas = bim.selection - portas
todos = bim.selection | paredes
vista.style = style.alert @ paredes_selecionadas

# Listas comuns usam os operadores de conjunto do Python (snapshot):
externas = [p for p in paredes if "Externa" in (p.Name or "")]
internas = set(paredes) - set(externas)
```

Vincular um estilo à seleção cria uma regra viva:

```python
vista.material = bim.Material(color="tomato", opacity=0.5) @ bim.selection
```

Agora, cada novo clique atualiza a regra. Para uma regra fixa, parando no
conjunto atual:

```python
alvos = vista.selection()
anterior = vista.material
vista.material += (bim.Material(color="yellow", opacity=0.5) @ alvos,)
# depois, para voltar:
vista.material = anterior
```

### Vistas com seleção compartilhada

O caso de uso clássico é ter uma planta/3D/detalhe apontando para o mesmo
elemento:

```python
import asyncio

import rebimboca as bim


async def main():
    vista_3d = bim.View(source=modelo, name="3D")
    vista_planta = bim.View(source=modelo, name="Planta")
    vista_3d.show()
    vista_planta.show()
    await asyncio.Event().wait()


# em um script; no console interativo ou no Marimo o host controla o loop
asyncio.run(main())
```

As duas janelas pertencem ao mesmo processo e usam o mesmo cursor; clicar
em uma destaca o mesmo elemento na outra. Para grupos independentes:

```python
cursor = bim.Selection()
planta = bim.View(source=modelo, name="Planta", selection=cursor)
detalhe = bim.View(name="Detalhe", source=cursor, selection=cursor)
cursor.set(paredes)
```

O parâmetro `on_change` recebe um `frozenset` a cada mudança e é útil para
alimentar tabelas, dashboards ou painéis próprios:

```python
def mostrar_selecao(elementos):
    print([e.GlobalId for e in elementos])


cursor = bim.Selection(on_change=mostrar_selecao)
```

### Impedir o clique sem esconder

```python
vista.behavior = bim.Behavior(selectable=False) @ paredes
```

O clique atravessa essas paredes e pode selecionar o que está atrás. A
seleção programática continua funcionando normalmente. Estilos superiores
podem restaurar `selectable=True` para exceções.

**Dica:** use `selectable=False` para fundos, entorno ou contexto que você
quer ver mas não quer que roube o clique. Para realmente tirar da vista,
filtre `source`; para apenas ocultar, use `visible=False` ou
`opacity=0`.

## 6. Investigando decisões e trabalho em andamento

Guarde referências em variáveis. Para organizar várias vistas no console,
um dicionário Python permite escolher os nomes e a duração dessas referências.

```python
vistas = {"geral": vista, "paredes": detalhe}
print(vistas["geral"])
print(vista.style)
print(vista.selection())
```

Para entender por que um elemento está com determinada aparência:

```python
print(vista.resolve(parede))
print(vista.explain(parede))
```

`vista.resolve(parede)` reúne propriedades de materiais e comportamentos sem o
realce automático. Para incluir regras de uma superfície, use
`vista.resolve(parede, surface=superficie)`. `vista.resolve()` consulta só
o ambiente efetivo. `estudo.resolve()` reúne o conteúdo irrestrito. Para consultar a
apresentação de uma parede use `estudo.resolve(parede)`. Já `vidro.resolve()`
em um `Material` inclui suas declarações locais e herdadas.

Em `vista.explain(parede)`, compare `resolved` com `presented` para ver o
efeito da seleção. `decisions` lista as contribuições por prioridade
decrescente. Procure `status == "winner"` para identificar a origem do
valor apresentado. Uma consulta sem dados (`missing`) pode aparecer antes
da vencedora. Se faltar a superfície (`pending`), passe `surface=superficie`.
Um valor em espera (`waiting`) pode vencer se a consulta não encontrar dados.
Cada entrada traz a camada (`layer`), o valor (`value`), a definição
(`definition`) e o caminho completo (`path`), inclusive para as demais
contribuições de materiais e comportamentos.

## 7. Consultas vivas e atualização

Um conjunto fixo é congelado na criação. Uma função sem argumentos mantém
o vínculo vivo:

```python
def paredes_atuais():
    return modelo.by_type("IfcWall")


vista.style = style.ghost @ paredes_atuais
vista.update()  # reavalia a consulta
```

Isso é útil quando você edita o IFC em memória ou quando uma consulta
depende de uma seleção compartilhada. Durante uma atualização, cada
função é executada uma única vez, mesmo que várias vistas dependam dela.

- `vista.update()` reavalia suas entradas. Outras vistas que compartilham
  consultas ou geometria alterada também podem ser atualizadas.
- `bim.update(modelo)` limita a invalidação geométrica ao arquivo e
  reavalia todas as consultas vivas.
- `bim.update()` atualiza todas as vistas e consultas vivas.
- Nenhuma dessas operações relê o arquivo do disco.

**Dica:** para respostas reativas, componha sempre a partir de uma base
estável. Não faça `vista.material += (regra,)` em célula que
reexecuta, pois os estudos se acumulam; guarde as partes em variáveis.

## 8. Imagens, relatórios e renderização headless

Para gerar uma figura sem abrir janela:

```python
rgba = vista.render(size=(1200, 800))
```

O resultado é um array NumPy RGBA enquadrado automaticamente no conteúdo
visível. Para gravar um PNG sem dependências externas:

```python
vista.save("estudo.png", size=(1200, 800))
```

`render()` é útil quando você quer processar os pixels; `save()` é o
caminho curto para relatórios, documentação, miniaturas e comparação de
opções.

```python
# Exemplo de fluxo para um relatório
vista.material = bim.Material(color="#ff9e64", opacity=0.9) @ modelo.by_type(
    "IfcWindow"
)
vista.save("relatorio.png", size=(1600, 1000))
vista.material = None
```

**Dica:** `render()` usa uma apresentação temporária; ele não altera a
câmera da janela aberta. Use-o para imagens reproduzíveis, não para
capturar o enquadramento manual de uma janela.

## 9. Marimo e aplicações com canvas próprio

No Marimo, crie a vista em uma célula estável e mostre-a noutra:

```python
import ifcopenshell as ifc
import marimo as mo
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
vista = bim.View(source=modelo, name="Arquitetura")
```

```python
vista.show(size=(760, 540))
```

```python
opacidade = mo.ui.slider(0, 1, step=0.1, value=0.4)
opacidade
```

```python
paredes = modelo.by_type("IfcWall")
vista.material = (
    bim.Material(color="#ffd489", opacity=opacidade.value) @ paredes
)
```

Alterações de `style` atualizam o widget aberto sem chamar
`show()` novamente.

Para uma aplicação própria:

```python
painel = vista.present(canvas)
painel.view = outra_vista  # troca a vista e reenquadra no mesmo canvas
painel.close()
```

Sem câmera atribuída, cada apresentação tem câmera livre e controles
próprios. O ambiente fornece o canvas e controla o loop de eventos.

## 10. Câmera compartilhada

Para controlar o POV explicitamente ou compartilhar o mesmo ponto de vista
entre views:

```python
perspectiva = bim.Camera(
    "perspective",
    position=(30, -20, 12),
    target=(0, 0, 2),
    up=(0, 0, 1),
    fov=45,
)
vista_3d.camera = perspectiva
vista_detalhe.camera = perspectiva

perspectiva.position = (35, -22, 14)
perspectiva.target = (0, 0, 2)
```

`Camera` também pode ser `"orthographic"`, usando `width`, `height`, `zoom`
e, se quiser, `depth_range`. O POV é sempre em coordenadas de mundo do IFC,
não nas coordenadas internas de cada layout.

`Camera` segue as mesmas regras de herança e edição de `Material`.
A apresentação enquadra a geometria visível e usa o centro dos limites como
pivô quando faltam posição e alvo. `direction` aponta do observador para a cena.
Com `position` e `target`, esses dois pontos definem a direção.

```python
base = bim.Camera(projection="perspective", fov=45)
orbita = bim.Camera(base, target=vista.selection)
vista.style = bim.Style(camera=orbita)
vista.camera = bim.Camera(zoom=1.2)  # Ajuste local sobre o estilo
base.projection = "orthographic"  # Preserva fov para a próxima perspectiva
orbita.direction = (0, 0, -1)
orbita.up = (0, 1, 0)
del vista.camera  # Restaura a câmera do estilo
```

`target` aceita coordenadas de mundo, um produto, um conjunto, `vista.source`,
a seleção viva ou `vista.selection()` para congelar os membros. O alvo usa o
centro dos limites das partes visíveis do conjunto. Se ele ficar vazio, cada
apresentação conserva o último centro válido durante o vínculo. `width` e
`height` dimensionam a projeção; `depth_range` define os planos de recorte.

A navegação por mouse preserva as declarações. Câmeras de estilo permitem
navegação independente. Para sincronizar a navegação entre vistas abertas,
atribua a mesma câmera diretamente às duas, com as mesmas propriedades
efetivas. `render()` cria outra apresentação a partir da declaração.
Sem câmera local ou herdada, cada apresentação usa sua câmera livre.
`vista.explain()["camera"]` mostra os valores declarados efetivos e suas origens.

## 11. Receitas para estudos visuais

Em `@`, uma string pode corresponder à classe IFC (incluindo subclasses,
sem distinguir maiúsculas), ao `GlobalId`, `Tag`, número STEP (`"#42"` ou
`"42"`), nome do tipo ou nome de um material associado, inclusive herdado.
Nomes e identificadores exigem correspondência exata. O nome do produto
não entra na busca. Uma correspondência de produto vale para todas as suas
faces; `IfcSurfaceStyle.Name` também pode corresponder só à superfície.
Se houver coincidência entre nomes ou arquivos, passe a entidade desejada
ou encadeie outra condição, como `vidro @ "ifcwindow" @ acabamento`.

`style.default` compõe um ambiente com `style.selected @ bim.selection`.
Cada vista usa seu próprio cursor para o realce automático. Quando a regra
vencedora de uma propriedade depende desse cursor, a declaração explícita
prevalece. Por exemplo, `bim.Material(color="red") @ vista.selection`
mantém a cor vermelha e recebe opacidade 1. Uma cor geral ou aplicada a uma
captura `vista.selection()` continua sujeita ao realce.


### Destacar elementos por tipo ou por nome

```python
forros = modelo.by_type("IfcCovering")
vista.material = bim.Material(color="red", opacity=1) @ forros
```

### Transformar o modelo em um estudo noturno ou temático

```python
paleta = (
    bim.Material(color="#2a3354") @ modelo.by_type("IfcWall"),
    bim.Material(color="#ff9e64") @ modelo.by_type("IfcWindow"),
    bim.Material(color="#1a2036") @ modelo.by_type("IfcSlab"),
)
vista.style = bim.Style(material=paleta)
vista.environment = bim.Environment(background="#0b1020")
```

### Reduzir o peso visual do contexto

Use `ghost` para projetar o conjunto como uma silhueta leve. As paredes
sobrepostas compartilham a mesma máscara. Para preservar os acabamentos
e acumular transparência, use `bim.Material(opacity=0.25)`. Para clicar no
contexto, use `bim.Style(style.ghost, behavior=bim.Behavior(selectable=True))`.

```python
vista.style = bim.Style(
    style.ghost @ paredes,
    behavior=bim.Behavior(visible=False) @ modelo.by_type("IfcSite"),
)
```

### Especializar um acabamento

Comece sem abrir uma janela. Use dois nomes fictícios para conferir a
diferença entre a janela e sua superfície.

```python
argila = bim.Material(shading="flat", color="ivory")
translucido = bim.Material(opacity=0.3, blend="weighted_blend")
vidro = bim.Material(translucido, color="lightblue")
assert vidro.composition == (translucido,)
regra = vidro @ "janela" @ "vidro"
assert regra.source is vidro
assert len(regra.selections) == 2
acabamentos = bim.Style(material=(argila, regra))
aro = acabamentos.explain("janela", surface="aro")["appearance"]
painel = acabamentos.explain("janela", surface="vidro")["appearance"]
assert aro["resolved"] == argila.declared
assert painel["resolved"]["shading"] == "flat"
assert painel["resolved"]["opacity"] == 0.3
vidro.opacity = 0.8
translucido.opacity = 0.5
assert vidro.resolve()["opacity"] == 0.8
del vidro.opacity
assert vidro.opacity is None
assert vidro.resolve()["opacity"] == 0.5
```

Para `Style`, `Behavior` e `Material`, cada alvo de `@` precisa conter o elemento,
a superfície ou o nome exato de um `IfcSurfaceStyle`. A janela atende ao
primeiro alvo e o vidro ao segundo. `regra.selections` guarda os vínculos;
`regra.selection` só está disponível com um único alvo.

Volte ao modelo. Confira os nomes originais antes de escolher quais
superfícies representam vidro. Substitua o critério conforme o arquivo.

```python
superficies = modelo.by_type("IfcSurfaceStyle")
print([s.Name for s in superficies])
vidros = [s for s in superficies if "vidro" in (s.Name or "").lower()]
janelas = modelo.by_type("IfcWindow")
papel = bim.Style(material=(argila, vidro @ janelas @ vidros))
vista.environment = bim.Environment(background="ivory")
vista.style = papel
vista.material = bim.Material(color="tomato") @ paredes
if janelas and vidros:
    print(vista.explain(janelas[0], surface=vidros[0])["appearance"])
```

Em `appearance`, `resolved` inclui materiais e comportamentos. Com uma entidade
`IfcSurfaceStyle`, compare `original` (cor e opacidade IFC) com `effective`
(aparência enviada ao renderer). Para deixar o clique atravessar só os
vidros, acrescente `bim.Behavior(selectable=False) @ janelas @ vidros` à tupla.
O mesmo recorte funciona com `visible=False` ou `opacity=0.5`.

A consulta aceita o par indicado.
Só a geometria extraída confirma quais pares existem. Uma lista vazia
não afeta nada. Use apenas `vista.material = vidro @ vidros` para manter
os outros acabamentos do arquivo, sem a base de argila. Uma função sem
argumentos depois de `@` pode renovar a seleção com `bim.update()`.

### Mudar o sombreamento preservando as cores e transparências

```python
plano = bim.Material(shading="flat")
vista.material = plano
plano.opacity = 1
del plano.opacity
```

O último comando recupera a transparência do modelo. Para migrar um
mapeamento antes usado como `material=tabela.get`, converta os valores
em definições e monte as regras explicitamente.

```python
tabela = {s: vidro for s in vidros}
vista.material = tuple(m @ s for s, m in tabela.items())
```

`argila.pygfx` produz uma prévia nativa independente para uso externo,
com branco e opaco como padrões sem IFC. `Material` recebe apenas
materiais irrestritos. Distribua os acabamentos com `Style` ou
diretamente em `vista.material`. Usar uma instância pygfx ou
função diretamente como camada de `vista.style` levanta `TypeError`.

### Comparar duas opções

```python
opcao_a = bim.View(
    source=modelo,
    name="Opção A",
    environment=bim.Environment(background="ivory"),
)
opcao_b = bim.View(
    source=modelo,
    name="Opção B",
    environment=bim.Environment(background="#0b1020"),
)
```

Abra as duas na mesma sessão e use a seleção compartilhada para comparar
o mesmo elemento nas duas propostas. Uma `Camera` compartilhada sincroniza
o POV entre as opções; um divisor arrastável com antes/depois ainda é uma
possibilidade futura.

## 12. Extensões: novos tipos de propriedades

Até aqui, o `Style` foi usado como objeto. Para quem desenvolve um host,
plugin ou painel próprio, é possível criar um **esquema** com novos
`Setting`s:

```python
class SectionMaterial(bim.Material):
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


estudo = SectionMaterial(line_width=2.5, hatch="diagonal")
props = estudo.resolve(parede)  # {"line_width": 2.5, "hatch": "diagonal"}
```

Use `Material` para propriedades por elemento ou superfície.
Estenda `Environment` para condições globais da vista.
`Setting` oferece validação, herança e metadados `default` e `doc` somente leitura.
Settings de uma subclasse são recebidos como palavras-chave na própria
subclasse.

Um ponto importante: **um setting customizado não muda a apresentação
padrão sozinho**. A apresentação padrão interpreta os settings nativos
(`visible`, `selectable`, `opacity`, `color`, `background`) e os acabamentos.
Um host customizado pode ler `view.resolve(elemento)` e interpretar
`hatch`, por exemplo:

```python
def desenhar_parede_com_hachura(view, parede):
    props = view.resolve(parede)
    espessura = props.get("line_width", SectionMaterial.line_width.default)
    padrao = props.get("hatch", SectionMaterial.hatch.default)
    # desenhar no canvas do host usando espessura e padrao...
```

Funções armazenadas em settings customizados são dados: `resolve`,
`explain` e `repr` não as executam. O host decide o contrato e o momento
de avaliação. Para aceitar funções como dados, use `object` ou
`collections.abc.Callable` como regra.

**Dica:** um plugin deve expor objetos prontos ou presets para o usuário
final, em vez de exigir que ele instancie subclasses de definições.

### Possibilidades abertas por essa extensão

Ainda em construção, mas diretamente favorecidas por esse esquema:

- anotações e etiquetas 3D/2D;
- propriedades de status, fase, custo ou risco lidas por dashboards;
- filtros e mapas de calor por dados externos ao IFC;
- integração com agentes e scripts que criam vistas e estilos em um
  console persistente;
- hosts com canvas próprio, ferramentas de medição, cortes e seções;
- plugins que combinam `Setting`s customizados com seleção compartilhada.

## 13. Possibilidades futuras (visão de produto)

A Rebimboca está sendo construída como **infraestrutura**: composição de
vistas, seleção viva, estilos declarativos, consultas vinculadas e
apresentação desacoplada. Sobre essa base, alguns recursos finais podem
ser imaginados:

- **Anotações e marcações**: comentários, etiquetas, setas e destaques
  presos a elementos por GUID.
- **Medição e corte**: seções, planos de corte, ferramentas de distância
  e área.
- **Mapas de calor e filtros**: colorir por propriedade IFC, quantidade,
  status de tarefa, custo, fase ou resultado de análise.
- **Comparação de versões**: carregar duas revisões do IFC e destacar
  elementos adicionados, removidos ou alterados.
- **Dashboards sincronizados**: tabelas e gráficos alimentados por
  `Selection.on_change` e consultas vinculadas.
- **Revisão e colaboração**: links profundos por GUID, listas de
  pendências e sessões de revisão.
- **Automação e agentes**: um console persistente ou serviço que recebe
  comandos e mantém vistas e estilos vivos para investigação.
- **Apresentações e narrativas**: roteiros de vistas, imagens em lote,
  animações e trajetórias de câmera.

Nenhuma dessas ideias é obrigatória para usar a biblioteca hoje. Elas
servem como direção: a Rebimboca tenta manter a API pequena para que
esses recursos sejam construídos em cima da mesma composição de `View`,
`Style`, `Selection` e `Presentation`, sem duplicar conceitos.

## 14. Dicas rápidas

- **Comece pelo `source` certo.** Quanto menos elementos na vista, mais
  rápida a geometria e mais claro o enquadramento.
- **Use tuplas para experimentar** e guarde a base numa variável para
  restaurar depois.
- **Use `@` para recortar uma regra**; use `Style(*fontes)` para compor fichas.
- **`None` e `del` limpam declarações**; uma declaração local vence a
  herança.
- **Guarde vistas e estilos em variáveis.** O nome é apenas um rótulo.
- **Selecione programaticamente** com `vista.selection.set(...)` quando
  quiser destacar algo sem depender de clique.
- **Use `selectable=False`** em contexto que deve ficar visível mas não
  roubar o clique.
- **Várias janelas com seleção compartilhada** precisam nascer no mesmo
  processo; no desktop, use um console persistente em vez de relançar
  scripts.
- **`explain` antes de adivinhar** quando uma cor ou visibilidade não
  estiver como esperado.
- **`render()` é para imagens reproduzíveis**; o enquadramento manual da
  janela é controlado pelo usuário.
- **Em consultas vivas, componha a partir de uma base estável** e chame
  `bim.update(...)` depois de editar o modelo em memória.

No fim, a Rebimboca serve como uma bancada de investigação: o arquiteto
ganha leitura visual e comparação; o gestor ganha destaque de exceções e
relatórios; o programador ganha uma API pequena para compor, consultar,
selecionar, renderizar e estender sem sair do Python.
