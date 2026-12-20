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

Sem `style=`, a vista usa `bim.styles.default`, com fundo cinza-azulado
claro e as aparências do IFC. Alterar o preset afeta todas as vistas
que o compartilham. Para personalizar só uma, use por exemplo
`vista.style = bim.Style(bim.styles.default, background="ivory")`. Um estilo
explícito substitui o padrão. Use `style=bim.Style()` para omiti-lo.

## Gramática

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")


def paredes():
    return modelo.by_type("IfcWall")


base = bim.Style(background="ivory", opacity=0.4)
destaque = bim.Style(base, opacity=1, color="tomato")
vista = bim.View(source=modelo, style=base, overlay=destaque @ paredes)
```

- Cada camada recebe um Style e preserva a referência. Use
  `bim.Style(base)` para editar uma variação vinculada e
  `bim.Style(a, b)` para compor fontes em ordem. As declarações locais
  vencem. `del destaque.opacity` volta a acompanhar a fonte.
- Só `@` restringe. Em `bim.Style(a @ paredes, opacity=0.5)` a opacidade
  é geral. Em `bim.Style(a, opacity=0.5) @ paredes` tudo fica restrito.
  Restrições sucessivas se intersectam. A leitura direta ignora fontes
  restritas. Use `resolve(elemento)` para considerar o alcance.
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
2. A vista percorre `style` e depois `overlay`. A última declaração
   aplicável vence **por propriedade**. Um overlay que só declara cor
   preserva a opacidade anterior.
3. `background` vale para a vista inteira e não atravessa `@`.
   `visible`, `opacity`, `color` e `material` valem por elemento.

No exemplo, as paredes ficam opacas e destacadas. Os demais elementos
mantêm opacidade 0.4. O fundo vem de `base`.

Para investigar um resultado, use `vista.resolve()` para a vista,
`vista.resolve(elemento)` para as propriedades do elemento e
`vista.explain(elemento)` para a inclusão e a origem de cada valor.
Na apresentação, o estilo global `bim.selected` intervém entre `style`
e `overlay` nos elementos selecionados. Suas declarações iniciais são
laranja e opacidade 1. Para usar a cor e a opacidade de um material
próprio, remova essas declarações com `del bim.selected.color` e
`del bim.selected.opacity`.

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
