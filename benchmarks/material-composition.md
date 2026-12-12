# Experimentos de composição material

O [probe Python](material_composition.py) mede pixels de bitmaps
offscreen, verifica a identidade dos recursos nativos e constrói um
modelo IFC pequeno em memória. Os valores observados estão no
[JSON de resultados](material-composition.json). A execução usou
Python 3.15.2, pygfx 0.18.0 e wgpu 0.33.0, com Vulkan sobre
**llvmpipe**. Os testes medem correção dos casos construídos e
quantidade de objetos. Tempo de quadro, VRAM e apresentação em janela
ficam fora do protocolo.

Execute os comandos abaixo na raiz do repositório.

```sh
poetry run python -m benchmarks.material_composition
poetry run python -m examples.ifc_material_mapping
poetry run python -m examples.ifc_material_mapping arquivo.ifc
```

## Cor, textura e opacidade

A configuração usa dois triângulos coplanares, uma câmera ortográfica
e iluminação fixa. A cor base é `#40ffff`. O buffer de cor usa
`[1, 0.25, 0.125, 1]` em todas as entradas. Nos modos que consultam
vértices, há quatro entradas. No modo por face, há duas. A coluna
exibe o pixel em RGBA8, com opacidade 255 omitida.

| Material | `uniform` | `auto` | `vertex` | `face` |
| --- | --- | --- | --- | --- |
| MeshBasicMaterial | 64, 255, 255 | 64, 137, 99 | 255, 137, 99 | 255, 137, 99 |
| MeshPhongMaterial | 131, 255, 255 | 131, 178, 151 | 255, 178, 151 | 255, 178, 151 |
| MeshStandardMaterial | 71, 255, 255 | 71, 145, 107 | 255, 145, 107 | 255, 145, 107 |
| MeshNormalMaterial | 187, 187, 255 | 187, 187, 255 | 187, 187, 255 | 187, 187, 255 |

Nas três primeiras famílias, `auto` combinou a cor do material com
a cor de geometria. `vertex` e `face` substituíram a cor do
material. A iluminação de Phong e Standard continuou ativa. O
`MeshNormalMaterial` apresentou a mesma cor de normal nos quatro
casos. A interpretação de cor depende do shader.

Em `MeshBasicMaterial`, uma textura de 1 × 1 pixel com RGB
`[32, 32, 224]` apareceu com a mesma cor em `auto`, usando cor
base branca. Acrescentar vértices vermelhos em `auto` produziu
`[32, 0, 0]`. Em `vertex` explícito, o mapa deixou de contribuir e o pixel foi
`[255, 0, 0]`. Com
textura, fundo preto e mistura alpha ativa, trocar `opacity=1`
por `opacity=0.5` mudou o pixel de `[32, 32, 224]` para
`[20, 20, 164]`, mantendo o alpha final do bitmap em 255. O pixel
final representa a composição sobre o fundo. Esses casos não
determinam a ordenação de transparências sobrepostas ou a composição
de mapas dos outros shaders.

## Material nativo e fábrica de construtores

Em `MeshStandardMaterial`, `copy.copy()` compartilhou o buffer dos
uniforms. Alterar a opacidade da cópia para 0,25 alterou o original.
`copy.deepcopy()` levantou `TypeError` no material testado. A
reconstrução a partir dos atributos lidos do objeto exigiria conhecer
o contrato de cada construtor e de seus recursos anexos.

O experimento usou uma função parcial com os argumentos declarados:

```python
from functools import partial

import pygfx as gfx

concrete = partial(
    gfx.MeshStandardMaterial,
    color="white",
    roughness=0.9,
    metalness=0.6,
)

original = concrete()
red = concrete(color="red")
translucent = concrete(opacity=0.5)
```

Cada chamada produziu uniforms independentes. Rugosidade, metalness e
modo de mistura vieram dos argumentos guardados. A textura passada à
fábrica continuou sendo a mesma instância em todos os materiais e
cada material recebeu seu próprio `TextureMap`. Mutar cor e
opacidade de um derivado preservou as propriedades do original.
Editar `partial.keywords["roughness"]` afetou a próxima criação e
preservou os materiais já criados. A mudança de uma definição,
portanto, exigiria uma política adicional se o objetivo fosse tornar
derivados existentes reativos.

Para 1.000 pedidos alternando duas cores na mesma definição, a
construção direta produziu 1.000 instâncias. Um dicionário local por
variante produziu duas instâncias. A comparação visual usou um
subconjunto de duas faces opacas com iluminação desativada. Dois
meshes com materiais separados e um mesh com cores por face
produziram bitmaps idênticos. A geometria colorida compartilhou
posições e índices com a base e acrescentou um buffer RGBA por face.

Uma estratégia por entidade pode usar um material por variante quando
shader, textura ou opacidade exigirem grupos separados. Dentro de
cada grupo, cores de face podem representar regiões de cor distinta
quando o shader preservar o comportamento desejado. Cores por
vértice interpolam e podem exigir duplicação de vértices onde faces
adjacentes pedem valores diferentes. A simulação de duas faces
confirma a equivalência apenas no caso Basic opaco. A chave do
dicionário teria de incluir a identidade da definição e todos os
overrides relevantes quando abrangesse definições diferentes. O
experimento mantém essa reutilização no escopo de uma única definição.

Uma cena derivada também foi comparada antes da atribuição, após
sobrescrever seu material e após `del child.material[base]`.
A exclusão restaurou o bitmap e a identidade do material herdado.
Mudar a cor desse material compartilhado e chamar `show()` alterou
o próximo quadro, preservando a atual semântica de mutabilidade
nativa. Uma abstração pública precisaria justificar o custo de
expressar políticas de criação, compartilhamento e invalidação que
uma função parcial e um dicionário local ainda conseguem explorar.

## Mapeamento IFC para representação gráfica

O IFC sintético associa dois constituintes construtivos, `Concrete`
e `Glass`, ao mesmo `IfcWall`. As consultas com
`ifcopenshell.util.element.get_elements_by_material()` devolvem a
parede inteira para os dois materiais. A tessellation, por outro
lado, preserva um item e um estilo visual distinto por triângulo.
`Concreto` e `Vidro` podem, portanto, receber materiais gráficos
diferentes via `IfcSurfaceStyle`. Os resultados incluem os IDs dos
itens e estilos por face. A existência de um `IfcMaterial` no
elemento, isoladamente, não identifica faces exatas. O estilo
`Reserva` também existe no IFC, porém está ausente da tabela de
aparências usadas pelo importador neste modelo.

O [exemplo executável](../examples/ifc_material_mapping.py) demonstra
três caminhos, todos com entidades IFC nativas como chaves:

| Caminho | Regra de trabalho | Consequência |
| --- | --- | --- |
| Explícito | O usuário identifica um `IfcSurfaceStyle` e escreve `style.material[entity] = concrete` | Identidade e precedência legíveis, atribuições vinculadas à fonte |
| Por nome | Uma função externa seleciona os nomes exatos que o script declara | Aliases reaproveitáveis, com ambiguidade tratada pelo chamador |
| Classificação | Um dicionário de nomes → categorias é combinado com outro de categorias → materiais gráficos | A mesma classificação serve a paletas distintas, com duas tabelas para manter |

A função de seleção visita a tabela de estilos importada e resolve
seus STEP ids no próprio arquivo. Ela não percorre os triângulos
para buscar nomes. O inventário pode também listar estilos IFC
declarados e ausentes da tabela importada. Havendo várias entidades
com o mesmo nome, a seleção por nome retorna todas naquela fonte.
O mapeamento explícito permite distinguir cada uma. Cenas com vários
arquivos devem fazer a consulta separadamente para cada fonte,
pois o STEP id é local.

Um material da interpretação visual só precisa ser declarado para
os estilos reconhecidos. As demais faces preservam sua aparência
importada. Faces sem estilo usam o padrão da viewport. Uma
sobrescrita de fonte inteira pode definir uma base uniforme quando a
intenção for substituir toda a aparência. Se colocada numa camada
ancestral ou escrita antes das atribuições específicas da mesma
camada, ela permite que overrides de estilo posteriores prevaleçam.
O exemplo materializa as atribuições classificadas num `bim.Style`
e demonstra a prevalência de uma declaração explícita local.

Prepare o modelo mínimo no shell e abra as cenas para observar as
três interpretações.

```python
from examples.ifc_material_mapping import demo_model, make_studies

source = demo_model()
original, explicit, by_name, classified = make_studies(source)
original.show()
explicit.show()
by_name.show()
classified.show()
```

A cena original mostra dois estilos numa mesma parede. As cenas
explícita e por nome trocam o estilo de concreto. A classificação
troca os dois estilos, com um override local branco sobre o
concreto. O código continua uma experiência externa ao núcleo.
Aliases, classificação, cor e opacidade compostas, e a eventual
definição pública de material permanecem para revisão do autor.
