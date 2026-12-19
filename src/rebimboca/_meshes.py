"""Reconcile visible world-space triangles with native pygfx meshes.

Each part owns a stable pair of position and triangle arrays. A batch
may follow the assigned material or the original surface and effects.
"""

from bisect import bisect_right

import numpy as np
import pygfx as gfx


# [Estudo] Cada parte começa a numerar vértices em zero. Ao juntar os
# [Estudo] arrays, deslocamos os índices pelo total de vértices já
# [Estudo] inseridos.
def _combine(members):
    """Pack triangles and record the exclusive face end per element."""
    positions = np.concatenate([points for points, _ in members.values()])
    count = sum(len(faces) for _, faces in members.values())
    indices = np.empty((count, 3), dtype=np.uint32)
    ends = []
    vertex = face = 0
    for points, faces in members.values():
        end = face + len(faces)
        np.add(faces, vertex, out=indices[face:end])
        # [Estudo] Cada limite aponta para a primeira face depois da
        # [Estudo] parte. A lista crescente permite localizar o dono de
        # [Estudo] um clique por busca binária.
        ends.append(end)
        vertex += len(points)
        face = end
    return gfx.Geometry(positions=positions, indices=indices), ends


# [Estudo] A chave decide quais partes podem compartilhar uma malha.
# [Estudo] Aqui superfícies distintas podem ficar juntas.
def by_material(part, material):
    """Combine all parts using the same graphical material."""
    return material


# [Estudo] Incluir a superfície mantém os lotes separados mesmo quando
# [Estudo] toda a vista recebe um único material.
def by_surface(part, material):
    """Keep source surfaces separate even under a uniform material."""
    return part[1], material


# [Estudo] A função key escolhe o agrupamento. O objeto mantém as malhas
# [Estudo] vivas e compara a apresentação nova com a anterior.
class Layout:
    """Pack elements of each visible appearance into one mesh."""

    def __init__(self, key):
        self.key = key
        self.group = gfx.Group()
        self._meshes = {}
        self._members = {}
        self._ranges = {}

    def update(self, shapes, materials):
        """Repack only when the parts or their triangles change."""
        batches = {}
        for part, material in materials.items():
            key = self.key(part, material)
            batches.setdefault(key, {})[part] = shapes[part]

        # The material determines which parts belong together. The
        # parts alone identify a batch across changes of material.
        # [Estudo] O conjunto congelado identifica o lote pelas partes
        # [Estudo] que o compõem. Uma troca de material pode preservar a
        # [Estudo] malha inteira.
        groups = {frozenset(parts): parts for parts in batches.values()}
        for key in self._meshes.keys() - groups.keys():
            mesh = self._meshes.pop(key)
            self.group.remove(mesh)
            del self._ranges[mesh]

        for key, members in groups.items():
            material = materials[next(iter(members))]
            mesh = self._meshes.get(key)
            if mesh is None:
                geometry, ends = _combine(members)
                mesh = gfx.Mesh(geometry, material)
                self._meshes[key] = mesh
                self.group.add(mesh)
            else:
                if mesh.material is not material:
                    mesh.material = material
                # [Estudo] A identidade dos pares de arrays indica se
                # [Estudo] chegaram novos triângulos. Comparar arrays
                # [Estudo] por igualdade examinaria os dados.
                previous = self._members[key]
                if all(previous[p] is shape for p, shape in members.items()):
                    continue
                mesh.geometry, ends = _combine(members)
            self._ranges[mesh] = tuple(members), ends
        self._members = groups

    # [Estudo] A face é local à malha. bisect_right encontra a parte
    # [Estudo] correspondente, inclusive quando a face começa exatamente
    # [Estudo] em uma fronteira.
    def pick(self, mesh, face_index):
        """Locate a triangle in its element's contiguous face range."""
        if mesh not in self._ranges:
            return None
        elements, ends = self._ranges[mesh]
        if 0 <= face_index < ends[-1]:
            return elements[bisect_right(ends, face_index)]
        return None

    # [Estudo] Desligar as malhas da cena e limpar os índices libera as
    # [Estudo] referências da apresentação.
    def clear(self):
        """Detach meshes and release their resources and face ranges."""
        self.group.clear()
        self._meshes.clear()
        self._members.clear()
        self._ranges.clear()
