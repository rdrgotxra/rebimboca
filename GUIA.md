# Da linha de comando ao desenho

**Por que `base.opacity = 0.4` pode mudar uma parede em duas janelas, enquanto `del estudo.opacity` pode mudar só uma delas?** Vamos seguir os objetos que recebem cada comando até conseguir prever o resultado.

Este roteiro acompanha a branch `experiment/general-update`. No editor, procure também por `# [Estudo]`. Para acompanhar no depurador, coloque um ponto de parada na primeira instrução da função indicada e execute a linha do roteiro.

**Como ler.** Digite os blocos **Shell** em ordem, uma linha por vez. Os blocos **Por dentro** reproduzem trechos da biblioteca para leitura. As verificações com `assert` ficam silenciosas quando a previsão está correta.

[Preparar](#1-preparar) · [Declarar](#2-declarar) · [Compor](#3-compor) · [Consultar](#4-consultar) · [Desenhar](#5-desenhar) · [Editar](#6-editar) · [Interpretar](#7-interpretar) · [Selecionar](#8-selecionar) · [Compartilhar](#9-compartilhar) · [Encerrar](#10-encerrar)

## 1. Preparar

Na raiz do repositório, com as dependências instaladas, abra o console.

```sh
poetry run rebimboca
```

[`__main__.main`](src/rebimboca/__main__.py#L10) inicia o console `asyncio` do Python. O arquivo de inicialização importa `rebimboca as bim` e os presets. O loop já ativo permite continuar digitando depois de abrir uma janela. Em um script síncrono, `show()` pode bloquear até a janela fechar.

**Shell**

```python
import rebimboca as bim
import pygfx as gfx
from tests.test_ifc import _wall

a, parede = _wall(0)
b, vizinha = _wall(4)
```

| Comando | O que acontece |
|---|---|
| `import rebimboca as bim` | [A fachada](src/rebimboca/__init__.py) reúne `View`, `Style`, presets e funções. No console da Rebimboca, repetir o import apenas explicita a origem de `bim`. |
| `import pygfx as gfx` | Disponibiliza os materiais gráficos que usaremos adiante. |
| `from tests.test_ifc import _wall` | Importa [uma função auxiliar dos testes](tests/test_ifc.py#L13). Ela só faz parte deste exercício no repositório. |
| `a, parede = _wall(0)` | Cria um arquivo IFC em memória e uma parede de 2 m de comprimento na posição x = 0. |
| `b, vizinha = _wall(4)` | Cria outro arquivo com uma parede na posição x = 4 m. Mantenha `a` e `b` vivos durante o exercício. |

Os dois arquivos podem repetir números STEP. A Rebimboca usa a entidade no contexto de seu arquivo como identidade. Essa escolha permite distinguir as paredes ao consultar, pintar e selecionar.

**Com um projeto real.** Em uma sessão separada, use `import ifcopenshell as ifc`, `arch = ifc.open("projeto.ifc")` e `view = bim.View(source=arch)`. O IfcOpenShell abre o arquivo. A Rebimboca só entra na terceira linha, quando [`products`](src/rebimboca/_ifc.py#L81) escolhe candidatos com representação e descarta espaços e volumes de abertura. As contagens e cores previstas a seguir pressupõem as duas paredes do exercício.

## 2. Declarar

**Shell**

```python
base = bim.Style(background="ivory", opacity=0.8)
estudo = base(opacity=0.25)
recorte = estudo @ parede
assert recorte.source is estudo
assert recorte.declared == {}
assert recorte.opacity == 0.25
assert recorte.background is None
```

### `base = bim.Style(...)`

[`Style.__init__`](src/rebimboca/_style.py#L101) cria um dicionário de declarações locais e um conjunto fraco de observadores. Quando o construtor executa `self.opacity = opacity`, Python encontra na classe um objeto [`Setting`](src/rebimboca/_style.py#L19). Esse descritor intercepta a escrita por `__set__`.

**Por dentro** · [`Setting.__set__`](src/rebimboca/_style.py#L43), após validar o valor

```python
previous = instance._declared.get(self.name, _MISSING)
instance._declared[self.name] = value
```

Aqui `instance` é `base`, `self.name` é `"opacity"` e `value` é `0.8`. Um valor inválido falha antes da escrita. Uma eventual falha gráfica acontece depois dela. Neste momento não há janela observando `base`.

### `estudo = base(opacity=0.25)`

[`Style.__call__`](src/rebimboca/_style.py#L184) cria uma especialização, liga sua fonte a `base` e escreve apenas a nova opacidade. A relação é viva. Se o fundo de `base` mudar, `estudo.background` acompanhará a mudança.

### `recorte = estudo @ parede`

[`Style.__matmul__`](src/rebimboca/_style.py#L202) cria uma especialização e usa [`Selection`](src/rebimboca/_selection.py#L110) para guardar um `frozenset` com a parede. Aplicar `@` novamente calcula a interseção. A seleção fica congelada e os vínculos entre Styles permanecem vivos.

```text
objeto       declaração local                 fonte       alcance
recorte      {}                               estudo      {parede}
estudo       opacity = 0.25                   base        livre
base         background = ivory, opacity = 0.8 nenhuma     livre
```

As quatro verificações inspecionam a fonte, a declaração local, a leitura herdada e o limite de domínio. [`Setting.__get__`](src/rebimboca/_style.py#L33) encontra a opacidade em `estudo` por meio de [`_owner`](src/rebimboca/_style.py#L219). O fundo pertence à vista inteira. A leitura de `recorte.background` para antes de percorrer a linhagem.

## 3. Compor

**Shell**

```python
view = bim.View(source=(a, b), style=base)
view.overlay = recorte
assert view.source == {parede, vizinha}
assert view.overlay == (recorte,)
```

**Primeira linha.** [`View.__init__`](src/rebimboca/_view.py#L141) guarda duas seleções, `_source` e `_exclude`. `Selection` distingue arquivos inteiros, funções e elementos avulsos. [`View._rebind`](src/rebimboca/_view.py#L189) usa os elementos da fonte para criar o vínculo com [`Geometry`](src/rebimboca/_geometry.py#L47). Cada arquivo tem um acervo compartilhável. Nenhuma dessas operações pede triângulos.

**Segunda linha.** [`Component.__set__`](src/rebimboca/_view.py#L106) recebe o valor e usa [`style_sequence`](src/rebimboca/_view.py#L73) para transformá-lo em uma tupla. A ordem importa porque declarações posteriores podem vencer. [`_on_change`](src/rebimboca/_view.py#L298) encontra a vista fechada e termina ali.

**As verificações** mostram a diferença entre conteúdo, que elimina duplicatas, e representação, que preserva ordem e repetições. Compare `view.source`, o universo de elementos, com `recorte.source`, o Style do qual ele herda.

## 4. Consultar

**Shell**

```python
assert view.resolve() == {"background": "ivory"}
assert view.resolve(parede) == {"opacity": 0.25}
assert view.resolve(vizinha) == {"opacity": 0.8}
relato = view.explain(parede)
assert relato["origins"]["opacity"] == ("overlay", 0, estudo)
```

**Por dentro** · trecho de [`View._resolve`](src/rebimboca/_view.py#L236)

```python
for index, style in enumerate(styles):
    values = style.resolve(element)
    result.update(values)
    if origins is not None:
        for key in values:
            origins[key] = (layer, index, style._owner(key))
```

O laço externo visita primeiro `style`, depois `overlay`. Para simular o laço interno, anote o dicionário depois de cada contribuição de [`Style.resolve`](src/rebimboca/_style.py#L233).

| Consulta | Contribuição de `base` | Contribuição de `recorte` | Resultado |
|---|---|---|---|
| Sem argumento | Fundo marfim | `{}` | Fundo marfim |
| `parede` | Opacidade 0,8 | Opacidade 0,25 | Opacidade 0,25 |
| `vizinha` | Opacidade 0,8 | `{}` | Opacidade 0,8 |

[`explain`](src/rebimboca/_view.py#L258) pede o mesmo percurso com registro de procedência. O primeiro item do overlay é `recorte`, mas quem escreveu `0.25` foi `estudo`. Por isso aparecem juntos `"overlay"`, o índice `0` e o objeto `estudo`.

**Shell**

```python
view.exclude = vizinha
assert vizinha not in view
assert view.explain(vizinha)["content"] == "excluded"
assert view.resolve(vizinha) == {"visible": False}
```

`exclude` congela a seleção. [`View.__contains__`](src/rebimboca/_view.py#L229) consulta a fonte e desconta a exclusão. A resolução termina antes dos Styles. Um elemento fora da fonte receberia o motivo `"outside"`. Vamos manter a exclusão para observar seu efeito na primeira abertura.

## 5. Desenhar

**Shell**

```python
view.show()
```

A primeira janela enquadra apenas `parede`. [`View.show`](src/rebimboca/_view.py#L314) constrói uma [`Viewport`](src/rebimboca/_viewport.py#L43). Durante a construção ocorre a primeira sincronização. Depois a vista se inscreve nos Styles e solicita o desenho ao canvas.

**Por dentro** · as três linhas centrais de [`Viewport._sync`](src/rebimboca/_viewport.py#L118)

```python
shapes = view._geometry.shapes(view.exclude)
parts, appearances = self._palette.resolve(view, shapes, selection())
self._layout.update(parts, appearances)
```

| Etapa | Dado que chega | Dado que sai neste exemplo |
|---|---|---|
| [`Geometry.shapes`](src/rebimboca/_geometry.py#L77) | Dois arquivos e uma exclusão | Só a parede do arquivo `a` |
| [`_Store.prepare`](src/rebimboca/_geometry.py#L25) | Produtos incluídos sem resultado salvo | Triângulos guardados no acervo do arquivo |
| [`triangulate`](src/rebimboca/_ifc.py#L100) e [`_parts`](src/rebimboca/_ifc.py#L9) | Representação IFC | Posições em metros e índices de triângulos por superfície |
| [`Palette.resolve`](src/rebimboca/_materials.py#L54) | Geometria, declarações e seleção | Dois mapas com a mesma chave `(parede, None)`, um de triângulos e outro de materiais |
| [`Layout.update`](src/rebimboca/_meshes.py#L61) | Partes e materiais | Uma malha no grupo da cena |
| [`Viewport._draw`](src/rebimboca/_viewport.py#L153) | Cena e câmera | Quadro desenhado pelo renderer |

`None` na chave indica que a parede do exercício não possui superfície identificada. A [aparência padrão](src/rebimboca/_ifc.py#L53) fornece cinza azulado. A opacidade 0,25 veio do overlay. Um produto com duas superfícies poderia fornecer duas partes para o mesmo elemento.

**Shell**

```python
del view.exclude
assert vizinha in view
```

[O deleter de `exclude`](src/rebimboca/_view.py#L186) reatribui uma coleção vazia. Agora há uma janela, então `_refresh → Viewport.update → _sync`. O acervo de `a` já contém a primeira parede. Só `b` precisa triangular. O enquadramento anterior pode deixar a vizinha fora da tela, pois a câmera já estava ativa. Afaste a câmera ou execute a sequência abaixo.

**Shell**

```python
view.close()
view.show()
```

[`_release`](src/rebimboca/_viewport.py#L183) desmonta a apresentação. [`_closed`](src/rebimboca/_view.py#L339) desfaz as inscrições. A nova janela enquadra as duas paredes, reutilizando os triângulos. A câmera atual pertence à apresentação e é recriada na reabertura. Outra chamada a `show()` com a janela ainda aberta reutilizaria a janela.

## 6. Editar

**Shell**

```python
base.opacity = 0.4
assert view.resolve(parede)["opacity"] == 0.25
assert view.resolve(vizinha)["opacity"] == 0.4
del estudo.opacity
assert view.resolve(parede)["opacity"] == 0.4
assert view.explain(parede)["origins"]["opacity"] == ("overlay", 0, base)
```

**Primeira escrita.** A janela observa [os Styles e seus ancestrais](src/rebimboca/_view.py#L279). A nova declaração em `base` chega à vizinha. Na primeira parede, a busca que começa em `recorte` ainda encontra `estudo.opacity` antes de alcançar `base`.

**Exclusão da declaração.** [`Setting.__delete__`](src/rebimboca/_style.py#L59) remove apenas a chave local. A busca passa por `recorte` e `estudo` até encontrar `base`. A última verificação mostra que a contribuição vencedora continua chegando pelo overlay.

```text
base.opacity = 0.4                   del estudo.opacity
       │                                     │
Setting.__set__                       Setting.__delete__
       └─────────────────┬───────────────────┘
                   Style._notify
                   refresh_views
                   View._refresh
                   Viewport.update
                   _sync → pedido de desenho
```

[`refresh_views`](src/rebimboca/_style.py#L253) tenta atualizar todos os interessados antes de comunicar falhas. Uma única vista que observa `base` por dois caminhos recebe uma notificação. O mecanismo de composição continua respeitando todas as posições do Style.

**Shell**

```python
base.background = "#202c38"
```

O fundo escurece. [`Viewport.update`](src/rebimboca/_viewport.py#L159) altera o fundo e ainda executa `_sync`. Percorrer elementos, triangular o IFC e recriar buffers são trabalhos distintos. Aqui ocorre o primeiro. Os acervos e lotes inalterados evitam os outros dois.

## 7. Interpretar

**Shell**

```python
metal = gfx.MeshStandardMaterial(color="tomato", metalness=0.6)
chamadas = []


def interpretar(superficie):
    chamadas.append(superficie)
    return metal


base.material = interpretar
assert chamadas == [None]
assert view.resolve(parede)["material"] is interpretar
assert chamadas == [None]
```

No console, a linha vazia encerra a função. A primeira linha cria um material pygfx. A lista funciona como um contador visível e a definição de `interpretar` ainda não executa seu corpo.

Ao atribuir a função, [`_validate.material`](src/rebimboca/_validate.py#L28) aceita o valor chamável. Como a janela está aberta, a notificação provoca a interpretação durante a própria atualização. [`_interpret`](src/rebimboca/_materials.py#L125) usa o par identidade da função e superfície como chave temporária. As duas paredes compartilham a chave `None`, então a função roda uma vez neste ciclo. A consulta seguinte devolve a própria função e deixa a lista intacta.

[`_variant`](src/rebimboca/_materials.py#L13) prepara uma variante para aplicar a opacidade e habilitar a identificação por clique sem alterar `metal`. A reconstrução usa parâmetros públicos do construtor. Materiais externos que não expõem esses parâmetros podem exigir outra solução.

**Shell**

```python
branco = gfx.MeshPhongMaterial(color="ivory")
destaque = bim.Style(material=branco) @ parede
view.overlay = recorte, destaque
assert view.resolve(parede)["material"] is branco
assert view.resolve(vizinha)["material"] is interpretar
```

O material marfim é um objeto pronto. `@` limita sua contribuição à primeira parede. A atribuição da tupla muda as inscrições e resolve os dois overlays em ordem. A opacidade continua independente do material.

[`by_surface`](src/rebimboca/_meshes.py#L44) agrupa por superfície e material gráfico efetivo. Antes havia duas partes com a mesma aparência. Agora são dois lotes. [`_combine`](src/rebimboca/_meshes.py#L16) ajusta índices ao juntar partes. Quando um lote mantém as mesmas partes e os mesmos arrays, o layout pode trocar apenas o material da malha.

**Shell**

```python
del view.overlay
base.material = {}.get
del base.material
```

1. Apagar o overlay remove as duas intervenções. As duas paredes voltam ao metal.
2. O método `get` de um dicionário vazio devolve `None`. Isso pede a aparência IFC de cada superfície. A função continua declarada.
3. Apagar `base.material` remove a declaração. Neste caso a imagem é semelhante, mas `"material"` desaparece de `view.resolve(parede)`. Se houvesse uma declaração herdada, a exclusão poderia revelá-la.

## 8. Selecionar

**Shell**

```python
bim.select(parede)
assert bim.selection() == {parede}
fixo = bim.ghost @ bim.selection()
bim.select(vizinha)
assert fixo.scope == {parede}
bim.select()
```

[`select`](src/rebimboca/_view.py#L25) substitui a seleção compartilhada. A diferença simétrica identifica entradas e saídas e limita as vistas notificadas. `selection()` devolve o conjunto congelado. O Style `fixo` captura a seleção daquele instante. Trocar a seleção desloca o realce laranja, mas o alcance de `fixo` continua igual. A última chamada limpa o realce.

**Experimente com o mouse.** Clique numa parede, use Shift + clique na outra e clique no fundo para limpar. O percurso de um clique faz o caminho inverso do desenho.

```text
ponteiro → malha e número da face → parte → elemento → bim.select
```

[`_pointer`](src/rebimboca/_viewport.py#L85) distingue clique de arrasto. [`Layout.pick`](src/rebimboca/_meshes.py#L103) procura a face nos limites gravados durante o empacotamento. Se duas partes têm 12 faces cada, os limites são `[12, 24]`. A face 11 pertence à primeira e a 12 já pertence à segunda. O realce é aplicado na apresentação e não aparece em `view.resolve`.

## 9. Compartilhar

**Shell**

```python
outra = bim.View(source=parede, style=base)
outra.show()
estudo.opacity = 0.2
view.overlay = recorte
base.opacity = 0.6
assert view.resolve(parede)["opacity"] == 0.2
assert outra.resolve(parede)["opacity"] == 0.6
del estudo.opacity
assert view.resolve(parede) == outra.resolve(parede)
```

| Comando | Efeito |
|---|---|
| `outra = ...` | A fonte é uma entidade avulsa. O vínculo geométrico encontra o mesmo acervo de `a`. |
| `outra.show()` | A nova janela cria sua própria câmera, cena e malhas. Os triângulos da parede já estavam prontos. |
| `estudo.opacity = 0.2` | Nenhuma das duas vistas observa `estudo` neste instante. O overlay anterior foi removido. |
| `view.overlay = recorte` | A primeira vista volta a observar `recorte` e sua linhagem. A segunda continua usando só `base`. |
| `base.opacity = 0.6` | As duas vistas recebem a mudança. A primeira conserva 0,2 na parede e mostra 0,6 na vizinha. A segunda mostra a parede com 0,6. |
| `del estudo.opacity` | Só a primeira vista precisa receber a edição. As duas agora resolvem a parede da mesma forma. |

Esse é o motivo da diferença proposta no início do guia. **Quem recebe a notificação depende dos vínculos. Quem muda de aparência depende da precedência.**

## 10. Encerrar

**Shell**

```python
outra.close()
view.close()
view.source = parede, vizinha
view.source = a, b
bim.update(a)
imagem = view.render(size=(320, 240))
assert imagem.shape == (240, 320, 4)
del view.source
del outra.source
```

| Comando | O que permanece e o que muda |
|---|---|
| `outra.close()` e `view.close()` | As janelas e inscrições são liberadas. As vistas conservam definições e referências aos acervos. |
| `view.source = parede, vizinha` | [A propriedade `source`](src/rebimboca/_view.py#L159) passa a registrar elementos avulsos. A união continua igual. |
| `view.source = a, b` | Os mesmos elementos voltam a vir de arquivos inteiros. Um produto novo poderá entrar após uma atualização. |
| `bim.update(a)` | [`update`](src/rebimboca/_view.py#L38) reavalia as seleções vinculadas e [invalida seu acervo](src/rebimboca/_geometry.py#L35). Fizemos isso sem editar o IFC para observar o ciclo. As vistas fechadas aguardam a próxima apresentação. |
| `imagem = view.render(...)` | [`render`](src/rebimboca/_viewport.py#L23) cria uma apresentação temporária. Só `a` precisa de nova triangulação. O canvas é fechado depois da cópia dos pixels. |
| `assert imagem.shape ...` | O tamanho pedido usa largura e altura. O array tem linhas, colunas e quatro canais RGBA. |
| `del view.source` e `del outra.source` | Cada vista abandona seus vínculos. O [registro fraco](src/rebimboca/_geometry.py#L16) permite liberar cada acervo quando desaparece a última referência forte. Os arquivos do exercício continuam nas variáveis `a` e `b`. |

## 11. Comparar uma escolha fixa com uma consulta

**Shell**

```python
escolha = [parede]


def consultar():
    return escolha


fixa = bim.ghost @ consultar()
vinculada = bim.ghost @ consultar
detalhe = bim.View(source=consultar)
escolha[:] = [vizinha]
assert detalhe.source == {parede}
bim.update()
assert fixa.scope == {parede}
assert detalhe.source == vinculada.scope == {vizinha}
```

- A chamada `consultar()` entrega a lista. O operador `@` captura os elementos naquele instante.
- Passar `consultar` guarda a função e calcula o primeiro resultado. Cada atribuição inicial faz sua própria consulta.
- A mudança na lista fica pendente até [`update`](src/rebimboca/_view.py#L38). [`renew`](src/rebimboca/_selection.py#L125) calcula todos os conjuntos antes de publicá-los. Nesta atualização, uma só chamada atende o estudo e a vista fechada.
- `bim.update(a, b)` também reavalia as consultas, mas invalida a geometria apenas dos arquivos informados. Sem argumentos, todos os acervos das vistas são invalidados.

Para acompanhar a ordem no depurador, pare em [`_update`](src/rebimboca/_view.py#L57) e entre em [`View._apply_update`](src/rebimboca/_view.py#L193). Cada vista confere as mudanças nas seleções e nos arquivos. Se a fonte mudou, ela renova o vínculo geométrico, inclusive quando está fechada. Só depois de visitar todas as vistas o coordenador chama `refresh_views`. Assim, quando a primeira janela desenha, as outras vistas já conhecem o novo conteúdo.

Em um IFC com pilares e vigas, experimente a mesma ideia com uma função que devolva `arch.by_type(tipo)`. Comece com `tipo = "IfcColumn"`, guarde a escolha fixa e a vinculada, depois execute `tipo = "IfcBeam"` e `bim.update()`. A primeira continua apontando para os pilares e a segunda passa a acompanhar as vigas.

## Para conferir sem abrir uma janela

Na raiz, execute `poetry run pytest tests/test_ifc_views.py tests/test_geometry.py tests/test_materials.py`. Há testes que usam GPU fora da tela. Para estudar só declarações e composição, comece por `poetry run pytest tests/test_styles.py tests/test_view.py`.

| Se sua pergunta for… | Abra primeiro |
|---|---|
| Quem declarou o valor que estou lendo? | [`Style._owner`](src/rebimboca/_style.py#L219) e [`View.explain`](src/rebimboca/_view.py#L258) |
| Por que a janela recebeu uma edição? | [`View._observe`](src/rebimboca/_view.py#L289) e [testes de observação](tests/test_view.py) |
| Por que o importador rodou novamente? | [`_Store.prepare`](src/rebimboca/_geometry.py#L25) e [testes de acervo](tests/test_geometry.py) |
| Por que a imagem mudou se `resolve` devolveu a mesma coisa? | [`Palette.resolve`](src/rebimboca/_materials.py#L54) e [testes de materiais](tests/test_materials.py) |
| O agrupamento mudou a identidade do clique? | [`Layout.pick`](src/rebimboca/_meshes.py#L103) e [testes de malhas](tests/test_meshes.py) |
