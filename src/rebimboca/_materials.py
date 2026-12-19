"""Translate IFC surface styles into view-local mesh materials."""

from inspect import signature

import pygfx as gfx

from ._ifc import appearance


# [Estudo] O material pode ser usado por várias vistas. Se precisamos
# [Estudo] habilitar o clique ou aplicar um efeito, criamos uma variante
# [Estudo] para preservar o original.
def _variant(base, color, opacity):
    if base.pick_write and color is None and opacity is None:
        return base
    # Shallow copies share uniforms. Reconstruct through public options
    # so picking or a local overlay cannot mutate another view.
    options = {}
    # [Estudo] Buscamos parâmetros públicos também nas classes
    # [Estudo] ancestrais. Uma subclasse que oculta argumentos
    # [Estudo] obrigatórios pode impedir essa reconstrução.
    for cls in type(base).__mro__:
        for name, parameter in signature(cls).parameters.items():
            if parameter.kind not in (
                parameter.KEYWORD_ONLY,
                parameter.POSITIONAL_OR_KEYWORD,
            ):
                continue
            if name == "alpha_config" and base.alpha_mode != "custom":
                continue
            if hasattr(base, name):
                options[name] = getattr(base, name)
        if cls is gfx.Material:
            break
    options["pick_write"] = True
    if color is not None:
        options.update(color=color, color_mode="uniform")
    if opacity is not None:
        options["opacity"] = opacity
    return type(base)(**options)


# [Estudo] Cada apresentação mantém seus materiais IFC. Já os resultados
# [Estudo] das funções do usuário valem somente durante uma atualização.
class Palette:
    """Reuse IFC materials and interpret user declarations per cycle."""

    def __init__(self):
        self._originals = {}

    # [Estudo] O resultado são dois mapas com a mesma chave, o par
    # [Estudo] elemento e superfície. Um contém triângulos e o outro,
    # [Estudo] materiais prontos para desenho.
    def resolve(self, view, shapes, active):
        """Return triangle parts and finishes for one presentation."""
        interpreted = {}
        cache = {}
        originals = {}
        variants = {}
        parts = {}
        finishes = {}
        for element, shape in shapes.items():
            if shape is None:
                continue
            # [Estudo] A intenção é resolvida uma vez por elemento. Só o
            # [Estudo] material pode depender de cada superfície
            # [Estudo] individual.
            props = view.resolve(element)
            color = props.get("color")
            opacity = props.get("opacity")
            if not props.get("visible", True) or opacity == 0:
                continue
            # [Estudo] O realce é transitório. A seleção muda o desenho
            # [Estudo] sem escrever nas declarações de Style.
            selected = element in active
            if selected:
                color, opacity = "#ff9d00", 1
            if color is not None:
                color = tuple(gfx.Color(color))

            declaration = None if selected else props.get("material")
            for surface, triangles in shape.items():
                base = _interpret(declaration, surface, interpreted)
                # [Estudo] Sem material gráfico declarado, a aparência
                # [Estudo] IFC fornece os valores que color e opacity
                # [Estudo] não substituíram.
                if base is None:
                    key = _appearance(surface, color, opacity, originals)
                    if key not in cache:
                        material = self._originals.get(key)
                        if material is None:
                            material = _make(*key)
                        cache[key] = material
                    material = cache[key]
                else:
                    key = base, color, opacity
                    # [Estudo] A mesma variante atende várias partes
                    # [Estudo] neste ciclo. No próximo ciclo o objeto
                    # [Estudo] fornecido pelo usuário pode ter mudado.
                    if key not in variants:
                        variants[key] = _variant(*key)
                    material = variants[key]
                part = element, surface
                parts[part] = triangles
                finishes[part] = material
        self._originals = cache
        return parts, finishes


# [Estudo] A chave de aparência é o par cor e opacidade. Superfícies
# [Estudo] diferentes com os mesmos valores podem usar o mesmo material.
def _appearance(surface, color, opacity, originals):
    if surface not in originals:
        originals[surface] = appearance(surface)
    original, alpha = originals[surface]
    return (
        original if color is None else color,
        alpha if opacity is None else opacity,
    )


# [Estudo] Uma função pode consultar dados externos. Usamos sua
# [Estudo] identidade para evitar chamadas repetidas na mesma
# [Estudo] superfície, inclusive para objetos sem hash.
def _interpret(declaration, surface, interpreted):
    if not callable(declaration):
        return declaration
    token = id(declaration), surface
    if token in interpreted:
        return interpreted[token]
    material = declaration(surface)
    if material is not None and not isinstance(
        material, gfx.MeshAbstractMaterial
    ):
        raise TypeError(
            "Expected interpreter to return a mesh material or None"
        )
    interpreted[token] = material
    return material


# [Estudo] A apresentação cria o material padrão com picking habilitado
# [Estudo] para poder identificar a face sob o ponteiro.
def _make(color, opacity):
    return gfx.MeshPhongMaterial(
        color=color,
        opacity=opacity,
        flat_shading=True,
        side="both",
        pick_write=True,
    )
