# Rebimboca

*A tiny Python library for exploring the beauty and complexity of BIM.*

Abra um modelo IFC em 3D, consulte seus elementos com o
[IfcOpenShell](https://ifcopenshell.org/) e experimente diferentes
representações com a janela aberta.

## Primeira vista

Com Python 3.15 e Poetry, execute na raiz do repositório:

```sh
poetry install
poetry run rebimboca
```

O console já inclui as importações abaixo. Em scripts e notebooks, use
o exemplo completo e substitua `projeto.ifc` pelo caminho do seu arquivo.

```python
import ifcopenshell as ifc
import rebimboca as bim
from rebimboca import camera as c, material as m, scene, style as s

modelo = ifc.open("projeto.ifc")
vista = bim.View(modelo, style=s.maquette, camera=c.isometric)
vista.show()
```

Experimente uma linha de cada vez:

```python
paredes = modelo.by_type("IfcWall")
vista.style = s.ghost @ paredes
vista.style = s.maquette, m.wood @ "IfcDoor", scene.studio
vista.camera = c.top
vista.camera = c.isometric(zoom=1.2)
```

## Escolher e combinar estilos

| Catálogo | Console | Exemplos |
|---|---|---|
| `style` | `s` | `maquette`, `ghost`, `hidden`, `alert`, `selected` |
| `material` | `m` | `cardboard`, `acrylic`, `concrete`, `glass`, `wood` |
| `scene` | `scene` | `studio`, `night` |
| `camera` | `c` | `isometric`, `top` |

Os acabamentos e as ambientações também estão no catálogo principal.
`m.wood` e `s.wood`, por exemplo, são o mesmo objeto. Os presets são
somente leitura. Chame `m.wood()` para criar uma variação editável ou
informe os ajustes na chamada. Em scripts antigos, troque `bim.presets`
por `bim.style`.

```python
madeira = m.wood(roughness=0.8)
estudo = bim.Style(
    s.maquette,
    madeira @ "IfcDoor",
    s.ghost(opacity=0.4) @ paredes,
    scene.studio,
    shadows=False,
)
vista.style = estudo
```

A última declaração aplicável vence por propriedade. Os ajustes locais,
como `shadows=False`, prevalecem sobre as bases. A vista acompanha as
edições nas fontes compartilhadas:

```python
madeira.color = "sienna"
del madeira.color  # Volta a herdar a cor de m.wood
estudo.shadows = True
```

`@` aplica ao alvo apenas as propriedades de conteúdo. Fundo, iluminação
e sombras só entram na composição por estilos sem restrição.

```python
noturna = s.maquette(scene.night)
vista.style = noturna @ paredes
assert vista.resolve() == s.default.resolve()
vista.style += scene.night
assert vista.resolve() == scene.night.resolve()
```

`=` substitui a composição. `+=` acrescenta uma contribuição ou uma tupla
ao final de `vista.style` ou `vista.camera`. No console, `scene.night @ paredes`
mostra `[no content settings]`: a iluminação precisa entrar sem `@`.

## Consultar o modelo

Use `bim.element()` para consultar atributos e propriedades IFC e
`bim.surface()` para consultar uma superfície. Ambos aceitam um caminho
do IfcOpenShell ou uma função Python. Encadeie `@` para exigir que todas
as condições sejam atendidas.

```python
externa = bim.element("Pset_WallCommon.IsExternal")
fachada = s.alert(color="tomato") @ "IfcWall" @ externa
vidro = m.glass @ (bim.surface("Name") == "Vidro")
vista.style = estudo, fachada, vidro
```

`vista.resolve()` mostra o ambiente. Para investigar um elemento, use
`resolve` para ver os valores e `explain` para descobrir de onde vieram.

```python
if paredes:
    parede = paredes[0]
    print(vista.resolve(parede))
    print(vista.explain(parede)["decisions"])
```

## Selecionar e comparar

Clique para selecionar, use Shift + clique para adicionar ou retirar
elementos e clique no fundo para limpar. Por padrão, as vistas compartilham
`bim.selection`. Passe `selection=bim.Selection()` para isolar uma vista.

```python
detalhe = bim.View(source=vista.selection, name="Detalhe", style=s.maquette)
detalhe.show()
vista.selection.set(paredes)
captura = vista.selection()
vista.selection.set()
```

`detalhe` acompanha a seleção ao vivo. `captura` conserva os elementos
selecionados naquele instante. Para manter uma consulta ao modelo vinculada,
passe uma função sem argumentos a `source` ou `@` e use `vista.update()`
após editar o IFC.

## Imagens e notebooks

- `vista.render()` devolve uma imagem RGBA.
- `vista.save("vista.png", size=(1200, 800))` grava um PNG.
- `vista.present(canvas)` usa um canvas fornecido pela aplicação.
- `vista.close()` fecha as apresentações da vista.

No Marimo, `vista.show()` devolve um widget. Explore os [exemplos](examples/)
ou abra o estudo com duas vistas e ajuste o caminho do IFC:

```sh
poetry run marimo edit examples/ifc_marimo.py
```
