---
name: rebimboca
description: Use a Rebimboca em Python para investigar modelos IFC, compor vistas e estilos, interpretar materiais ou renderizar imagens.
---

## Modelo conceitual

O IfcOpenShell fornece os modelos e as entidades que identificam os
elementos. Uma `View` define o conteúdo e sua representação. Um `Style`
reúne declarações visuais reutilizáveis. A viewport apresenta a vista
em uma janela. A vista também funciona fechada, inclusive para investigar
as declarações ou renderizar uma imagem. O pygfx fornece os materiais.

A base global é `bim.styles.default`. Cada vista tem uma única camada
pública, `vista.overlay`, inicialmente um Style vazio independente.
Um overlay explícito é compartilhado por referência. Para manter o
estudo existente ao mudar o fundo, use
`vista.overlay = bim.Style(vista.overlay, background="ivory")`.

## Gramática

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")


def paredes():
    return modelo.by_type("IfcWall")


base = bim.Style(background="ivory", opacity=0.4)
destaque = bim.Style(base, opacity=1, color="tomato")
vista = bim.View(source=modelo, overlay=bim.Style(base, destaque @ paredes))
```

- Atribua um único Style a `vista.overlay`. Use
  `bim.Style(base)` para editar uma variação vinculada e
  `bim.Style(a, b)` para compor fontes em ordem. As declarações locais
  vencem. `del destaque.opacity` volta a acompanhar a fonte.
- Só `@` restringe. Em `bim.Style(a @ paredes, opacity=0.5)` a opacidade
  é geral. Em `bim.Style(a, opacity=0.5) @ paredes` tudo fica restrito.
  Restrições sucessivas se intersectam e preservam a leitura direta
  do estilo restrito. Uma composição ignora fontes restritas ao ler
  propriedades gerais. Use `resolve(elemento)` para aplicar os alcances.
- Use `vista.overlay = bim.Style(vista.overlay, c)` para acrescentar
  uma contribuição e `del vista.overlay` para esvaziar a camada.
- `bim.ghost`, `bim.hidden` e `bim.visible` são estilos compartilhados.
  Especialize-os para fazer uma variação local.

## Como prever o resultado

1. O elemento precisa pertencer a `source` e ficar fora de `exclude`.
   Nenhum estilo recoloca um elemento excluído. Ao receber um arquivo,
   a vista filtra os produtos com representação gráfica e deixa de fora
   espaços e volumes de abertura. Uma consulta IFC pode, portanto,
   encontrar mais elementos do que a vista contém.
2. A vista combina `bim.styles.default` e `vista.overlay`. A última declaração
   aplicável vence **por propriedade**. Um overlay que só declara cor
   preserva a opacidade anterior.
3. `background` vale para a vista inteira e não atravessa `@`.
   `visible`, `opacity`, `color` e `material` valem por elemento.

No exemplo, as paredes ficam opacas e destacadas. Os demais elementos
mantêm opacidade 0.4. O fundo vem de `base`.

Use `elemento in vista` para conferir a inclusão. Consulte `vista.resolve()`
para o fundo e `vista.resolve(elemento)` para as declarações efetivas
sem o realce automático. Um overlay explícito vinculado a `bim.selection`
participa dessa resolução. Para investigar uma cor de seleção, confira
`elemento in bim.selection()`, `bim.selected` e `vista.overlay.resolve(elemento)`.

O realce da seleção é global. Edite `bim.selected` para ajustar a cor
ou a opacidade em todas as vistas. O realce tem prioridade sobre o
overlay e não revela elementos ocultos. Para aplicar uma cor persistente
aos elementos selecionados, capture `bim.selection()`, componha o estudo e
limpe a seleção com `bim.select()` para ver a cor. Para usar a cor e a
opacidade de um material de seleção próprio, remova as declarações
globais com `del bim.selected.color` e `del bim.selected.opacity`.

## Consultas e materiais

Use Python e IfcOpenShell para definir critérios de investigação a partir
de propriedades, relações, medidas ou cálculos entre modelos. A mesma
consulta pode definir o conteúdo, uma exclusão ou o alcance de um estilo.

Em `source`, `exclude` e `@`, passar `paredes()` fixa os elementos obtidos.
Passar `paredes` vincula a função sem argumentos. Após mudanças em memória,
`bim.update()` reavalia as consultas vinculadas e invalida a geometria.
Em `bim.update(modelo)`, só a invalidação geométrica fica limitada ao
arquivo. As consultas vivas de todo o interpretador participam do ciclo.

O alcance escolhe **quais elementos** recebem um estilo. Dentro deles,
`material` aceita um material de malha pygfx ou uma função que recebe
cada `IfcSurfaceStyle` ou `None` quando falta a referência. Assim, um
elemento pode ter acabamentos distintos. Se a função retornar `None`,
vale a aparência IFC original, sem voltar ao estilo anterior. A cor e
a opacidade declaradas continuam valendo sobre o material escolhido.

## Sessão

Para interação contínua, reutilize o interpretador, o modelo e a vista.
Na raiz do projeto, `poetry run rebimboca` inicia um console persistente.
`vista.show()` abre a janela e `vista.close()` a fecha. Alterar um estilo
atualiza as vistas abertas que dependem dele.

`bim.selection()` consulta a seleção compartilhada. `bim.select(*elementos)`
a substitui e `bim.select()` a limpa. Clique seleciona e Shift + clique
alterna um elemento. Em `source`, `exclude` e `@`, a referência direta
`bim.selection` acompanha cada clique. Usar `bim.selection()` fixa o
conjunto atual. Uma função que chama `bim.selection()` internamente
segue o ciclo normal de `bim.update()`.

Para obter uma imagem sem abrir a janela, use
`rgba = vista.render(size=(1200, 800))`. Ao verificar o resultado,
distinga a resolução das declarações, a imagem gerada e a janela interativa.
