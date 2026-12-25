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

No console da Rebimboca a biblioteca já está disponível como `bim`. Em
qualquer script Python, importe-a do mesmo jeito:

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
projeto = bim.Project(models=modelo, name="Obra")
vista = bim.View(project=projeto, name="Arquitetura")
vista.show()
```

O `Project` é o registro formal do trabalho aberto: guarda os modelos IFC,
as vistas, os estilos e a seleção padrão. As vistas criadas por
`bim.View(project=projeto, ...)` usam os modelos do projeto como matéria-prima; `source`
continua disponível como override opcional. O `name` é opcional e serve
como pista legível nos inventários; `description` permite guardar uma
frase sobre o que aquela vista ou projeto representa.

A mesma vista pode rodar em três ambientes:

- **Desktop**: `vista.show()` abre uma janela.
- **Marimo**: `vista.show()` devolve um widget; alterações de `style`
  atualizam a apresentação aberta.
- **Script/headless**: `vista.render()` ou `vista.save()` produzem uma
  imagem sem abrir janela.

## 2. O modelo mental: prancha e ficha

Para usar bem a Rebimboca, vale separar quatro conceitos:

| Conceito | Metáfora | O que faz |
|---|---|---|
| `Project` | mesa de trabalho | registra os modelos abertos, as vistas e a seleção padrão |
| `View` | prancha | escolhe quais elementos entram e qual estilo aplica |
| `Style` | ficha de apresentação | reúne declarações sobre aparência e comportamento do ponteiro |
| `Selection` | cursor de seleção | guarda os elementos clicados e pode ser compartilhado entre vistas |

Uma vista tem um único estilo opcional, `vista.style`, acima de
`bim.presets.default`, que dá o fundo inicial e mantém as aparências
originais do IFC quando nada foi declarado.

```python
paredes = modelo.by_type("IfcWall")
maquette = bim.Style(background="#f5f2ec")

# Estudo temporário: paredes translúcidas
vista.style = maquette | (bim.presets.ghost @ paredes)

# Trocar por outro destaque
vista.style = maquette | (bim.Style(color="tomato") @ paredes)

# Remover o estudo, preservando a representação de trabalho
vista.style = maquette
```

**Dica:** componha com `|` para experimentar sem estragar a base. Guarde
`maquette` numa variável e reatribua `vista.style` a partir dela.

## 3. A ficha de apresentação (`Style`)

Um `Style` é um conjunto de declarações. Você pode criar fichas pequenas
e combiná-las:

```python
azul = bim.Style(color="blue")
geral = bim.Style(azul @ paredes, opacity=0.5)  # opacidade geral
local = bim.Style(azul, opacity=0.5) @ paredes  # só nas paredes
vista.style = local
```

As regras de composição são simples:

1. **A regra da direita vence** por propriedade:
   `base | ajuste` aplica `ajuste` depois de `base`.
2. **A declaração local vence sua fonte**:
   `bim.Style(azul, color="red")` declara vermelho localmente.
3. **`@` restringe a aplicação**:
   `estilo @ elementos` só vale para aquele conjunto.
4. **Cada `|` cria um `Style` novo**. Para declarar valores locais sobre
   uma composição, passe-a como fonte: `bim.Style(maquette | ghost,
   opacity=0.5)`.

Os settings nativos hoje incluem:

- `visible`: mostra ou esconde o elemento;
- `selectable`: permite ou impede que o ponteiro selecione o elemento;
- `opacity`: multiplicador de transparência;
- `color`: cor uniforme sobre a aparência IFC;
- `background`: cor de fundo da vista inteira;
- `material`: `bim.Material`, material pygfx ou função que interpreta
  superfícies IFC. Os materiais padrão usam sombreamento `smooth`.

Também existem presets compartilhados e editáveis:

```python
bim.presets.default  # fundo inicial e aparências IFC
bim.presets.ghost  # opacidade 0.3
bim.presets.hidden  # visible=False
bim.presets.visible  # visible=True
bim.presets.selected  # realce da seleção; cor laranja por padrão
bim.presets.alert  # destaque de alerta
```

Como os presets são objetos compartilhados, editar `bim.presets.ghost`
altera todos os usos ainda vivos. Para uma variação local:

```python
vista.style = bim.Style(bim.presets.ghost, opacity=0.6) @ paredes
```

## 4. Explorando o IFC

A Rebimboca não esconde o IfcOpenShell. Você consulta o modelo como
quiser e passa as entidades para a vista:

```python
paredes = modelo.by_type("IfcWall")
portas = modelo.by_type("IfcDoor")
janelas = modelo.by_type("IfcWindow")

vista.style = (bim.presets.ghost @ paredes) | (
    bim.Style(color="#ff9e64", opacity=0.8) @ janelas
)
```

Também é possível buscar um elemento específico pelo IFC:

```python
elemento = modelo.by_guid("25BYCZtVr0381o19W$b0n3")
vista.style = bim.presets.alert @ elemento
```

**Dica:** ao receber um arquivo, a vista filtra produtos sem representação
gráfica e exclui espaços e volumes de abertura. Uma consulta direta ao
modelo pode encontrar mais entidades do que a vista contém; isso é normal.

### Quando usar `source` em vez de esconder

- `bim.View(project=projeto, ...)` sem `source` usa todos os `projeto.models`.
- `source` é um override opcional de matéria-prima: pode ser um modelo,
  uma lista de modelos do projeto ou um conjunto de elementos IFC.
- Usar elementos em `source` é útil para uma vista focada: reduz o
  universo percorrido, a memória e o trabalho de triângulo, além de deixar
  o enquadramento restrito àqueles elementos.
- Use `Style(visible=False)` ou `ghost` para manter o conteúdo na vista
  e apenas mudar a aparência ou a visibilidade visual.

```python
# Vista focada apenas em um conjunto
detalhe = bim.View(project=projeto, name="Paredes", source=paredes)

# Vista com um subconjunto de modelos
estrutura = bim.View(
    project=projeto, name="Estrutura", source=[modelo_estrutural]
)
```

## 5. Seleção como linguagem compartilhada

Clique seleciona; Shift + clique adiciona ou retira um elemento; clicar no
fundo limpa a seleção. Por padrão, todas as vistas de um mesmo `Project`
compartilham `projeto.selection`.

```python
projeto.selection.set(paredes)  # seleção programática
print(projeto.selection())  # conjunto atual
projeto.selection.set()  # limpa
```

Seleções e conjuntos de elementos podem ser combinados com operadores de
conjunto. O resultado acompanha a seleção, de qualquer lado que ela esteja:

```python
paredes_selecionadas = projeto.selection & paredes
paredes_marcadas = paredes & projeto.selection
selecionados_sem_portas = projeto.selection - portas
todos = projeto.selection | paredes
vista.style = bim.presets.alert @ paredes_selecionadas

# Listas comuns usam os operadores de conjunto do Python (snapshot):
externas = [p for p in paredes if "Externa" in (p.Name or "")]
internas = set(paredes) - set(externas)
```

Vincular um estilo à seleção cria uma regra viva:

```python
vista.style = bim.Style(color="tomato", opacity=0.5) @ projeto.selection
```

Agora, cada novo clique atualiza a regra. Para uma regra fixa, parando no
conjunto atual:

```python
alvos = vista.selection()
anterior = vista.style
base = anterior if anterior is not None else bim.Style()
vista.style = base | (bim.Style(color="yellow", opacity=0.5) @ alvos)
# depois, para voltar:
vista.style = anterior
```

### Vistas com seleção compartilhada

O caso de uso clássico é ter uma planta/3D/detalhe apontando para o mesmo
elemento:

```python
import asyncio

import rebimboca as bim


async def main():
    vista_3d = bim.View(project=projeto, name="3D")
    vista_planta = bim.View(project=projeto, name="Planta")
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
planta = bim.View(project=projeto, name="Planta", selection=cursor)
detalhe = bim.View(
    project=projeto, name="Detalhe", source=cursor, selection=cursor
)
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
vista.style = bim.Style(selectable=False) @ paredes
```

O clique atravessa essas paredes e pode selecionar o que está atrás. A
seleção programática continua funcionando normalmente. Estilos superiores
podem restaurar `selectable=True` para exceções.

**Dica:** use `selectable=False` para fundos, entorno ou contexto que você
quer ver mas não quer que roube o clique. Para realmente tirar da vista,
filtre `source`; para apenas ocultar, use `visible=False` ou
`opacity=0`.

## 6. Investigando decisões e trabalho em andamento

O `Project` mantém os inventários formais do trabalho aberto:

```python
print(projeto.views)
print(projeto.users(vista.style))
```

O resumo mostra fontes, camadas, arquivos reconhecidos, número de
apresentações e selecionados. `name` busca por rótulo; `description` é
documentação livre. Os modelos e a seleção padrão pertencem ao projeto; o
inventário de vistas usa referências fracas: uma variável ou uma janela aberta
mantém a definição viva, mas só dar um nome não salva nada em disco.

Estilos são valores associados às vistas e composições; não há
`projeto.styles` nem registro separado. `projeto.users(estilo)` encontra as
vistas do projeto que usam um estilo, inclusive estilos aninhados. Views
nascem registradas quando criadas com
`bim.View(project=projeto, ...)`. Fontes de views que usam modelos fora de
`projeto.models` são rejeitadas na criação, na atribuição de `source` e em
`projeto.update()`.

Para entender por que um elemento está com determinada aparência:

```python
print(vista.resolve(parede))
print(vista.explain(parede))
```

`resolve` devolve as declarações efetivas sem o realce do cursor.
`explain` mostra a decisão por camada, a primeira contribuição que venceu
e o caminho de estilos até ela. É a ferramenta certa quando você pensa
“por que esta parede ficou verde?”.

## 7. Consultas vivas e atualização

Um conjunto fixo é congelado na criação. Uma função sem argumentos mantém
o vínculo vivo:

```python
def paredes_atuais():
    return modelo.by_type("IfcWall")


vista.style = bim.presets.ghost @ paredes_atuais
projeto.update(vista)  # reavalia a consulta
projeto.users(paredes_atuais)  # encontra quem depende dela
```

Isso é útil quando você edita o IFC em memória ou quando uma consulta
depende de uma seleção compartilhada. Durante uma atualização, cada
função é executada uma única vez, mesmo que várias vistas dependam dela.

- `projeto.update(vista)` atualiza apenas a vista e suas dependências.
- `projeto.update(modelo)` inclui vistas e estilos do projeto e limita a
  invalidação geométrica ao arquivo.
- `projeto.update()` reavalia as consultas das vistas e estilos
  registrados no projeto.
- Nenhuma dessas operações relê o arquivo do disco.

**Dica:** para respostas reativas, componha sempre a partir de uma base
estável. Não faça `vista.style = vista.style | ...` em célula que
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
vista.style = bim.Style(color="#ff9e64", opacity=0.9) @ modelo.by_type(
    "IfcWindow"
)
vista.save("relatorio.png", size=(1600, 1000))
vista.style = None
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
projeto = bim.Project(models=modelo)
vista = bim.View(project=projeto, name="Arquitetura")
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
vista.style = bim.Style(color="#ffd489", opacity=opacidade.value) @ paredes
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
camera = bim.Camera(
    "perspective",
    position=(30, -20, 12),
    target=(0, 0, 2),
    up=(0, 0, 1),
    fov=45,
)
vista_3d.camera = camera
vista_detalhe.camera = camera

camera.position = (35, -22, 14)
camera.look_at((0, 0, 2))
```

`Camera` também pode ser `"orthographic"`, usando `width`, `height`, `zoom`
e, se quiser, `depth_range`. O POV é sempre em coordenadas de mundo do IFC,
não nas coordenadas internas de cada layout.

Diferentemente da câmera livre, a câmera atribuída é autoritativa: a
Rebimboca não a reenquadra automaticamente ao abrir uma janela, mudar o
source ou gerar uma imagem com `render()`. Para voltar à câmera livre de cada
apresentação:

```python
vista_3d.camera = None
```

## 11. Receitas para estudos visuais

### Destacar elementos por tipo ou por nome

```python
forros = modelo.by_type("IfcCovering")
vista.style = bim.Style(color="red", opacity=1) @ forros
```

### Transformar o modelo em um estudo noturno ou temático

```python
paleta = [
    bim.Style(color="#2a3354") @ modelo.by_type("IfcWall"),
    bim.Style(color="#ff9e64") @ modelo.by_type("IfcWindow"),
    bim.Style(color="#1a2036") @ modelo.by_type("IfcSlab"),
]
estudo = paleta[0] | paleta[1] | paleta[2]
vista.style = bim.Style(estudo, background="#0b1020")
```

### Deixar o contexto translúcido

```python
vista.style = bim.presets.ghost @ paredes | bim.Style(
    visible=False
) @ modelo.by_type("IfcSite")
```

### Usar materiais do pygfx ou um intérprete de superfícies

```python
vista.style = bim.Style(
    color="#9ecbff",
    material=bim.Material("flat"),  # ou "smooth"
)
```

`bim.Material` é uma declaração de alto nível para os materiais do pygfx.
Editar `material.shading` atualiza as vistas ligadas; `material.pygfx`
expõe o material pygfx subjacente para quem precisa de opções avançadas.
Também é possível usar diretamente um material do pygfx ou um intérprete
por superfície:

```python
import pygfx as gfx

vista.style = bim.Style(
    material=lambda surface: gfx.MeshPhongMaterial(
        color="#9ecbff",
        flat_shading=True,
    )
)
```

Materiais padrão usam sombreamento suave (`smooth`) e, com
`opacity < 1`, composição translúcida independente da ordem. Materiais
personalizados controlam o próprio modo de transparência.

### Comparar duas opções

```python
opcao_a = bim.View(
    project=projeto, name="Opção A", style=bim.Style(background="ivory")
)
opcao_b = bim.View(
    project=projeto, name="Opção B", style=bim.Style(background="#0b1020")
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
props = estudo.resolve(parede)  # {"line_width": 2.5, "hatch": "diagonal"}
```

O `Setting` ganha validação de tipo, escopo por elemento ou por vista,
herança, `@`, inventário e metadados `default` e `doc` somente leitura.
Settings de uma subclasse são recebidos como palavras-chave na própria
subclasse; o `Style` base não os conhece.

Um ponto importante: **um setting customizado não muda a apresentação
padrão sozinho**. A apresentação padrão interpreta os settings nativos
(`visible`, `selectable`, `opacity`, `color`, `background`, `material`).
Um host customizado pode ler `view.resolve(elemento)` e interpretar
`hatch`, por exemplo:

```python
def desenhar_parede_com_hachura(view, parede):
    props = view.resolve(parede)
    espessura = props.get("line_width", SectionStyle.line_width.default)
    padrao = props.get("hatch", SectionStyle.hatch.default)
    # desenhar no canvas do host usando espessura e padrao...
```

Funções armazenadas em settings customizados são dados: `resolve`,
`explain` e `repr` não as executam. O host decide o contrato e o momento
de avaliação. Para aceitar funções como dados, use `object` ou
`collections.abc.Callable` como regra.

**Dica:** um plugin deve expor objetos prontos ou presets para o usuário
final, em vez de exigir que ele instancie subclasses de `Style`.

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
  animações e controle programático de câmera.

Nenhuma dessas ideias é obrigatória para usar a biblioteca hoje. Elas
servem como direção: a Rebimboca tenta manter a API pequena para que
esses recursos sejam construídos em cima da mesma composição de `View`,
`Style`, `Selection` e `Presentation`, sem duplicar conceitos.

## 14. Dicas rápidas

- **Comece pelo `source` certo.** Quanto menos elementos na vista, mais
  rápida a geometria e mais claro o enquadramento.
- **Use o `Project` como mesa de trabalho**: registre modelos, crie views
  e estilos por ele e use `projeto.selection` como cursor padrão.
- **Use `|` para experimentar** e guarde a base numa variável para
  restaurar depois.
- **Use `@` para recortar uma regra**; use `|` para compor fichas.
- **`None` e `del` limpam declarações**; uma declaração local vence a
  herança.
- **Guarde as referências que você quer manter.** Os inventários de
  vistas e estilos usam referências fracas; `name` não salva nem conserva
  seu objeto.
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
  `projeto.update(...)` depois de editar o modelo em memória.

No fim, a Rebimboca serve como uma bancada de investigação: o arquiteto
ganha leitura visual e comparação; o gestor ganha destaque de exceções e
relatórios; o programador ganha uma API pequena para compor, consultar,
selecionar, renderizar e estender sem sair do Python.
