---
name: rebimboca
description: Use a Rebimboca em Python para abrir e explorar IFCs, controlar uma viewport, selecionar elementos, aplicar estilos e materiais, investigar a aparência ou renderizar imagens. Também se aplica a pedidos curtos durante uma sessão ativa.
---

# Interagir com a Rebimboca

## Escolha o ambiente pelo pedido

- **Continuar no console** — Reutilize o mesmo processo Python, arquivo IFC e
  vista. Um novo processo perde as referências e a seleção. Se houver várias
  vistas, identifique o alvo pelos nomes e pelo contexto. Pergunte se ainda
  houver ambiguidade. Comece com `print(views)` e `print(styles)` no console
  da Rebimboca. Eles mostram também aliases atuais. Em scripts, use
  `bim.views` e `bim.styles`. Conserve variáveis para objetos reutilizáveis.
  `name=` é uma descrição opcional. Só use `bim.views["Planta"]` se esse
  nome for único. O inventário usa referências fracas. `bim.users(regra)`
  localiza um estilo restrito específico, mesmo dentro de uma composição. Cada
  processo Python tem seu próprio inventário: outro processo não enxerga as
  vistas, estilos ou aliases do console. Para inspecionar uma vista aberta
  noutro processo, reconstrua-a no processo de auditoria.
- **Marimo** — Use `import rebimboca as bim`. Crie a vista em uma célula
  estável e exiba `vista.show()` noutra célula que dependa só dela.
  Alterações em `style` e `overlay` atualizam a apresentação aberta sem
  reexecutar `show()`. A célula que lê o slider deve substituir o overlay a
  partir de uma base fixa, sem acumular `vista.overlay`. Para compartilhar
  cliques entre vistas e alimentar células, passe o mesmo
  `bim.Selection(on_change=set_picked)` usando um setter de
  `mo.state`. Feche as vistas ao descartar os widgets. `vista.show()` só
  cria o widget dentro do kernel (`marimo edit` ou `marimo run`), não em
  script comum. No Marimo com anywidget, o render fica no shadow DOM de
  `<marimo-anywidget>`, como um `<img class="renderview-view">`; não
  procure `<canvas>` no documento. Veja o esqueleto abaixo.
- **Aplicação com canvas próprio** — Use `import rebimboca as bim` e guarde
  `painel = vista.present(canvas)`. Use `painel.view = outra` para trocar
  a vista e `painel.close()` ao descartar.
- **Abrir uma janela** — Na raiz do projeto, `poetry run rebimboca` inicia um
  console com `bim`, `View`, `Style`, `Selection`,
  `views`, `styles`, `presets`, `selection`, `update` e `users`.
  Mantenha o terminal aberto e envie
  os próximos comandos a ele. `vista.show()` abre ou reutiliza a janela.
  Em um script comum, a chamada bloqueia até a janela fechar. Num shell de
  agente, inicie o script em segundo plano e mantenha o processo; não rode
  `vista.show()` em primeiro plano numa ferramenta que espera o comando
  terminar. Confira a janela pelo título `Rebimboca - <name>` e pelo
  processo; fechar a janela encerra `show()` com código 0. Como o
  inventário é por processo, reconstrua a vista no processo de auditoria
  para inspecioná-la. `vista.close()` fecha todas as apresentações e
  conserva a definição da vista. Para iterar na aparência de uma janela já
  aberta, prefira mantê-la num console persistente com canal de comandos.
  Se ela foi aberta por um script em segundo plano sem entrada controlável,
  outro processo não consegue alterá-la: encerrar e reabrir perde câmera e
  seleção e repete o carregamento do IFC. Decida isso antes de abrir um
  modelo grande. **Todas as janelas que devem compartilhar seleção precisam
  nascer no mesmo processo**: por padrão, `View` usa o mesmo `bim.selection`,
  mas cada processo tem seu próprio cursor. Não abra uma viewport por script
  em segundo plano. Num script comum, `show()` bloqueia no primeiro loop;
  para abrir várias janelas na mesma sessão, chame `show()` dentro de uma
  coroutine e mantenha o loop vivo:

  ```python
  import asyncio

  import rebimboca as bim

  async def main():
      noite = bim.View(name="Noite", source=modelo, style=estilo_noite)
      dia = bim.View(name="Dia", source=modelo, style=estilo_dia)
      noite.show()
      dia.show()
      await asyncio.Event().wait()

  asyncio.run(main())
  ```

  As duas vistas compartilham `bim.selection` por padrão; selecionar numa
  janela destaca o mesmo elemento na outra. Use `selection=bim.Selection()`
  apenas quando quiser grupos independentes.
- **Gerar uma imagem** — `rgba = vista.render(size=(1200, 800))` devolve um
  array NumPy RGBA com enquadramento próprio. Não captura o enquadramento da
  janela nem grava um arquivo. Para um script avulso use `poetry run python`.
  Não pressuponha Pillow ou imageio no ambiente; salve com `struct` e `zlib`
  (veja abaixo) ou com a ferramenta de imagem do host.

### Console persistente numa sessão de agente

Quando houver mais de uma viewport, ajustes iterativos de estilo ou necessidade
de consultar o inventário real, **não use um script avulso por viewport**. Um
script em segundo plano sem entrada controlável não pode receber novos comandos:
outro processo não enxerga suas views e, para adicionar uma janela, seria
preciso encerrar e reabrir tudo, perdendo câmera e seleção.

Prefira um único processo persistente:

- Use `poetry run rebimboca` num terminal/processo que continue aceitando
  comandos enquanto as janelas estão abertas. O console já roda com loop
  asyncio; `vista.show()` retorna sem encerrar o console, permitindo criar e
  editar outras vistas depois.
- Se a ferramenta de shell só executa comandos isolados, inicie um processo
  “ponte” que mantenha o loop asyncio vivo e leia comandos de um canal local
  (socket TCP em `localhost`, named pipe ou arquivos de comando/resposta). Cada
  chamada do agente envia um comando e aguarda a resposta; todos os comandos
  rodam no mesmo namespace e no mesmo processo. Exemplo de estrutura:

  ```python
  # processo persistente (conceito): mesmo loop, mesmas views
  # recebe código Python de um socket/arquivo e executa em globals()
  # responde com stdout/erro; não fecha as janelas entre comandos
  ```

- Mantenha referências às views e aos estilos no namespace persistente; o
  inventário usa referências fracas.
- Confirme que todas as janelas pertencem ao mesmo PID antes de dizer que a
  seleção é compartilhada. `print(bim.views)` deve listar todas as views no
  processo persistente.
- Para auditar sem o console, reconstrua as definições noutro processo e
  lembre que ali `open=False` e `0 presentations`; isso não reflete as janelas
  reais.
- Ao encerrar a sessão, feche as apresentações (`vista.close()`) ou termine o
  processo persistente e confira que as janelas sumiram.

### Esqueleto Marimo

```python
import marimo

app = marimo.App()


@app.cell
def _():
    import ifcopenshell as ifc
    import marimo as mo

    import rebimboca as bim

    model = ifc.open("/caminho/modelo.ifc")
    return bim, model, mo


@app.cell
def _(bim, mo, model):
    picked, set_picked = mo.state(frozenset())
    cursor = bim.Selection(on_change=set_picked)
    vista = bim.View(source=model, selection=cursor)
    return cursor, picked, vista


@app.cell
def _(vista):
    vista.show(size=(760, 540))


@app.cell
def _(mo):
    opacity = mo.ui.slider(0, 1, step=0.1, value=0.5)
    return (opacity,)


@app.cell
def _(bim, model, opacity, vista):
    windows = model.by_type("IfcWindow")
    vista.overlay = bim.Style(
        bim.Style(color="#ffd489", opacity=opacity.value) @ windows
    )


if __name__ == "__main__":
    app.run()
```

Leia `picked()` noutra célula para alimentar uma tabela ou legenda.

### Salvar o RGBA em PNG

```python
import struct
import zlib


def save_png(path, rgba):
    height, width, _ = rgba.shape
    rows = b"".join(b"\x00" + row.tobytes() for row in rgba)

    def chunk(tag, data):
        checksum = zlib.crc32(tag + data) & 0xFFFFFFFF
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", checksum)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", header)
    png += chunk(b"IDAT", zlib.compress(rows, 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as file:
        file.write(png)
```

## Partir de um IFC no console

Se já houver uma sessão, aproveite os objetos existentes. Para começar do
zero, substitua o caminho pelo arquivo solicitado. Exemplos do repositório
podem apontar para IFCs não versionados (ex.: `examples/ifcs/...`); use o
caminho fornecido pelo usuário.

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
vista = bim.View(name="Principal", source=modelo)
vista.show()
```

O IfcOpenShell fornece as entidades. Use essas mesmas entidades nas vistas,
seleções e estilos restritos. Ao receber um arquivo, a vista filtra
produtos com representação gráfica e exclui espaços e volumes de abertura.
Uma consulta ao arquivo pode encontrar mais elementos do que a vista contém.

Não há método público de câmera. `render()` e `show()` enquadram todo o
conteúdo visível; para um close-up, restrinja `source` ou use `exclude=`.
Excluir `IfcSite` costuma ajudar, mas não garante: lajes, pisos e outros
elementos grandes podem continuar definindo o quadro. Na janela, o usuário
ajusta o enquadramento com o OrbitController.

## Inspecionar antes de colorir por tipo

Tipos IFC são contentores semânticos, não categorias visuais. Antes de pintar
por tipo, liste nomes, `ObjectType` e materiais. Em especial:

- `IfcFlowTerminal` reúne louças, torneiras, cubas e reservatórios — não é
  uma classe de luminárias. Pintá-lo de laranja pode deixar um reservatório
  d'água parecendo aceso.
- `IfcBuildingElementProxy` mistura árvores, vagas, equipamentos e terreno.
  Para excluir o entorno sem perder árvores, filtre pelo nome ou `ObjectType`.
  Não exclua todos os proxies cegamente: pórticos metálicos, mesas,
  micro-ondas, vergas e racks também podem chegar como proxy.

```python
from collections import Counter

import ifcopenshell.util.element as ue

for kind in ("IfcFlowTerminal", "IfcBuildingElementProxy"):
    items = modelo.by_type(kind)
    names = Counter((getattr(e, "Name", None), getattr(e, "ObjectType", None)) for e in items)
    print(kind, len(items))
    for key, count in names.most_common(10):
        print(" ", count, key)

tree = next(e for e in modelo.by_type("IfcBuildingElementProxy")
            if "rvore" in ((e.Name or "") + (e.ObjectType or "")).lower())
print(tree.Name, ue.get_material(tree, should_skip_usage=True))
```

## Derivar paleta da aparência IFC

`Style` não expõe a cor IFC original diretamente. Para diferenciar brancos,
azuis, cinzas e materiais metálicos sem achatar tudo no mesmo tom, leia o
`SurfaceColour` dos `IfcSurfaceStyle` e o nome do material, e mapeie para uma
paleta noturna. A leitura de estilos pode ser custosa em arquivos grandes;
faça-a uma vez antes de montar as regras.

```python
from collections import Counter

import ifcopenshell.util.element as ue


def base_color(element):
    colors = []
    for style in ue.get_styles(element):
        for sub in style.Styles or []:
            color = getattr(sub, "SurfaceColour", None)
            if color is not None:
                colors.append((round(color.Red, 2), round(color.Green, 2), round(color.Blue, 2)))
    return Counter(colors).most_common(1)[0][0] if colors else None


def is_white(color):
    return color is not None and min(color) >= 0.85


def is_blue(color):
    return color is not None and color[2] > color[0] * 1.3 and color[2] > color[1] * 1.1
```

Agrupe os elementos pelo tom desejado e crie uma regra por grupo:

```python
from collections import defaultdict

by_color = defaultdict(list)
for element in modelo.by_type("IfcProduct"):
    by_color[night_color(element)].append(element)
rules = [bim.Style(color=color) @ elements for color, elements in by_color.items()]
vista.style = bim.Style(*rules, background="#0b1020")
```

## Receita: tema noturno inspirado no Tokyo Night

- Fundo azul quase preto: `#0b1020`.
- Estrutura em azuis escuros, separando brancos (`#2a3354`), azuis
  (`#273a63`) e beiges (`#2b3048`).
- Somente `IfcWindow` em laranja quente (`#ff9e64`) para sugerir janelas
  iluminadas. Não use laranja em `IfcFlowTerminal`.
- Árvores em verde bem escuro (`#122a20`), incluídas na vista mesmo que os
  demais `IfcBuildingElementProxy` sejam excluídos.
- Reservatório d'água em azul escuro (`#2c4a78`), coerente com seu material
  original (`UnMEP_PVC Azul Escuro`).
- `render()` serve para conferir a paleta; o enquadramento da janela continua
  sob controle do OrbitController.

## Distinguir seleção, estudo e representação de trabalho

Confira `vista.selection` antes de agir. Por padrão, as vistas compartilham
`bim.selection` em todos os ambientes.
Para grupos independentes, forneça a mesma `bim.Selection()` às vistas
interessadas com `selection=`. Use `vista.selection.set(*elementos)` para
alterar só esse cursor. Os exemplos globais abaixo usam o cursor padrão.

| Intenção | Operação | Efeito |
|---|---|---|
| Selecionar | `vista.selection.set(*elementos)` | Substitui a seleção desse cursor; sem argumentos, limpa |
| Consultar | `vista.selection()` | Lê a seleção atual desse cursor |
| Editar um estilo | `papel.background = "ivory"` | Altera o objeto `Style` e todas as vistas que o referenciam |
| Variar um estilo de trabalho existente | `vista.style = bim.Style(vista.style, background="ivory")` | Preserva as demais contribuições |
| Acrescentar a um overlay existente | `vista.overlay = bim.Style(vista.overlay, regra)` | Mantém os estudos anteriores |
| Substituir os estudos | `vista.overlay = regra` | Troca a camada inteira |
| Limpar os estudos | `del vista.overlay` | Conserva a representação de trabalho |
| Limpar a base local | `del vista.style` | Conserva os estudos e revela o padrão global |

Clique seleciona. Shift + clique alterna um elemento. O realce global de
`bim.presets.selected` vence a cor e a opacidade do estudo enquanto o elemento
estiver selecionado. Elementos ocultos ou com opacidade zero continuam ocultos.

Para manter uma intervenção depois que a seleção mudar, capture o conjunto
atual. Se estiver vazio, confira o alvo antes de criar o estudo.

```python
alvos = vista.selection()
anterior = vista.overlay
amarelo = bim.Style(color="yellow", opacity=0.5)
regra = amarelo @ alvos
vista.overlay = regra if anterior is None else bim.Style(anterior, regra)
```

Se o objetivo for ver a cor aplicada e a seleção puder ser desfeita, use
`vista.selection.set()`. Se o usuário quiser manter a seleção, explique o realce.
Para voltar ao estudo anterior, use `vista.overlay = anterior`. Isso recupera
a referência guardada, inclusive alterações posteriores no objeto compartilhado.

## Compor e editar sem efeitos inesperados

- A prioridade cresce de `bim.presets.default` para `vista.style` e depois
  `vista.overlay`. Cada camada começa em `None`. Atribua um `Style` ao menos
  antes de compor com ele. A View aceita estilos; os settings
  pertencem ao `Style`. Atribuir preserva identidade: editar
  `vista.style.background` edita o `Style` atribuído e pode afetar outras
  vistas. Para uma mudança local, crie um `Style` local ou atribua uma
  variação. `None` ou `del` removem a contribuição; o objeto anterior não é
  modificado. Em `bim.Style(a, b, opacity=0.5)`, a última fonte aplicável
  vence **por propriedade** e a declaração local tem prioridade sobre as
  fontes. `del estilo.opacity` remove só a declaração local.
  A leitura de `estilo.opacity` também é local. Para incluir herança use
  `estilo.resolve(elemento)` ou `estilo.resolve()` para o fundo.
  O resumo do inventário omite aplicações anônimas sem declarações
  próprias. Itere sobre `bim.styles` para ver todas.
- `regra = estilo @ grupo` vincula o estilo à seleção e devolve outro `Style`,
  editável. `regra.sources == (estilo,)` e `regra.selection`
  guarda o vínculo. Editar `estilo` afeta todos os usos, inclusive outras
  vistas. Isso também vale para `bim.presets.ghost`, `bim.presets.hidden`,
  `bim.presets.visible` e os padrões globais.
- Para mudar apenas uma aplicação sem alterar `regra`, crie uma variação
  restrita à mesma seleção com `ajuste = bim.Style(regra) @ regra.selection`
  e declare, por exemplo, `ajuste.color = "red"`. Recomponha o estudo com as
  demais contribuições na ordem desejada. Guarde as partes por nome se
  precisar removê-las ou editá-las separadamente.
- Em `bim.Style(a @ grupo, opacity=0.5)` a opacidade é geral. Em
  `bim.Style(a, opacity=0.5) @ grupo` ela se restringe ao grupo.
  Aplicações sucessivas de `@` fazem interseção. `background` vale para a vista
  inteira, não atravessa `@` e não pode ser declarado localmente num estilo
  restrito.
- Em Python, regras posicionais vêm antes das palavras-chave:
  `bim.Style(regra1, regra2, background="#070c18")`. Escrever
  `bim.Style(background="#070c18", regra)` é erro de sintaxe; monte
  `rules = [...]` e use `bim.Style(*rules, background=...)` se precisar.
- `bim.Style(color="...") @ modelo.by_type(...)` congela o conjunto.
  Para um estilo que deva acompanhar edições do IFC e `bim.update(vista)`,
  passe uma função sem argumentos, como `lambda: modelo.by_type("IfcWall")`
  (veja a tabela abaixo). Reserve `bim.Selection()` para seleções
  interativas.

## Escolher quando atualizar

Em `source`, `exclude` e `@`, a forma de passar o alvo determina o vínculo.

| Alvo | Quando muda |
|---|---|
| `modelo.by_type("IfcWall")` ou `vista.selection()` | Conjunto fixado naquele momento |
| `vista.selection` | A cada alteração desse cursor |
| Função sem argumentos, como `lambda: modelo.by_type("IfcWall")` | Na criação e em `bim.update(vista)` |
| `regra.selection` | Reutiliza o vínculo do estilo restrito. `regra.selection()` lê o resultado atual |

Passe a função diretamente. Use `bim.users(consulta)` para descobrir
as vistas vinculadas e `bim.update(consulta)` para reavaliar as entradas
que a incluem. Cada uso direto avalia a função na criação. Durante uma
atualização, a função é executada uma única vez. Uma função que lê
`vista.selection()` também espera pelo próximo ciclo de atualização.
Mantenha consultas sem efeitos colaterais. Selecionar ou iniciar outra
atualização durante uma atualização gera erro.

Alterações de estilos atualizam as vistas abertas automaticamente. Após
editar o IFC em memória, use `bim.update(vista_a, vista_b)` para atualizar
as vistas interessadas em um único ciclo. Use `bim.update(estudo)` para
consultas de um estudo avulso. `bim.update()` inclui todas as consultas
vivas, mesmo de estudos fora das vistas. `bim.update(modelo)`
limita a invalidação geométrica a esse arquivo. Nenhum relê o arquivo em disco.

## Investigar o resultado

1. Confira `elemento in vista`. Um estilo não recoloca elementos excluídos.
2. Consulte `vista.explain()` para o fundo e `vista.explain(elemento)` para
   investigar um elemento. Em `decisions`, a primeira contribuição de cada
   propriedade vence. Verifique `layer`, `path` e `style`. Antes de editar
   o estilo no console, consulte `bim.users(estilo)` para identificar
   outras vistas afetadas, inclusive anônimas e fechadas. Chave ausente em
   `resolve` significa "não declarado", não valor padrão:
   `{"color": "#3c5782"}` sem `opacity` mantém o alpha original da
   superfície IFC; sem `material`, vale a aparência IFC resolvida pelo
   renderizador.
3. Confira `elemento in vista.selection()`. O realce automático fica fora de
   `resolve`. Uma regra explícita com `@ vista.selection` entra na resolução.
4. Confira os materiais. `material` aceita uma instância de material de malha
   pygfx ou uma função que recebe um `IfcSurfaceStyle` ou `None`. Se ela
   devolver `None`, vale a aparência IFC original, sem retomar o material
   anterior. `color` e `opacity` declaradas prevalecem sobre o material.
5. Verifique a janela desktop quando usou `show()` — confirme processo e
   título ou captura; não deduza a janela a partir de `render()`. Informe
   separadamente o que conferiu por declarações, por imagem renderizada e
   por janela observada.

Para auditar as declarações de cor no conteúdo da vista, inclusive em
elementos ocultos por estilo, use o exemplo abaixo. A consulta verifica
a presença de uma cor explícita antes do realce interativo.

```python
included = [element for element in vista.source if element in vista]
uncolored = [
    element
    for element in included
    if vista.resolve(element).get("color") is None
]
print(len(included), len(uncolored))
if included:
    print(vista.explain(included[0])["decisions"])
```
