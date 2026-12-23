---
name: code-comments
description: Use ao escrever ou revisar comentários e docstrings no
  repositório Rebimboca. Mantém a prosa do código em inglês, concisa e
  ligada à intenção.
---

# Comentários e docstrings no código

Escreva comentários e docstrings em inglês, como os identificadores.

## Princípios

- Explique intenção, invariantes e compromissos, não a próxima linha.
- Use uma ideia por comentário, em frase completa, com maiúscula e ponto.
- Prefira comentário acima do bloco que ele introduz. Use comentário na
  mesma linha apenas para diretivas curtas ou esclarecimento local.
- Quebre o texto para caber em 72 colunas. Mantenha o código em até 79.
- Use o vocabulário do projeto: view, source, exclude, style, overlay,
  restriction, cursor, presentation, viewport, host, geometry store e
  framing.
- Preserve o motivo histórico quando evita regressões. Remova comentários
  sobre conceitos ou código que já não existem.
- Não repita no comentário o que o código ou a docstring já dizem.

## Docstrings

- Comece docstrings de módulo com uma frase no imperativo que descreva o
  papel do módulo.
- Comece docstrings de função e método com um resumo no imperativo,
  terminado por ponto. Docstrings de propriedade descrevem o valor
  devolvido.
- Descreva a responsabilidade da classe. Pequenos contêineres de dados
  podem usar uma frase nominal concisa.
- Coloque detalhes num segundo parágrafo, após uma linha em branco,
  também quebrado em 72 colunas.
- Documente contratos e invariantes, não passos de implementação.
