"""Declare and resolve view-wide and per-element visual effects."""

from copy import copy
from functools import cache
from weakref import WeakSet

from . import _validate
from ._selection import Selection

# [Estudo] Uma sentinela distingue um argumento omitido de um valor
# [Estudo] explícito. A mesma distinção permite consultar a vista sem
# [Estudo] indicar um elemento.
_MISSING = object()


# [Estudo] Um descritor pertence à classe. Ler, atribuir ou apagar
# [Estudo] paper.opacity chama o método correspondente deste objeto, que
# [Estudo] guarda os valores no próprio paper.
class Setting:
    """Read effective values and manage local declarations."""

    def __init__(self, rule):
        self.rule = rule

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
        owner = instance._owner(self.name)
        if owner is not None:
            return owner._declared[self.name]
        return None

    # [Estudo] A validação antecede a escrita. Uma falha ao redesenhar
    # [Estudo] ocorre depois da escrita e preserva a declaração válida.
    def __set__(self, instance, value):
        # [Estudo] Um tipo simples pede apenas isinstance. Uma função
        # [Estudo] verifica o contrato inteiro sem converter o valor.
        if isinstance(self.rule, type):
            if not isinstance(value, self.rule):
                raise TypeError(f"{self.name} expects {self.rule.__name__}")
        else:
            self.rule(value)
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


class ElementSetting(Setting):
    """Contribute to each element within the style's scope."""


# [Estudo] Um recorte por elementos não tem fundo próprio. Apenas
# [Estudo] este descritor precisa restringir a leitura e a escrita.
class ViewSetting(Setting):
    """Contribute to the whole view from unrestricted styles only."""

    def __get__(self, instance, owner=None):
        if instance is not None and instance.scope is not None:
            return None
        return super().__get__(instance, owner)

    def __set__(self, instance, value):
        if instance.scope is not None:
            raise ValueError(
                f"{self.name} cannot be declared on a restricted Style"
            )
        super().__set__(instance, value)


# [Estudo] Um Style descreve intenções reutilizáveis. O domínio do
# [Estudo] Setting indica se a propriedade vale para a vista ou para
# [Estudo] elementos.
class Style:
    """Declare visual settings or specialize one live style."""

    __slots__ = ("_declared", "_observers", "_scope", "_source")

    visible = ElementSetting(bool)
    opacity = ElementSetting(_validate.opacity)
    color = ElementSetting(_validate.color)
    background = ViewSetting(_validate.color)
    material = ElementSetting(_validate.material)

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
    # [Estudo] Descobrimos os nomes uma vez e separamos por domínio.
    # [Estudo] Guardamos tuplas reutilizáveis, sem congelar os valores.
    @classmethod
    @cache
    def _settings(cls):
        """Group setting names by domain in declaration order."""
        groups = {Setting: [], ElementSetting: [], ViewSetting: []}
        for base in cls.__mro__:
            if base is object:
                break
            for name, value in vars(base).items():
                if isinstance(value, Setting) and getattr(cls, name) is value:
                    groups[Setting].append(name)
                    if isinstance(value, ViewSetting):
                        groups[ViewSetting].append(name)
                    else:
                        groups[ElementSetting].append(name)
        return {domain: tuple(names) for domain, names in groups.items()}

    # [Estudo] A representação no console mostra valores efetivos. A
    # [Estudo] propriedade declared permite inspecionar só o que foi
    # [Estudo] escrito localmente.
    def __repr__(self):
        """Summarize the effective values and the element scope."""
        values = []
        for name in self._settings()[Setting]:
            value = getattr(self, name)
            if value is not None:
                values.append(f"{name}={value!r}")
        text = f"{type(self).__name__}({', '.join(values)})"
        if self._scope is not None:
            count = len(self.scope)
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
        """The current frozen selection, or None when unrestricted."""
        return None if self._scope is None else self._scope.elements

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
        """Restrict this style to elements, files or a query."""
        scoped = self()
        scoped._scope = Selection(selection, self._scope)
        return scoped

    # [Estudo] O gerador começa pelo próprio Style e sobe uma fonte por
    # [Estudo] vez. A busca pode parar assim que encontrar a declaração.
    def _iter_sources(self):
        """Yield this style followed by its successive sources."""
        style = self
        while style is not None:
            yield style
            style = style._source

    # [Estudo] A leitura e a explicação usam a mesma regra para
    # [Estudo] localizar quem declarou uma propriedade.
    def _owner(self, name):
        for style in self._iter_sources():
            if name in style._declared:
                return style
        return None

    # [Estudo] Uma edição no shell deve mostrar diretamente a exceção
    # [Estudo] quando só uma vista falhar.
    def _notify(self):
        refresh_views(self._observers)

    # [Estudo] Um Style fora do alcance contribui com um dicionário
    # [Estudo] vazio. False e zero são contribuições válidas e precisam
    # [Estudo] chegar à View.
    def resolve(self, element=_MISSING):
        """Resolve view-wide declarations, or those for one element."""
        domain = ViewSetting if element is _MISSING else ElementSetting
        if (
            domain is ElementSetting
            and self._scope is not None
            and element not in self._scope.elements
        ):
            return {}
        result = {}
        for name in self._settings()[domain]:
            value = getattr(self, name)
            if value is not None:
                result[name] = value
        return result


# [Estudo] A tupla congela os destinatários durante a atualização. Mesmo
# [Estudo] que uma apresentação falhe, as demais ainda recebem a
# [Estudo] mudança.
def refresh_views(views):
    """Try every view before reporting presentation errors."""
    errors = []
    for view in tuple(views):
        try:
            view._refresh()
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise ExceptionGroup("View updates failed", errors)
