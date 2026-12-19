"""Select IFC products and tessellate them in world coordinates."""

import sys


# [Estudo] O importador devolve um mapa de superfície para posições e
# [Estudo] índices. A chave None reúne faces sem estilo de superfície
# [Estudo] identificado.
def _parts(model, geometry, positions, indices):
    import numpy as np

    # Indices into materials are local to this triangulation.
    surfaces = []
    for style in geometry.materials:
        key = style.instance_id()
        surface = model.by_id(key) if key > 0 else None
        if surface is not None and not surface.is_a("IfcSurfaceStyle"):
            surface = None
        surfaces.append(surface)
    # [Estudo] Cada triângulo guarda um índice local. Primeiro
    # [Estudo] traduzimos esses índices para entidades do próprio
    # [Estudo] arquivo.
    ids = np.asarray(geometry.material_ids)
    if not ids.size:
        return {None: (positions, indices)}
    groups = {}
    for i in np.unique(ids):
        surface = surfaces[i] if 0 <= i < len(surfaces) else None
        groups.setdefault(surface, []).append(i)
    # [Estudo] Com uma superfície, os arrays já estão prontos. Com
    # [Estudo] várias, cada parte precisa de índices válidos para seus
    # [Estudo] próprios vértices.
    if len(groups) == 1:
        parts = {next(iter(groups)): (positions, indices)}
    else:
        parts = {}
        for surface, slots in groups.items():
            faces = indices[np.isin(ids, slots)]
            # [Estudo] unique devolve os vértices utilizados e o caminho
            # [Estudo] inverso. O inverso permite renumerar as faces sem
            # [Estudo] alterar os triângulos.
            used, local = np.unique(faces.ravel(), return_inverse=True)
            parts[surface] = (
                positions[used],
                local.reshape(-1, 3).astype(np.uint32),
            )
    return parts


# [Estudo] O IFC expressa transparência e o pygfx usa opacidade. A
# [Estudo] subtração inverte a escala. O cinza é a escolha padrão da
# [Estudo] apresentação.
def appearance(surface):
    """Read IFC shading color and convert transparency to opacity."""
    if surface is not None:
        for style in surface.Styles:
            if style.is_a("IfcSurfaceStyleShading"):
                c = style.SurfaceColour
                alpha = 1 - (getattr(style, "Transparency", None) or 0)
                return (c.Red, c.Green, c.Blue), alpha
    return "#c1c9d2", 1.0


# [Estudo] Consultar sys.modules permite reconhecer objetos de uma
# [Estudo] biblioteca que o usuário já carregou, sem importá-la em
# [Estudo] seleções comuns.
def is_model(value):
    """Recognize an open file without importing IfcOpenShell."""
    ifc = sys.modules.get("ifcopenshell")
    return isinstance(value, getattr(ifc, "file", ()))


def is_entity(value):
    """Recognize an IFC entity without iterating over its attributes."""
    ifc = sys.modules.get("ifcopenshell")
    return isinstance(value, getattr(ifc, "entity_instance", ()))


# [Estudo] Aqui definimos quais produtos entram ao receber um arquivo
# [Estudo] inteiro. Uma seleção explícita pode ter outros elementos.
def products(model):
    """Yield surface candidates except spaces and opening volumes."""
    for product in model.by_type("IfcProduct"):
        if product.is_a("IfcSpace") or product.is_a("IfcOpeningElement"):
            continue
        shape = product.Representation
        if shape is None:
            continue
        # Grids and annotations may also carry a three-dimensional body.
        if any(
            rep.RepresentationType not in ("GeometricCurveSet", "Annotation2D")
            for rep in shape.Representations or ()
        ):
            yield product


# [Estudo] O identificador numérico vale dentro de um arquivo. Separar
# [Estudo] os pedidos por arquivo evita confundir entidades com o mesmo
# [Estudo] número.
def triangulate(elements):
    """Map products to surface parts with vertices in metres."""
    # STEP identifiers are unique only within their own file.
    groups = {}
    for element in elements:
        if not is_entity(element) or not element.is_a("IfcProduct"):
            continue
        # IfcOpenShell 0.9 workers may stall reading a null GlobalId.
        shape = element.Representation
        if element.GlobalId and shape is not None and shape.Representations:
            groups.setdefault(element.file, {})[element.id()] = element
    if not groups:
        return {}

    import numpy as np
    from ifcopenshell import geom

    # [Estudo] A transformação para coordenadas mundiais é feita pelo
    # [Estudo] importador. Isso permite reunir vários produtos na mesma
    # [Estudo] malha.
    settings = geom.settings()
    settings.set("use-world-coords", True)
    # Keep sharp edges when the renderer derives normals from vertices.
    settings.set("weld-vertices", False)
    meshes = {}
    for model, selected in groups.items():
        shapes = geom.iterator(
            settings, model, num_threads=2, include=list(selected.values())
        )
        for shape in shapes:
            geometry = shape.geometry
            # [Estudo] frombuffer interpreta os bytes do iterador. A
            # [Estudo] conversão de tipo abaixo gera arrays
            # [Estudo] independentes que sobrevivem ao avanço do
            # [Estudo] iterador.
            faces = np.frombuffer(geometry.faces_buffer, np.int32)
            if not faces.size:
                continue
            vertices = np.frombuffer(geometry.verts_buffer, np.float64)
            meshes[selected[shape.id]] = _parts(
                model,
                geometry,
                vertices.reshape(-1, 3).astype(np.float32),
                faces.reshape(-1, 3).astype(np.uint32),
            )
    return meshes
