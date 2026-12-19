"""Declare and resolve view-wide and per-element visual effects."""

from copy import copy
from weakref import WeakSet

from ._ifc import is_entity, is_model, products

# [Estudo] Uma sentinela distingue um argumento omitido de um valor
# [Estudo] explícito. A mesma distinção permite consultar a vista sem
# [Estudo] indicar um elemento.
_MISSING = object()


# [Estudo] A recursão abre coleções aninhadas. Entidades IFC também são
# [Estudo] iteráveis, mas aqui cada entidade precisa permanecer inteira.
def _elements(selection, active):
    """Yield individual elements from nested selections."""
    if selection is None:
        return
    if isinstance(selection, Style):
        raise TypeError("selection expects elements, not Styles")
    if (
        is_model(selection)
        or is_entity(selection)
        or isinstance(selection, (str, bytes))
    ):
        yield selection
        return
    try:
        items = iter(selection)
    except TypeError:
        yield selection
        return

    # Only ancestors form cycles. Siblings may reuse a collection.
    # [Estudo] O conjunto active registra o caminho atual. Retirar a
    # [Estudo] chave ao sair permite repetir uma lista em outro ramo da
    # [Estudo] seleção.
    key = id(selection)
    if key in active:
        raise ValueError("cyclic selection")
    active.add(key)
    for item in items:
        yield from _elements(item, active)
    active.remove(key)


# [Estudo] A seleção vira um instantâneo. Alterar depois a lista
# [Estudo] original não muda o alcance de um Style já criado.
def element_set(selection):
    """Freeze the union of elements and nested selections."""
    return frozenset(
        item
        for element in _elements(selection, set())
        for item in (products(element) if is_model(element) else (element,))
    )


# [Estudo] Um descritor pertence à classe. Ler, atribuir ou apagar
# [Estudo] paper.opacity chama o método correspondente deste objeto, que
# [Estudo] guarda os valores no próprio paper.
class Setting:
    """Read effective values and manage local declarations."""

    def __init__(self, *types, validate=None, domain="element"):
        if domain not in ("element", "view"):
            raise ValueError("Expected domain 'element' or 'view'")
        self.types = types
        self.domain = domain
        self.validate = validate

    # [Estudo] O Python informa o nome usado no corpo da classe. Assim o
    # [Estudo] mesmo descritor serve para propriedades diferentes.
    def __set_name__(self, owner, name):
        self.name = name

    # [Estudo] Style.opacity devolve o descritor. paper.opacity consulta
    # [Estudo] a primeira declaração encontrada na cadeia de
    # [Estudo] especializações.
    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        # Specializations never widen their source's scope.
        if self.domain == "view" and instance.scope is not None:
            return None
        owner = instance._owner(self.name)
        if owner is not None:
            return owner._declared[self.name]
        return None

    # [Estudo] A validação antecede a escrita. Uma falha ao redesenhar
    # [Estudo] ocorre depois da escrita e preserva a declaração válida.
    def __set__(self, instance, value):
        if not isinstance(value, self.types):
            expected = " or ".join(t.__name__ for t in self.types)
            raise TypeError(f"{self.name} expects {expected}")
        if self.validate is not None:
            self.validate(value)
        if self.domain == "view" and instance.scope is not None:
            raise ValueError(
                f"{self.name} cannot be declared on a restricted Style"
            )
        previous = instance._declared.get(self.name, _MISSING)
        instance._declared[self.name] = value
        # A reassigned interpreter may read an edited external palette.
        if callable(value) or previous is _MISSING or previous != value:
            instance._notify()

    # [Estudo] Apagar o valor local pode revelar novamente o valor da
    # [Estudo] fonte.
    def __delete__(self, instance):
        if self.name in instance._declared:
            del instance._declared[self.name]
            instance._notify()


# [Estudo] Os validadores complementam a verificação de tipo. Importar
# [Estudo] pygfx aqui evita carregar a biblioteca gráfica ao usar apenas
# [Estudo] visible.
def _validate_color(value):
    from pygfx import Color

    if not isinstance(value, (str, tuple, Color)):
        raise TypeError("Expected a color string, tuple or Color")
    Color(value)


# [Estudo] Em Python bool é subclasse de int. Aceitar True como
# [Estudo] opacidade poderia esconder um engano na chamada.
def _validate_opacity(value):
    if isinstance(value, bool):
        raise TypeError("opacity expects int or float, excluding bool")
    if not 0 <= value <= 1:
        raise ValueError("opacity must be between 0 and 1")


# [Estudo] Uma função depende da superfície que receberá. Só poderemos
# [Estudo] conferir o resultado na apresentação.
def _validate_material(value):
    if callable(value):
        return
    from pygfx import MeshAbstractMaterial

    if not isinstance(value, MeshAbstractMaterial):
        raise TypeError("Expected a mesh material or surface interpreter")


# [Estudo] Um Style descreve intenções reutilizáveis. O domínio do
# [Estudo] Setting indica se a propriedade vale para a vista ou para
# [Estudo] elementos.
class Style:
    """Declare visual settings or specialize one live style."""

    __slots__ = ("_declared", "_observers", "_scope", "_source")

    visible = Setting(bool)
    opacity = Setting(int, float, validate=_validate_opacity)
    color = Setting(object, validate=_validate_color)
    background = Setting(object, validate=_validate_color, domain="view")
    material = Setting(object, validate=_validate_material)

    def __init__(
        self,
        *,
        visible=_MISSING,
        opacity=_MISSING,
        color=_MISSING,
        background=_MISSING,
        material=_MISSING,
    ):
        self._declared = {}
        self._source = None
        self._scope = None
        # [Estudo] As referências fracas permitem que uma vista seja
        # [Estudo] recolhida mesmo quando o Style continua vivo.
        self._observers = WeakSet()
        if visible is not _MISSING:
            self.visible = visible
        if opacity is not _MISSING:
            self.opacity = opacity
        if color is not _MISSING:
            self.color = color
        if background is not _MISSING:
            self.background = background
        if material is not _MISSING:
            self.material = material

    # [Estudo] A ordem de busca de classes permite descobrir novos
    # [Estudo] Settings de subclasses sem duplicar propriedades
    # [Estudo] redefinidas.
    @classmethod
    def _settings(cls):
        """Yield local and inherited settings, respecting overrides."""
        for base in cls.__mro__:
            if base is object:
                break
            for name, value in vars(base).items():
                if isinstance(value, Setting) and getattr(cls, name) is value:
                    yield name, value

    # [Estudo] A representação no console mostra valores efetivos. A
    # [Estudo] propriedade declared permite inspecionar só o que foi
    # [Estudo] escrito localmente.
    def __repr__(self):
        """Summarize the effective values and the element scope."""
        values = []
        for name, _ in self._settings():
            value = getattr(self, name)
            if value is not None:
                values.append(f"{name}={value!r}")
        text = f"{type(self).__name__}({', '.join(values)})"
        if self._scope is not None:
            count = len(self._scope)
            noun = "element" if count == 1 else "elements"
            text += f" @ {count} {noun}"
        return text

    @property
    def declared(self):
        """A copy of the local declarations on this style."""
        return dict(self._declared)

    @property
    def source(self):
        """The live style this one specializes, or None."""
        return self._source

    @property
    def scope(self):
        """The frozen element selection, or None."""
        return self._scope

    # [Estudo] paper(opacity=0.5) cria uma especialização ligada ao
    # [Estudo] original. A cópia preserva o tipo, mas recebe declarações
    # [Estudo] e observadores próprios.
    def __call__(self, **settings):
        """Specialize this live style without widening its scope."""
        # Preserve subclass state and scope without replaying defaults.
        specialized = copy(self)
        if specialized is self or type(specialized) is not type(self):
            raise TypeError("Expected a new instance of the same Style type")
        specialized._declared = {}
        specialized._observers = WeakSet()
        specialized._source = self
        for name, value in settings.items():
            if not isinstance(getattr(type(self), name, None), Setting):
                raise TypeError(f"Unknown setting: {name!r}")
            setattr(specialized, name, value)
        return specialized

    # [Estudo] O operador @ cria uma especialização com alcance
    # [Estudo] limitado. A interseção impede que uma nova restrição
    # [Estudo] recupere elementos já removidos.
    def __matmul__(self, selection):
        """Restrict this style to a frozen selection of elements."""
        scope = element_set(selection)
        if self._scope is not None:
            scope = self._scope & scope
        scoped = self()
        scoped._scope = scope
        return scoped

    # [Estudo] O gerador começa pelo próprio Style e sobe uma fonte por
    # [Estudo] vez. A busca pode parar assim que encontrar a declaração.
    def _lineage(self):
        """Yield this style followed by its successive sources."""
        node = self
        while node is not None:
            yield node
            node = node._source

    # [Estudo] A leitura e a explicação usam a mesma regra para
    # [Estudo] localizar quem declarou uma propriedade.
    def _owner(self, name):
        for node in self._lineage():
            if name in node._declared:
                return node
        return None

    # [Estudo] Uma edição no shell deve mostrar diretamente a exceção
    # [Estudo] quando só uma vista falhar.
    def _notify(self):
        refresh_views(self._observers, group_single=False)

    # [Estudo] Um Style fora do alcance contribui com um dicionário
    # [Estudo] vazio. False e zero são contribuições válidas e precisam
    # [Estudo] chegar à View.
    def resolve(self, element=_MISSING):
        """Resolve view-wide declarations, or those for one element."""
        domain = "view" if element is _MISSING else "element"
        if (
            domain == "element"
            and self._scope is not None
            and element not in self._scope
        ):
            return {}
        result = {}
        for name, setting in self._settings():
            if setting.domain != domain:
                continue
            value = getattr(self, name)
            if value is not None:
                result[name] = value
        return result


# [Estudo] A tupla congela os destinatários durante a atualização. Mesmo
# [Estudo] que uma apresentação falhe, as demais ainda recebem a
# [Estudo] mudança.
def refresh_views(views, *, group_single=True):
    """Try every view before reporting presentation errors."""
    errors = []
    for view in tuple(views):
        try:
            view._refresh()
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if len(errors) == 1 and not group_single:
        raise errors[0]
    if errors:
        raise ExceptionGroup("View updates failed", errors)
