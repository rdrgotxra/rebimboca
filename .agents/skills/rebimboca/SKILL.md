---
name: rebimboca
description: Use a Rebimboca em Python para abrir e explorar IFCs, controlar uma viewport, selecionar elementos, aplicar estilos e materiais, investigar a aparência ou renderizar imagens. Também se aplica a pedidos curtos durante uma sessão ativa.
---

# Interagir com a Rebimboca

## Escolha o ambiente pelo pedido

- **Continuar no console** — Reutilize o mesmo processo Python, arquivo IFC e
  vista. Um novo processo perde as referências e a seleção. Se houver várias
  vistas, identifique o alvo pelos nomes e pelo contexto. Pergunte se ainda
  houver ambiguidade. Comece com `session = bim.session` e `print(session)`.
  Consulte `session.views`, `session.models`, `session.styles` e
  `session.selections` pelo nome. Registre objetos reutilizáveis com
  `session.styles["Papel"] = bim.Style(...)`, por exemplo. Cada objeto
  registrado fica em memória até a remoção da entrada ou o fim do processo.
  Nomes repetidos ou dois nomes para o mesmo objeto geram erro. Reutilize
  a entrada existente quando apropriado. Remover uma entrada não desfaz
  vínculos nem fecha janelas.
  Consulte `session.anonymous` para recuperar vistas sem nome. Guarde a
  tupla apenas enquanto precisar dela. Use `session.users(regra)` para
  localizar uma restrição específica, mesmo dentro de uma composição.
- **Marimo** — Use `import rebimboca.marimo as bim`. Crie a vista em uma
  célula estável e exiba `vista.show()`. A célula que lê o slider deve
  substituir o overlay a partir de uma base fixa, sem acumular `vista.overlay`.
  Para compartilhar cliques entre vistas e alimentar células, passe o mesmo
  `bim.ActiveSelection(on_change=set_picked)` usando um setter de `mo.state`.
  Feche as vistas ao descartar os widgets.
- **Aplicação com canvas próprio** — Use `import rebimboca as bim` e guarde
  `painel = vista.present(canvas)`. Use `painel.view = outra` para trocar
  a vista e `painel.close()` ao descartar. O núcleo e o adaptador marimo
  não possuem `bim.session`. No núcleo, `show()` também não existe.
- **Abrir uma janela** — Na raiz do projeto, `poetry run rebimboca` inicia um
  console com `bim`, `session`, `View`, `Style`, `Selection`, `ActiveSelection` e os atalhos
  `models`, `views`, `styles` e `selections`. Nesse console, `styles` é o
  registro do usuário e `presets` contém os estilos da biblioteca.
  Mantenha o terminal aberto e envie
  os próximos comandos a ele. `vista.show()` abre ou reutiliza a janela.
  Em um script comum, a chamada pode bloquear até a janela fechar.
  `vista.close()` fecha todas as apresentações e conserva a definição da vista.
- **Gerar uma imagem** — `rgba = vista.render(size=(1200, 800))` devolve um
  array NumPy RGBA com enquadramento próprio. Não captura o enquadramento da
  janela nem grava um arquivo. Para um script avulso use `poetry run python`.

## Partir de um IFC no console

Se já houver uma sessão, aproveite os objetos existentes. Para começar do
zero, substitua o caminho pelo arquivo solicitado.

```python
import ifcopenshell as ifc
import rebimboca.console as bim

modelo = ifc.open("projeto.ifc")
bim.session.models["Arquitetura"] = modelo
vista = bim.session.views["Principal"] = bim.View(source=modelo)
vista.show()
```

O IfcOpenShell fornece as entidades. Use essas mesmas entidades nas vistas,
seleções e restrições. Ao receber um arquivo, a vista filtra produtos com
representação gráfica e exclui espaços e volumes de abertura. Uma consulta
ao arquivo pode encontrar mais elementos do que a vista contém.

## Distinguir seleção, estudo e representação de trabalho

Confira `vista.selection` antes de agir. Apenas o console compartilha
`bim.session.selection` por padrão. Nos demais ambientes cada vista cria um cursor.
Para grupos independentes, forneça a mesma `bim.ActiveSelection()` às vistas
interessadas com `selection=`. Use `vista.selection.select(*elementos)` para
alterar só esse cursor. Os exemplos globais abaixo usam o cursor padrão.

| Intenção | Operação | Efeito |
|---|---|---|
| Selecionar | `vista.selection.select(*elementos)` | Substitui a seleção desse cursor |
| Consultar ou limpar | `vista.selection()` ou `vista.selection.select()` | A primeira lê, a segunda limpa |
| Mudar a representação de trabalho | `vista.style = bim.Style(vista.style, background="ivory")` | Preserva as demais contribuições |
| Acrescentar um estudo | `vista.overlay = bim.Style(vista.overlay, regra)` | Mantém os estudos anteriores |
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
vista.overlay = bim.Style(anterior, regra)
```

Se o objetivo for ver a cor aplicada e a seleção puder ser desfeita, use
`vista.selection.select()`. Se o usuário quiser manter a seleção, explique o realce.
Para voltar ao estudo anterior, use `vista.overlay = anterior`. Isso recupera
a referência guardada, inclusive alterações posteriores no objeto compartilhado.

## Compor e editar sem efeitos inesperados

- A prioridade cresce de `bim.presets.default` para `vista.style` e depois
  `vista.overlay`. Cada camada aceita um estilo ou uma restrição. Em
  `bim.Style(a, b, opacity=0.5)`, a última fonte aplicável vence **por
  propriedade** e a declaração local tem prioridade sobre as fontes.
  `del estilo.opacity` remove só a declaração local.
- `regra = estilo @ grupo` vincula o estilo à seleção. A restrição é imutável.
  `regra.style is estilo` é verdadeiro. Editar `estilo` afeta todos os usos,
  inclusive outras vistas. Isso também vale para `bim.presets.ghost`, `bim.presets.hidden`,
  `bim.presets.visible` e os padrões globais.
- Para mudar apenas uma aplicação, substitua essa contribuição por
  `bim.Style(regra.style, color="red") @ regra.selection`. Recomponha o estudo
  com as demais contribuições na ordem desejada. Guarde as partes por nome
  se precisar removê-las ou editá-las separadamente.
- Em `bim.Style(a @ grupo, opacity=0.5)` a opacidade é geral. Em
  `bim.Style(a, opacity=0.5) @ grupo` ela se restringe ao grupo.
  Restrições sucessivas fazem interseção. `background` vale para a vista
  inteira e não atravessa `@`.

## Escolher quando atualizar

Em `source`, `exclude` e `@`, a forma de passar o alvo determina o vínculo.

| Alvo | Quando muda |
|---|---|
| `modelo.by_type("IfcWall")` ou `vista.selection()` | Conjunto fixado naquele momento |
| `vista.selection` | A cada alteração desse cursor |
| Função sem argumentos, como `lambda: modelo.by_type("IfcWall")` | Na criação e em `bim.update(vista)` |
| `grupo = bim.Selection(consulta)` | Compartilha o resultado entre usos. `grupo()` lê o conjunto atual |

Passe a função diretamente para um único uso. Uma função que lê
`vista.selection()` também espera pelo próximo ciclo de atualização.
Mantenha consultas sem efeitos colaterais. Selecionar ou iniciar outra
atualização durante uma atualização gera erro.

Alterações de estilos atualizam as vistas abertas automaticamente. Após
editar o IFC em memória, use `bim.update(vista_a, vista_b)` para atualizar
as vistas interessadas em um único ciclo. Use `bim.update(estudo)` para
consultas de um estudo avulso. No console, `bim.session.update()` inclui as
vistas da sessão e estilos e seleções registrados. `bim.session.update(modelo)`
limita a invalidação geométrica a esse arquivo. Nenhum relê o arquivo em disco.

## Investigar o resultado

1. Confira `elemento in vista`. Um estilo não recoloca elementos excluídos.
2. Consulte `vista.explain()` para o fundo e `vista.explain(elemento)` para
   investigar um elemento. Em `decisions`, a primeira contribuição de cada
   propriedade vence. Verifique `layer`, `path` e `style`. Antes de editar
   o estilo no console, consulte `bim.session.users(estilo)` para identificar
   outras vistas afetadas, inclusive anônimas e fechadas.
3. Confira `elemento in vista.selection()`. O realce automático fica fora de
   `resolve`. Uma regra explícita com `@ vista.selection` entra na resolução.
4. Confira os materiais. `material` aceita uma instância de material de malha
   pygfx ou uma função que recebe um `IfcSurfaceStyle` ou `None`. Se ela
   devolver `None`, vale a aparência IFC original, sem retomar o material
   anterior. `color` e `opacity` declaradas prevalecem sobre o material.
5. Informe o que verificou. Consultar declarações, inspecionar uma imagem
   renderizada e observar uma janela são verificações distintas.
