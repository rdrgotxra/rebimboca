---
name: rebimboca
description: Use Rebimboca para abrir IFC, explorar elementos, mudar estilos ou materiais e renderizar vistas em Python. Use para operar a biblioteca, não para editar o arquivo IFC.
---

## Sessão interativa

Se houver um console ativo acessível, reutilize a vista e o modelo.
Caso contrário, abra `poetry run rebimboca` em um terminal persistente
na raiz do projeto. Envie os comandos ao mesmo processo. Use o arquivo
pedido pelo usuário e adapte os nomes às variáveis existentes.

```python
import ifcopenshell as ifc
import rebimboca as bim

modelo = ifc.open("projeto.ifc")
estilo = bim.Style(background="ivory")
vista = bim.View(source=modelo, style=estilo)
vista.show()
```

- Para mudar o fundo, altere `estilo.background`.
- Para destacar pilares, use `pilares = modelo.by_type("IfcColumn")`.
  Confira `len(pilares)` antes de aplicar
  `vista.overlay = bim.Style(color="red") @ pilares`.
- Atribuir um overlay substitui os anteriores. Para acumular, use
  `vista.overlay = (*vista.overlay, bim.ghost @ paredes)` com uma
  seleção já definida. Para limpar todos, use `del vista.overlay`.
- Consulte a seleção com `bim.selection()`. Feche com `vista.close()`.

## Consultas e materiais

Use `@ paredes()` para fixar o resultado de uma função ou `@ paredes`
para manter a consulta vinculada. Após editar o modelo em memória,
`bim.update(modelo)` limita a invalidação geométrica ao arquivo.
Todas as consultas vinculadas vivas no interpretador são reavaliadas.
Use `bim.update()` para invalidar a geometria de todos os modelos.

Use `bim.Style(material=material)` com um material de malha pygfx ou
uma função que receba uma superfície IFC ou `None`. Retornar `None`
recupera a aparência original.

## Sem janela

Para obter uma imagem, substitua `vista.show()` por
`rgba = vista.render(size=(1200, 800))`. Confira `rgba.shape`.
Informe se verificou a imagem fora da tela ou a janela interativa.
