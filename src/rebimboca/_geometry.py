"""Share CPU triangles across views of the same open IFC file."""

from weakref import WeakValueDictionary

from . import _ifc

# [Estudo] Cada arquivo aberto serve de chave. O registro tem valores
# [Estudo] fracos, de modo que só as vistas interessadas mantêm o acervo
# [Estudo] vivo.
_stores = WeakValueDictionary()


# [Estudo] Este objeto pertence ao arquivo e pode servir a várias
# [Estudo] vistas. Ele guarda arrays de CPU, independentes de uma
# [Estudo] janela.
class _Store:
    """Keep one file's requested shapes, including negative results."""

    def __init__(self):
        self.shapes = {}

    # [Estudo] Calculamos a diferença antes de triangular. Guardar None
    # [Estudo] para pedidos sem resultado evita repetir trabalho até a
    # [Estudo] próxima invalidação.
    def prepare(self, elements):
        missing = elements - self.shapes.keys()
        if missing:
            shapes = _ifc.triangulate(missing)
            self.shapes.update((e, shapes.get(e)) for e in missing)


# [Estudo] Limpar o mesmo dicionário torna a edição visível a todas as
# [Estudo] vistas ligadas ao arquivo. A reconstrução fica para a próxima
# [Estudo] apresentação.
def invalidate(models):
    """Clear selected stores or all live stores."""
    if models is None:
        models = tuple(_stores)
    for model in models:
        store = _stores.get(model)
        if store is not None:
            store.shapes.clear()


# [Estudo] Cada vista tem um índice próprio de elementos por arquivo.
# [Estudo] Dois índices podem apontar para o mesmo acervo de triângulos.
class Geometry:
    """Bind a source to shared stores without requesting triangles."""

    def __init__(self, source):
        groups = {}
        for element in source:
            if _ifc.is_entity(element):
                groups.setdefault(element.file, set()).add(element)

        self.files = {}
        for model, elements in groups.items():
            store = _stores.get(model)
            if store is None:
                store = _Store()
                _stores[model] = store
            self.files[model] = store, elements

    # [Estudo] O enquadramento depende dos arquivos que restam após
    # [Estudo] excluir elementos. Aqui basta examinar os vínculos, sem
    # [Estudo] pedir geometria.
    def only(self, models, exclude):
        """Check if the invalidation covers all included products."""
        return all(
            file in models or elements <= exclude
            for file, (_, elements) in self.files.items()
        )

    # [Estudo] A apresentação recebe um índice novo, mas os arrays
    # [Estudo] apontados por ele continuam compartilhados. A exclusão
    # [Estudo] acontece antes da triangulação.
    def shapes(self, exclude=frozenset()):
        """Request only missing elements in the current content."""
        result = {}
        for store, elements in self.files.values():
            included = elements - exclude
            store.prepare(included)
            result.update((e, store.shapes[e]) for e in included)
        return result
