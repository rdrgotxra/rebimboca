# Rebimboca por dentro

Este guia acompanha o caminho de uma declaração até o quadro na branch
`opencode`, derivada de `experiment/material-layer` (`e2b9b02`). O
tutorial ensina a usar a biblioteca; `CONTEXT.md` registra decisões e
limites.

## 1. API pública

O ponto de entrada é `src/rebimboca/__init__.py`. A superfície pública
tem nove nomes em `__all__`: `View`, `Style`, `Material`, `Setting`,
`Selection`, `selection`, `update`, `Camera` e `presets`.

| Objeto | Papel |
|---|---|
| `View` | Fonte, estilo, cursor, câmera opcional e apresentações |
| `Style` | Declarações gráficas por elemento ou vista |
| `Material` | Declarações parciais de acabamento por superfície |
| `Setting` | Descriptor tipado com escopo, default e doc |
| `Selection` / `selection` | Cursor interativo explícito ou padrão |
| `update` | Ciclo síncrono para consultas, seleções e modelos |
| `Camera` | Ponto de vista compartilhado |
| `presets` | Estilos compartilhados: default, selected, ghost etc. |

`style @ alvo` e `material @ alvo` devolvem uma `Restriction`. Operações
entre seleções devolvem conjuntos vinculados. `view.present(canvas)`
devolve uma `Presentation`; nenhum desses resultados precisa ser
importado para uso comum.

## 2. Definições compartilhadas

`_definition.py` não depende de IfcOpenShell nem de pygfx. Ele reúne:

- `Setting`: valida e guarda declarações locais em `_element` ou `_view`.
  `None` e `del` removem; zero e `False` são valores reais.
- `_Definition`: fontes ordenadas, declarações locais, `declared`,
  `resolve`, `explain`, `repr`, usuários fracos e fontes de notificação.
- `Restriction`: par imutável entre uma definição e um conjunto vivo.
  `.source` é a definição original; `.style` continua como aliás de
  compatibilidade. Restrições sucessivas preservam todos os alcances.
- `_Context(element, surface=None)`: alvo interno de resolução.

`_applicable` percorre da maior para a menor prioridade: a última fonte
vence por propriedade, declarações locais vencem fontes e `setdefault`
guarda o primeiro valor. A verificação de restrição ocorre antes de
marcar uma definição como visitada; por isso uma restrição recusada não
esconde uma aparição posterior da mesma fonte. Em `explain(..., paths=True)`
os caminhos vencedores e perdedores são preservados.

Cada restrição é testada pelo domínio da definição: `Style` só compara
o elemento; `Material` aceita elemento ou superfície em cada alcance.
Assim, `vidro @ janelas @ vidros` pode satisfazer o primeiro alcance
pela janela e o segundo pela superfície IFC. As interseções de seleção
continuam vivas e notificam consumidores.

`dependencies(sources)` coleta definições e seleções uma única vez,
percorrendo fontes, restrições e valores declarados em settings —
inclusive tuplas e objetos `Material`. `Style.material` usa essa
caminhada para que uma edição em um `Material` alcance as vistas sem
precisar de apresentação aberta.

## 3. Style e Material

`Style` declara `visible`, `selectable`, `opacity`, `color`,
`background` e `material`. `background` tem escopo de vista; os demais
são por elemento. `Style.resolve()` sem alvo mostra só declarações de
vista, preservando o contrato anterior; `Style.resolve(elemento)` mostra
as declarações de elemento.

`Material` herda `_Definition` e usa os mesmos descritores. Seus settings
são `color`, `opacity`, `shading` (`smooth`/`flat`, default `smooth`),
`blend` (`auto`, `solid`, `blend`, `weighted_blend`, `dither` ou `bayer`)
e `side` (`front`, `back` ou `both`). `Material("flat")` é atalho de
`shading`. Uma declaração parcial só contém o que foi declarado; por isso
um Material vazio não substitui um material nativo inferior. Por
compatibilidade, ler `.shading` num `Material()` vazio ainda devolve
`smooth`, e seu `repr` corresponde ao formato histórico; `.declared` e
`.resolve()` permanecem vazios.

Fontes de `Material` podem ser outros `Material` ou restrições deles.
`Material(a, b)` aplica `a` e depois `b`; declarar um valor local vence
as fontes e apagá-lo restaura a herança. `Style.material` aceita:

- um `Material`, uma restrição ou uma tupla preservada de declarações;
- um material de malha pygfx;
- uma função intérprete que recebe a superfície IFC (ou `None`).

`Material(*regras)` compila a tupla de regras numa única definição
editável. Matrizes de regras e `Style.material` produzem a mesma
resolução contextual.

`Material.pygfx` constrói uma cópia `MeshPhongMaterial` independente para
um `Material` sem restrições ou fontes contextuais. Se o composto depende
de elemento ou superfície, `.pygfx` levanta `ValueError`; a resolução
acontece em `Palette` durante a apresentação.

## 4. View, camadas e inspeção

`View.style` aceita `None`, um `Style`/restrição ou uma tupla deles. A
tupla pertence ao usuário e não recebe settings. `View._visible()` resolve
as propriedades gráficas por elemento, guarda as camadas efetivas em
`_Visible.sources` e inclui o realce de seleção por último.

`view.resolve(elemento)` mostra as propriedades de `Style` sem realce.
`view.explain(elemento)` mostra `content`, `resolved`, `presented` e
`decisions`. Para incluir o acabamento, `view.explain(elemento, surface=...)`
acrescenta `appearance` com:

- `resolved`: propriedades efetivas das regras de `Material`;
- `decisions`: declarações por propriedade, com camada, definição,
  caminho e valor;
- `fallback`: intérprete declarado, sem executá-lo.

`Style.explain(elemento, surface=...)` e `Material.explain(...)` usam o
mesmo mecanismo compartilhado; `resolve`/`explain` de uma restrição
respeitam seus alcances vivos.

## 5. Do material ao quadro

`_materials.Palette.resolve` recebe os elementos visíveis e as formas
por superfície.

1. Para cada par `(elemento, superfície)`, `_resolve_appearance` percorre
   as declarações de `Style.material` da maior para a menor prioridade.
2. Regras de `Material` são resolvidas com `_Context(elemento, superfície)`
   e compõem propriedades por `setdefault`. Uma regra que não se aplica
   deixa a decisão anterior intacta.
3. Um material pygfx ou um intérprete é uma decisão nativa completa:
   substitui camadas inferiores. Um intérprete pode devolver `None`
   (aparência IFC), material nativo, `Material`, restrição ou tupla. Se
   devolver `Material`, suas regras entram na composição e suas
   dependências dinâmicas são registradas na `View`.
4. Com propriedades declarativas aplicáveis, `_make` cria um
   `MeshPhongMaterial` e aplica os defaults: branco, opaco, `smooth`,
   `both` e `weighted_blend` quando a opacidade efetiva é menor que 1.
5. Sem propriedades declarativas, um material nativo é adaptado por
   `_variant`; sem base externa, `_base_appearance` lê a cor e a
   transparência `IfcSurfaceStyle`.
6. `Style.color` e `Style.opacity` substituem `Material.color` e
   `Material.opacity` independentemente da ordem das camadas. A distinção
   entre override gráfico e propriedade intrínseca permanece visível em
   `explain`.

`Palette.materials` mantém a coleção de definições usadas para
compatibilidade; `Palette.interpreted` registra os callables executados
no ciclo. O cache de materiais fica limitado a 1.024 variantes por
apresentação. Triângulos continuam compartilhados por arquivo em
`_store.py`; mudanças visuais não retriangulam. `Layout` preserva
picking, proxies para superfícies translúcidas e a máscara Bayer do
`presets.ghost`.

## 6. Reatividade e ciclos de vida

- `Setting` chama a definição ao mudar; `_Definition._notify` atualiza as
  vistas em `_users` (fracos).
- `Style.material` é volátil: ao trocar o valor, `View._bind_layers`
  recalcula dependências e remove vínculos antigos antes da atualização.
- `Material` editado notifica as vistas diretamente porque a caminhada
  de dependências desce pelas fontes e valores declarados.
- Restrições sobre seleções, cursores ou consultas entram em
  `dependencies.selections`; `Selection.set` e `bim.update(...)` renovam
  os conjuntos antes de redesenhar.
- Materiais e seleções devolvidos por intérpretes entram em
  `_dynamic_styles`/`_dynamic_selections` da vista e são substituídos
  quando a declaração de material muda.
- Fechar uma apresentação não apaga a definição da vista. Cursor global,
  fontes e consultas podem conservar entidades; para liberar, limpe o
  cursor ou descarte a definição e a consulta.

## 7. Mapa de módulos

```text
__init__ → _definition, _style, _material, _view, _selection, _runtime, presets
_definition → _selection, _validate, _runtime e _inspect (sob demanda)
_style → _definition, _validate
_material → _definition, _validate, _materials/_pygfx (sob demanda)
_view → _definition, _style, _selection, _store, _runtime, _validate, presets
      → _inspect, _materials, _presentation/_viewport (sob demanda)
_runtime → _definition, _selection, _store, _ifc, _view
_materials → _definition, _material, _ifc, _geometry, _style
_presentation → _materials, _meshes, _style, _validate
```

Para revisar o desenho, experimente: `Style(base, color=...)` e
`Material(base, color=...)`; restrição em elemento e superfície; uma
edição em `Material` com uma apresentação aberta; e
`view.explain(..., surface=...)` antes de abrir a janela.
