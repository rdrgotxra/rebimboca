---
name: rebimboca
description: >-
  Use a Rebimboca em Python para abrir e explorar IFCs, controlar uma
  viewport, selecionar elementos, aplicar estilos e materiais,
  investigar a aparência ou renderizar imagens. Também se aplica a
  pedidos curtos durante uma sessão ativa.
---

# Interagir com a Rebimboca

## Escolha o ambiente pelo pedido

- **Continuar no console** — Reutilize o mesmo processo Python, arquivo IFC e
  vista. Um novo processo perde as referências e a seleção. Se houver várias
  vistas, identifique o alvo pelos nomes e pelo contexto. Pergunte se ainda
  houver ambiguidade. O `Project` é o registro formal do que está aberto:
  possui os modelos e a seleção padrão e expõe `project.views`,
  `project.users(...)` e `project.update(...)`. O console da Rebimboca importa
  a biblioteca como `bim`; crie/use um `project` no namespace. Comece com
  `print(project.views)`. `bim.views`/`bim.styles` não existem mais; estilos
  são valores associados às vistas e composições, sem catálogo separado no
  projeto. Conserve variáveis para views e estilos: o inventário de views do
  projeto usa referências fracas. `name=` é um rótulo opcional; só use
  `project.views["Planta"]` se o nome for único. `project.users(regra)`
  localiza uma restrição específica, mesmo dentro de uma composição. Cada
  processo Python tem seus próprios projetos e objetos: outro processo não
  enxerga as vistas, estilos ou variáveis do console. Para inspecionar uma
  vista aberta noutro processo, reconstrua-a no processo de auditoria. Ao
  criar uma vista, estilo ou projeto para um pedido, preencha `description=`
  com uma frase curta, na língua da conversa, resumindo o que a definição
  representa. `description` é texto livre editável e não participa da
  resolução nem do inventário.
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
  console com a biblioteca disponível como `bim`; não há aliases de classes
  nem `project`/`views`/`styles`/`selection` pré-criados. Crie um projeto no
  namespace: `project = bim.Project(...)`.
  `vista.show()` abre ou reutiliza a janela. Em um script comum, a chamada
  bloqueia até a janela fechar. Confira a janela pelo título
  `Rebimboca - <name>` e pelo processo; fechar a janela encerra `show()` com
  código 0. `vista.close()` fecha todas as apresentações e conserva a
  definição da vista.
  Num shell de agente, não use um script avulso em segundo plano para cada
  pedido: ele perde o namespace entre chamadas e obriga a fechar a janela
  para trocar câmera, estilo ou fonte. Use o console controlável:
  `poetry run python .agents/skills/rebimboca/scripts/agent_console.py --port 8765`
  em segundo plano; ele mantém um único console Python com janela e expõe
  `POST http://127.0.0.1:8765/exec` com o código no corpo (UTF-8). Envie os
  comandos em sequência, inclusive `vista.camera = ...`, `vista.style = ...`
  e `vista.close()`, e leia a saída devolvida. O processo morre ao encerrar a
  janela; reinicie o console se isso acontecer. Como o inventário é por
  processo, reconstrua a vista no processo de auditoria para inspecioná-la.
- **Gerar uma imagem** — `rgba = vista.render(size=(1200, 800))` devolve um
  array NumPy RGBA com enquadramento próprio. `vista.save("saida.png",
  size=...)` grava o mesmo quadro em PNG usando a biblioteca padrão. Nenhum
  dos dois captura o enquadramento da janela. Para um script avulso use
  `poetry run python`. Não pressuponha Pillow ou imageio no ambiente.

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
    project = bim.Project(models=model)
    return bim, model, mo, project


@app.cell
def _(bim, mo, project):
    picked, set_picked = mo.state(frozenset())
    cursor = bim.Selection(on_change=set_picked)
    vista = bim.View(project=project, name="Vista", selection=cursor)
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
projeto = bim.Project(models=modelo, name="Obra")
vista = bim.View(project=projeto, name="Principal")
vista.show()
```

O IfcOpenShell fornece as entidades. Use essas mesmas entidades nas vistas,
seleções e restrições. Ao receber um arquivo, a vista filtra produtos com
representação gráfica e exclui espaços e volumes de abertura. Uma consulta
ao arquivo pode encontrar mais elementos do que a vista contém.

Sem `vista.camera`, `render()` e `show()` usam a câmera livre local de cada
apresentação e enquadram todo o conteúdo visível; para um close-up,
restrinja `source` (por exemplo, selecionar apenas os produtos do edifício
costuma fazer o edifício preencher melhor o quadro). Na janela, o usuário
ajusta o enquadramento livre com o OrbitController.

Com `vista.camera = bim.Camera("orthographic" | "perspective", position=...,
target=..., up=..., fov=.../width=..., height=...)`, a câmera é uma declaração
de POV em coordenadas de mundo e é compartilhável entre views; ela é
autoritativa e não é reenquadrada automaticamente. Mudanças programáticas e
do OrbitController sincronizam todas as apresentações ligadas. `vista.camera
= None` ou `del vista.camera` volta à câmera livre local. `camera.pygfx`
expõe o objeto pygfx para uso avançado, mas mutações diretas nele não
notificam as apresentações.

## Distinguir seleção, estudo e representação de trabalho

Confira `vista.selection` antes de agir. Vistas criadas pelo mesmo `Project`
compartilham `projeto.selection`; vistas avulsas usam `bim.selection` como
cursor padrão. Para grupos independentes, forneça a mesma `bim.Selection()`
às vistas interessadas com `selection=`. Use
`vista.selection.set(*elementos)` para alterar só esse cursor. Os exemplos
abaixo usam o cursor da vista.

- **Selecionar** — `vista.selection.set(*elementos)` substitui a seleção
  desse cursor; sem argumentos, limpa.
- **Consultar** — `vista.selection()` lê a seleção atual desse cursor.
- **Editar um estilo** — `papel.background = "ivory"` altera o objeto
  `Style` e todas as vistas que o referenciam.
- **Variar um estilo de trabalho existente** —
  `vista.style = bim.Style(vista.style, background="ivory")` preserva as
  demais contribuições.
- **Acrescentar a um overlay existente** —
  `vista.overlay = bim.Style(vista.overlay, regra)` mantém os estudos
  anteriores.
- **Substituir os estudos** — `vista.overlay = regra` troca a camada
  inteira.
- **Limpar os estudos** — `del vista.overlay` conserva a representação
  de trabalho.
- **Limpar a base local** — `del vista.style` conserva os estudos e
  revela o padrão global.

Clique seleciona. Shift + clique alterna um elemento. O realce global de
`bim.presets.selected` vence a cor e a opacidade do estudo enquanto o elemento
estiver selecionado. Elementos ocultos ou com opacidade zero continuam ocultos.
Para impedir que o mouse selecione alguns elementos sem escondê-los, use
`bim.Style(selectable=False) @ elementos` numa camada `style` ou `overlay`.
O clique atravessa para o que estiver atrás, e a seleção programática com
`cursor.set(...)` continua válida. Camadas superiores podem restaurar
`selectable=True`.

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
`vista.selection.set()`. Se o usuário quiser manter a seleção, explique
o realce. Para voltar ao estudo anterior, use
`vista.overlay = anterior`. Isso recupera a referência guardada,
inclusive alterações posteriores no objeto compartilhado.

## Compor e editar sem efeitos inesperados

- A prioridade cresce de `bim.presets.default` para `vista.style` e depois
  `vista.overlay`. Cada camada começa em `None`. Atribua um estilo ou uma
  restrição antes de compor com ela. A View aceita estilos; os settings
  pertencem ao `Style`. Atribuir preserva identidade: editar
  `vista.style.background` edita o `Style` atribuído e pode afetar outras
  vistas. Para uma mudança local, crie um `Style` local ou atribua uma
  variação. `None` ou `del` removem a contribuição; o objeto anterior não é
  modificado. Em `bim.Style(a, b, opacity=0.5)`, a última fonte aplicável
  vence **por propriedade** e a declaração local tem prioridade sobre as
  fontes. `del estilo.opacity` remove só a declaração local.
  A leitura de `estilo.opacity` também é local. Para incluir herança use
  `estilo.resolve(elemento)` ou `estilo.resolve()` para o fundo.
- `regra = estilo @ grupo` vincula o estilo à seleção. A restrição é imutável.
  `regra.style is estilo` é verdadeiro. Editar `estilo` afeta todos os
  usos, inclusive outras vistas. Isso também vale para
  `bim.presets.ghost`, `bim.presets.hidden`, `bim.presets.visible` e os
  padrões globais.
- Para mudar apenas uma aplicação, substitua essa contribuição por
  `bim.Style(regra.style, color="red") @ regra.selection`. Recomponha o estudo
  com as demais contribuições na ordem desejada. Guarde as partes por nome
  se precisar removê-las ou editá-las separadamente.
- Para esquemas próprios (extensão avançada de host/plugin; no uso comum
  prefira `Style` e presets), subclasses de `Style` podem declarar
  `bim.Setting(tipo, "element" | "view", default=..., doc=...)` e receber os
  valores como palavras-chave. Settings customizados só têm efeito quando um
  consumidor lê `resolve(elemento)`; a apresentação padrão interpreta apenas
  os nativos. `default`/`doc` são metadados somente leitura e não preenchem
  ausências. `resolve` devolve somente declarações e não executa callables de
  settings customizados; apenas `material` é interpretado pela apresentação.
  Para dados callable use `object` ou `collections.abc.Callable` como regra.
- Em `bim.Style(a @ grupo, opacity=0.5)` a opacidade é geral. Em
  `bim.Style(a, opacity=0.5) @ grupo` ela se restringe ao grupo.
  Restrições sucessivas fazem interseção. `background` vale para a vista
  inteira e não atravessa `@`.
- Em Python, regras posicionais vêm antes das palavras-chave:
  `bim.Style(regra1, regra2, background="#070c18")`. Escrever
  `bim.Style(background="#070c18", regra)` é erro de sintaxe; monte
  `rules = [...]` e use `bim.Style(*rules, background=...)` se precisar.
- `bim.Style(color="...") @ modelo.by_type(...)` congela o conjunto.
  Para um estilo que deva acompanhar edições do IFC e `projeto.update(vista)`,
  passe uma função sem argumentos, como `lambda: modelo.by_type("IfcWall")`
  (veja a lista abaixo). Reserve `bim.Selection()` para seleções
  interativas.

## Escolher quando atualizar

Em `source` e `@`, a forma de passar o alvo determina o vínculo.

- **Conjunto fixo** — `modelo.by_type("IfcWall")` ou
  `vista.selection()`: fixado naquele momento.
- **Cursor interativo** — `vista.selection`: muda a cada alteração desse
  cursor.
- **Função sem argumentos** — `lambda: modelo.by_type("IfcWall")`: muda
  na criação e em `projeto.update(vista)`.
- **Seleção da restrição** — `regra.selection`: reutiliza o vínculo da
  restrição; `regra.selection()` lê o resultado atual.

Passe a função diretamente. Use `projeto.users(consulta)` para descobrir
as vistas vinculadas e `projeto.update(consulta)` para reavaliar as entradas
que a incluem. Cada uso direto avalia a função na criação. Durante uma
atualização, a função é executada uma única vez. Uma função que lê
`vista.selection()` também espera pelo próximo ciclo de atualização.
Mantenha consultas sem efeitos colaterais. Selecionar ou iniciar outra
atualização durante uma atualização gera erro.

Alterações de estilos atualizam as vistas abertas automaticamente. Após
editar o IFC em memória, use `projeto.update(vista_a, vista_b)` para atualizar
as vistas interessadas em um único ciclo. Use `projeto.update(estudo)` para
consultas de um estudo avulso. `projeto.update()` inclui as consultas das
vistas e estilos registrados no projeto; `bim.update()` continua sendo uma
operação de baixo nível sobre objetos vivos e consultas derivadas (use
`projeto.update()` no uso normal). `projeto.update(modelo)` inclui o conjunto
do projeto e limita a invalidação geométrica a esse arquivo. Nenhum relê o
arquivo em disco.

Não há `projeto.styles` nem `projeto.register`: estilos são valores
declarativos associados às vistas e composições. `projeto.users(estilo)`
encontra as vistas do projeto que os usam, inclusive estilos aninhados ou de
overlay. Views são registradas diretamente com
`bim.View(project=projeto, ...)`; não há `projeto.view()`.

## Investigar o resultado

1. Confira `elemento in vista`. Um estilo não recoloca elementos excluídos.
2. Consulte `vista.explain()` para o fundo e `vista.explain(elemento)` para
   investigar um elemento. Em `decisions`, a primeira contribuição de cada
   propriedade vence. Verifique `layer`, `path` e `style`. Antes de editar
   o estilo no console, consulte `projeto.users(estilo)` para identificar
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
