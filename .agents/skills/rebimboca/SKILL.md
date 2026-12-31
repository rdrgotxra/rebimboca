---
name: rebimboca
description: >-
  Use a Rebimboca em Python para abrir e explorar IFCs, controlar uma
  viewport, selecionar elementos, aplicar materiais e comportamentos,
  investigar a aparência ou renderizar imagens. Também se aplica a
  pedidos curtos durante uma sessão ativa.
---

# Interagir com a Rebimboca

## Escolha o ambiente pelo pedido

- **Continuar no console** — Reutilize o mesmo processo Python, arquivo IFC e
  vista. Um novo processo perde as referências e a seleção. Se houver várias
  vistas, identifique o alvo pelos nomes e pelo contexto. Pergunte se ainda
  houver ambiguidade. Conserve variáveis para vistas e estilos. Use
  `print(vista)`, `print(vista.style)` e `vista.selection()` para verificar
  o estado. Outro processo não enxerga as variáveis do console.
  Ao criar uma vista ou estilo, use `description=` para registrar a intenção
  na língua da conversa. O rótulo `name=` é opcional.
- **Marimo** — Use `import rebimboca as bim`. Crie a vista em uma célula
  estável e exiba `vista.show()` noutra célula que dependa só dela.
  Alterações em `style` atualizam a apresentação aberta sem reexecutar
  `show()`. A célula que lê o slider deve recompor `vista.style` a partir de
  uma base fixa, sem acumular composições. Para compartilhar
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
  console com `bim`, `ifc`, `style`, `material`, `behavior`, `environment`
  e `camera` já importados. Use `bim.View(source=modelo)`.
  `vista.show()` abre ou reutiliza a janela. Em um script comum, a chamada
  bloqueia até a janela fechar. Confira a janela pelo título
  `Rebimboca - <name>` e pelo processo; fechar a janela encerra `show()` com
  código 0. `vista.close()` fecha todas as apresentações e conserva a
  definição da vista.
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
    return bim, model, mo


@app.cell
def _(bim, mo, model):
    picked, set_picked = mo.state(frozenset())
    cursor = bim.Selection(on_change=set_picked)
    vista = bim.View(source=model, name="Vista", selection=cursor)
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
    vista.material = (
        bim.Material(color="#ffd489", opacity=opacity.value) @ windows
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
vista = bim.View(source=modelo, name="Principal")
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

## Distinguir seleção, estilo e representação de trabalho

Confira `vista.selection` antes de agir. As vistas usam `bim.selection` como
cursor padrão. Para grupos independentes, forneça a mesma `bim.Selection()`
às vistas interessadas com `selection=`. Use
`vista.selection.set(*elementos)` para alterar só esse cursor. Os exemplos
abaixo usam o cursor da vista.

- **Selecionar** — `vista.selection.set(*elementos)` substitui a seleção
  desse cursor; sem argumentos, limpa.
- **Consultar** — `vista.selection()` lê a seleção atual desse cursor.
- **Iluminar** — `vista.environment = bim.Environment(sun_direction=(3, -4, 8), ambient_intensity=1.4)`.
  O vetor aponta para o sol. `sun_intensity=0` desliga a luz direcional.
- **Sombras solares** — `bim.Environment(shadows=True)`.
  Só superfícies opacas projetam sombra por padrão. Para forçar uma sombra
  sólida em superfícies translúcidas, use `bim.Behavior(cast_shadow=True)`.
  `receive_shadow=False` desativa a recepção. Phong e PBR recebem sombras.
  O mapa cobre o conjunto visível; sem superfície receptora não há sombra.
- **Inspecionar a triangulação** — `bim.Material(model="unlit", wireframe=True)`.
  O modelo padrão `"phong"` admite `specular`, `shininess`, `emissive` e
  `emissive_intensity` (1 por padrão). `bim.Material(emissive="red")`
  já emite; intensidade zero desliga a emissão e preserva a cor.
- **Preservar cores ao selecionar** — `bim.Behavior(highlightable=False)`
  desliga apenas o realce automático.
- **Editar o ambiente** — `papel.background = "ivory"` afeta todas as vistas
  que herdam o fundo de `papel`.
- **Variar o ambiente** — `vista.environment = bim.Environment(papel, background="white")`.
- **Compor um estudo** — `vista.style = bim.Style(base, material=regra)`.
- **Ajustar localmente** — `vista.material = tinta @ grupo` ou `vista.behavior = regra`.
- **Remover o ajuste** — `del vista.material` ou `del vista.behavior`.

Clique seleciona. Shift + clique alterna um elemento. `presets.default` compõe um ambiente com `selected @ bim.selection`.
Cada vista usa seu próprio cursor para o realce automático. Quando a regra
vencedora de uma propriedade depende desse cursor, a declaração explícita
prevalece. Por exemplo, `bim.Material(color="red") @ vista.selection`
mantém a cor vermelha e recebe opacidade 1. Uma cor geral ou aplicada a uma
captura `vista.selection()` continua sujeita ao realce.
Elementos ocultos ou com opacidade zero continuam ocultos.
Para impedir que o mouse selecione alguns elementos sem escondê-los, use
`bim.Behavior(selectable=False) @ elementos` num estilo. O clique atravessa
para o que estiver atrás, e a seleção programática com `cursor.set(...)`
continua válida. Estilos superiores podem restaurar `selectable=True`.

Para manter uma intervenção depois que a seleção mudar, capture o conjunto
atual. Se estiver vazio, confira o alvo antes de criar o estudo.

```python
alvos = vista.selection()
anterior = vista.material
vista.material += (bim.Material(color="yellow", opacity=0.5) @ alvos,)
```

Se o objetivo for ver a cor aplicada e a seleção puder ser desfeita, use
`vista.selection.set()`. Se o usuário quiser manter a seleção, explique
o realce. Para voltar ao estilo anterior, use `vista.material = anterior`.
Isso recupera a referência guardada, inclusive alterações posteriores no
objeto compartilhado.

## Compor e editar sem efeitos inesperados

- `style`, `material`, `behavior` e `environment` leem tuplas homogêneas.
  `bim.Style(*estilos)` aceita apenas estilos como bases. Use os canais nomeados para outras famílias. Os ajustes locais da vista
  sobrevivem à troca de estilo. Estilos com ambiente rejeitam `@`.
  `Style` só organiza fontes. Edite a aparência no material e a visibilidade
  e o clique no comportamento. `del m.opacity` restaura a herança.
  `estilo.resolve()` reúne conteúdo irrestrito e `estilo.resolve(elemento)`
  inclui regras aplicáveis. `vista.resolve()` consulta o ambiente efetivo.
  `Environment` não aceita `@`. `del vista.environment` restaura o ambiente herdado.
- `regra = estilo @ grupo` vincula o estilo à seleção. A restrição é imutável.
  `regra.source is estilo` é verdadeiro. Editar as fontes de `estilo` afeta todos os
  usos, inclusive outras vistas. Isso também vale para
  `bim.presets.ghost`, `bim.presets.hidden`, `bim.presets.visible` e os
  padrões globais.
- Use `bim.presets.ghost` para contexto claro com cobertura de 25% e
  clique atravessável. Use `bim.Style(bim.presets.ghost, behavior=bim.Behavior(selectable=True))`
  para selecioná-lo. Para manter os acabamentos e permitir a acumulação
  das superfícies, use `bim.Material(opacity=0.25)`.
- Para mudar apenas uma aplicação com um alvo, substitua essa contribuição por
  `bim.Style(material=(regra.source, bim.Material(color="red"))) @ regra.selection`. Recomponha o estudo
  com as demais contribuições na ordem desejada. Guarde as partes por nome
  se precisar removê-las ou editá-las separadamente.
- Para extensões, subclasses de `Behavior`, `Environment` e `Material` podem declarar
  `bim.Setting(tipo, default=..., doc=...)`. A família define o domínio
  da declaração. Os construtores recebem os
  valores como palavras-chave. Settings customizados só têm efeito quando um
  consumidor lê `vista.resolve(elemento, surface=superficie)` ou `vista.resolve()`; a apresentação padrão interpreta apenas
  os nativos. `default`/`doc` são metadados somente leitura e não preenchem
  ausências. `resolve` devolve somente declarações e não executa callables de
  settings customizados.
  Para dados callable use `object` ou `collections.abc.Callable` como regra.
- Em `bim.Style(material=(a @ grupo, bim.Material(opacity=0.5)))` a opacidade é geral. Em
  `bim.Material(a, opacity=0.5) @ grupo` ela se restringe ao grupo.
  Para as duas famílias, cada `@` deve encontrar o elemento, a superfície
  ou o nome exato de um `IfcSurfaceStyle`. `visible`, `selectable` e
  `opacity` também podem variar por superfície. `background` vale para a vista
  inteira e não atravessa `@`.
- Passe fontes posicionais antes das declarações nomeadas.
  Para uma sequência de regras, use `bim.Style(material=regras)`.
- `bim.Material(color="...") @ modelo.by_type(...)` congela o conjunto.
  Para um estilo que deva acompanhar edições do IFC e `vista.update()`,
  passe uma função sem argumentos, como `lambda: modelo.by_type("IfcWall")`
  (veja a lista abaixo). Reserve `bim.Selection()` para seleções
  interativas.

## Compor o conteúdo

Use `vista.source - terreno` diretamente, inclusive para uma tupla de
entidades IFC. Aplique uma regra com `material @ (vista.source - terreno)`
ou crie outra vista com essa expressão. Use `vista.source()` para capturar
os membros e comparar conjuntos. `vista.source -= terreno` altera apenas
a fonte da vista. `vista.selection -= terreno` altera o cursor compartilhado.

Para excluir do modelo a seleção atual use
`vista.source = modelo - vista.selection()`. Para excluir do recorte
existente use `vista.source -= vista.selection()`. Os parênteses capturam
a seleção, permitindo limpar o cursor sem desfazer a exclusão. Omita-os
somente se a exclusão precisar acompanhar a seleção.

## Escolher quando atualizar

Em `source` e `@`, a forma de passar o alvo determina o vínculo.

- **Conjunto fixo** — `modelo.by_type("IfcWall")` ou
  `vista.selection()`: fixado naquele momento.
- **Cursor interativo** — `vista.selection`: muda a cada alteração desse
  cursor.
- **Função sem argumentos** — `lambda: modelo.by_type("IfcWall")`: muda
  na criação e em `vista.update()`.
- **Seleções da restrição** — `regra.selections` preserva cada vínculo.
  Com um único alvo, `regra.selection` dá acesso a ele e `regra.selection()`
  lê os membros atuais.

Passe a função diretamente. Use `vista.update()` para atualizar as entradas da vista. Cada uso direto avalia a função na criação. Durante uma
atualização, a função é executada uma única vez. Uma função que lê
`vista.selection()` também espera pelo próximo ciclo de atualização.
Mantenha consultas sem efeitos colaterais. Selecionar ou iniciar outra
atualização durante uma atualização gera erro.

Alterações de estilos atualizam as vistas abertas automaticamente. Após
editar o IFC em memória, use `vista.update()` para a vista. `bim.update()` reavalia todas as consultas
vivas. `bim.update(modelo)` também reavalia todas as consultas e limita a
invalidação geométrica ao arquivo indicado. Nenhum relê o arquivo em disco.

Em `@`, uma string pode corresponder à classe IFC (incluindo subclasses,
sem distinguir maiúsculas), ao `GlobalId`, `Tag`, número STEP (`"#42"` ou
`"42"`), nome do tipo ou nome de um material associado, inclusive herdado.
Nomes e identificadores exigem correspondência exata. O nome do produto
não entra na busca. Uma correspondência de produto vale para todas as suas
faces; `IfcSurfaceStyle.Name` também pode corresponder só à superfície.
Se houver coincidência entre nomes ou arquivos, passe a entidade desejada
ou encadeie outra condição, como `vidro @ "ifcwindow" @ acabamento`.

`bim.Material(model="pbr", roughness=0.35, metallic=0.8)` usa o modelo
metallic-roughness do `MeshStandardMaterial` do pygfx. Os dois fatores
aceitam valores de 0 a 1, com padrões 0,5 e 0. `metallic` corresponde a
`metalness` no pygfx. Phong continua sendo o padrão. Os três modelos
preservam os valores declarados mesmo quando estão inativos.

Prefira os objetos prontos do canal correspondente: `style.maquette`,
`material.wood`, `behavior.hidden`, `environment.studio`, `camera.top`.
Em scripts, use `bim.style.maquette` etc. ou importe os módulos. Os
estilos de `bim.presets` continuam disponíveis em `bim.style`. Para uma
variação local, use `bim.Material(material.wood, roughness=0.8)`.

## Investigar o resultado

1. Confira `elemento in vista`. Um estilo não recoloca elementos excluídos.
2. Consulte `vista.explain()` para o fundo e `vista.explain(elemento)` para
   investigar um elemento. Em `decisions`, procure `status == "winner"`
   para encontrar a origem do valor apresentado. A ordem é de prioridade
   decrescente, inclusive para consultas sem dados. Cada entrada mostra `layer`,
   `definition`, `value` e o caminho completo em `path`. Antes de editar
   um estilo compartilhado, confira as outras vistas conhecidas que
   podem ser afetadas. Chave ausente em
   `resolve` significa "não declarado", não valor padrão:
   `{"color": "#3c5782"}` sem `opacity` mantém a opacidade do
   acabamento ou, na ausência dela, a da superfície IFC.
3. Confira `elemento in vista.selection()`. O realce automático fica fora de
   `resolve`. Uma regra explícita com `@ vista.selection` entra na resolução.
4. Consulte `vista.explain(elemento, surface=superficie)["appearance"]`.
   Use `vista.material = argila, vidro @ janelas @ vidros` ou
   `bim.Style(material=(argila, vidro @ janelas @ vidros))`.
   `Material(*fontes)` aceita apenas materiais irrestritos. A tupla
   `composition` preserva as referências em `Style` e `Material`.
   Para trocar fontes, recomponha a tupla ou o Style. As propriedades se
   combinam em ordem. Selecione entidades `IfcSurfaceStyle` do arquivo correto.
   `IfcMaterial` descreve a construção e não identifica faces. Para nomes
   exatos use `vidro @ "Vidro"`. Instâncias pygfx e funções intérpretes
   são rejeitadas. Cor e opacidade ausentes vêm do IFC.
   `appearance["resolved"]` reúne as duas famílias com o realce aplicável.
   Com `IfcSurfaceStyle`, compare `original` e `effective`. Para sombreamento
   plano, use `bim.Material(shading="flat")`. Use `.pygfx` só para obter
   uma instância independente de uma definição
   sem restrições. Edite a definição para propagar mudanças.
5. Verifique a janela desktop quando usou `show()` — confirme processo e
   título ou captura; não deduza a janela a partir de `render()`. Informe
   separadamente o que conferiu por declarações, por imagem renderizada e
   por janela observada.

Para auditar as declarações de cor no conteúdo da vista, inclusive em
elementos ocultos por estilo, use o exemplo abaixo. A consulta verifica
a presença de uma cor explícita antes do realce interativo. Para auditar
regras por superfície, inclua `surface=superficie` na consulta.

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
