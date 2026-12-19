"""Keep an architectural view independent of its presentation."""

from weakref import WeakSet

from ._geometry import Geometry, invalidate
from ._ifc import is_model
from ._selection import Selection, element_set, renew
from ._style import _MISSING, Style, refresh_views

# [Estudo] O registro fraco permite localizar vistas interessadas em uma
# [Estudo] edição IFC sem prolongar a vida dessas vistas.
_views = WeakSet()
_selection = frozenset()
_updating = False


# [Estudo] A seleção é compartilhada por todas as vistas deste
# [Estudo] interpretador. O frozenset impede alterações que escapariam à
# [Estudo] notificação.
def selection():
    """Return the current application selection."""
    return _selection


def select(*elements):
    """Replace the selection, or clear it with no arguments."""
    global _selection
    previous = _selection
    _selection = element_set(elements)
    # [Estudo] A diferença simétrica contém quem entrou e quem saiu. Só
    # [Estudo] esses elementos podem ter mudado de realce.
    changed = previous ^ _selection
    refresh_views(v for v in _views if not changed.isdisjoint(v.source))


# [Estudo] As consultas podem ler vários arquivos. Avaliamos todas
# [Estudo] uma vez e usamos os argumentos para limitar a invalidação.
def update(model=_MISSING, *others):
    """Refresh all queries and invalidate all or selected IFC files."""
    global _updating
    if _updating:
        raise RuntimeError("Cannot call update() during an update")
    models = None
    if model is not _MISSING:
        files = (model, *others)
        if not all(is_model(file) for file in files):
            raise TypeError("Expected open IFC files")
        models = set(files)

    _updating = True
    try:
        _update(models)
    finally:
        _updating = False


def _update(models):
    views = tuple(_views)
    changed = renew()
    invalid = (
        models
        if models is not None
        else {file for view in views for file in view._geometry.files}
    )
    for file in invalid:
        invalidate(file)

    affected = []
    for view in views:
        content = view._content
        if models is not None and not (
            content.source in changed
            or view._exclude in changed
            or not models.isdisjoint(view._geometry.files)
            or any(s._scope in changed for s in view.style + view.overlay)
        ):
            continue
        if view._viewport is not None and (
            view._geometry.only(invalid, view.exclude)
            or content.source in changed
        ):
            view._viewport.reset_framing()
        if content.source in changed:
            content.rebind()
        affected.append(view)
    refresh_views(affected)


# [Estudo] A ordem define a precedência. Uma tupla guarda essa ordem
# [Estudo] mesmo se o usuário modificar a lista original.
def style_sequence(value):
    """Capture a Style or an ordered iterable of Styles as a tuple."""
    if isinstance(value, Style):
        return (value,)
    if isinstance(value, (set, frozenset)):
        raise TypeError("Styles must be ordered")
    try:
        items = iter(value)
    except TypeError:
        raise TypeError("Expected a Style or an ordered iterable") from None
    styles = tuple(items)
    for style in styles:
        if not isinstance(style, Style):
            raise TypeError("Expected Style instances")
    return styles


# [Estudo] Assim como Setting, é um descritor. Aqui ele normaliza
# [Estudo] coleções da View e só avisa quando o valor normalizado mudou.
class Component:
    """Normalize a collection and notify its View when it changes."""

    def __init__(self, normalize):
        self.normalize = normalize

    def __set_name__(self, owner, name):
        self._name = f"_{name}"

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return getattr(instance, self._name)

    def __set__(self, instance, value):
        value = self.normalize(value)
        if getattr(instance, self._name, _MISSING) == value:
            return
        setattr(instance, self._name, value)
        instance._on_change(self)

    def __delete__(self, instance):
        self.__set__(instance, ())


# [Estudo] Duas fontes podem produzir os mesmos elementos hoje. Um
# [Estudo] arquivo acompanhará produtos novos após update, enquanto uma
# [Estudo] seleção explícita continuará fixa.
class _Content:
    """Bind one source definition to the geometry it currently needs."""

    def __init__(self, source):
        self.source = Selection(source)
        self.rebind()

    def rebind(self):
        self.geometry = Geometry(self.source.elements)


# [Estudo] A vista conserva a investigação mesmo fechada. A janela só
# [Estudo] existe enquanto houver uma apresentação ativa.
class View:
    """Compose content and representation for one presentation.

    Content (`source`/`exclude`) decides which elements belong to the
    view; representation (`style`/`overlay`) decides how they look and
    is applied in order, last declaration winning per property.
    """

    __slots__ = (
        "__weakref__",
        "_content",
        "_exclude",
        "_observed",
        "_overlay",
        "_style",
        "_viewport",
    )

    style = Component(style_sequence)
    overlay = Component(style_sequence)

    def __init__(self, *, source=(), exclude=(), style=(), overlay=()):
        self._viewport = None
        self._observed = set()
        self._content = _Content(source)
        self.exclude = exclude
        self.style = style
        self.overlay = overlay
        _views.add(self)

    # [Estudo] A propriedade expõe o conjunto de elementos e esconde a
    # [Estudo] distinção entre arquivos e elementos avulsos.
    @property
    def source(self):
        """The frozen union of explicit elements and file products."""
        return self._content.source.elements

    @source.setter
    def source(self, value):
        source = Selection(value)
        changed = source.elements != self.source
        self._content.source = source
        if changed:
            self._content.rebind()
            self._refresh()

    @source.deleter
    def source(self):
        self.source = ()

    @property
    def exclude(self):
        """Current elements excluded before applying styles."""
        return self._exclude.elements

    @exclude.setter
    def exclude(self, value):
        previous = getattr(self, "_exclude", None)
        self._exclude = Selection(value)
        if previous is not None and previous.elements != self.exclude:
            self._refresh()

    @exclude.deleter
    def exclude(self):
        self.exclude = ()

    # [Estudo] Este acesso interno entrega à apresentação o acervo
    # [Estudo] associado ao conteúdo atual, sem duplicar estado na
    # [Estudo] vista.
    @property
    def _geometry(self):
        return self._content.geometry

    def __repr__(self):
        """Summarize content, representation counts and open state."""
        return (
            f"View(source={len(self.source)}, "
            f"exclude={len(self.exclude)}, "
            f"style={len(self.style)}, overlay={len(self.overlay)}, "
            f"open={self._viewport is not None})"
        )

    # [Estudo] O operador in verifica pertencimento. Um elemento oculto
    # [Estudo] por um Style continua pertencendo à vista.
    def __contains__(self, element):
        """Return whether the element belongs to the view's content."""
        return element in self.source and element not in self.exclude

    # [Estudo] A exclusão é absoluta. Dentro do conteúdo, cada
    # [Estudo] contribuição sobrescreve somente as chaves que fornece. A
    # [Estudo] explicação registra a origem na mesma ordem.
    def _resolve(self, element, origins=None):
        if element is not _MISSING and element not in self:
            return {"visible": False}
        result = {}
        for layer, styles in (
            ("style", self.style),
            ("overlay", self.overlay),
        ):
            for index, style in enumerate(styles):
                values = style.resolve(element)
                result.update(values)
                if origins is not None:
                    for key in values:
                        origins[key] = (layer, index, style._owner(key))
        return result

    def resolve(self, element=_MISSING):
        """Resolve each property in sequence order, even when closed."""
        return self._resolve(element)

    # [Estudo] A posição na sequência e o Style que declarou o valor
    # [Estudo] podem ser diferentes quando há especializações.
    def explain(self, element):
        """Explain membership and winning declarations."""
        reason = "included"
        if element not in self.source:
            reason = "outside"
        elif element in self.exclude:
            reason = "excluded"
        origins = {}
        resolved = self._resolve(element, origins)
        return {"content": reason, "resolved": resolved, "origins": origins}

    # [Estudo] A importação tardia mantém consultas de conteúdo
    # [Estudo] independentes da inicialização do sistema gráfico.
    def render(self, size=(800, 600)):
        """Return a fitted RGBA image as a NumPy array."""
        from ._viewport import render

        return render(self, size)

    # [Estudo] Para observar mudanças, basta uma inscrição por Style,
    # [Estudo] mesmo quando ele ocupa várias posições na composição.
    def _dependencies(self):
        # Repeated styles affect precedence but need one subscription.
        return {
            node
            for style in self.style + self.overlay
            for node in style._iter_sources()
        }

    # [Estudo] As diferenças de conjuntos identificam inscrições
    # [Estudo] obsoletas e novas. As demais continuam válidas.
    def _observe(self, dependencies):
        for node in self._observed - dependencies:
            node._observers.discard(self)
        for node in dependencies - self._observed:
            node._observers.add(self)
        self._observed = dependencies

    # [Estudo] Mudar a exclusão altera o desenho. Trocar um overlay
    # [Estudo] também altera quais Styles precisamos observar.
    def _on_change(self, component):
        if self._viewport is None:
            return
        if component in (View.style, View.overlay):
            self._observe(self._dependencies())
        self._refresh()

    # [Estudo] Todas as mudanças que pedem uma apresentação passam por
    # [Estudo] aqui. Uma vista fechada não solicita triângulos.
    def _refresh(self):
        if self._viewport is not None:
            self._viewport.update(self)

    # [Estudo] A segunda chamada reutiliza a janela. Na primeira,
    # [Estudo] guardamos a apresentação e passamos a observar as fontes
    # [Estudo] dos Styles.
    def show(self):
        """Open or reuse a viewport. Return its canvas in notebooks."""
        if self._viewport is not None:
            return self._viewport.show()

        from ._viewport import Viewport

        viewport = Viewport(self, on_close=self._closed)
        self._viewport = viewport
        try:
            # Subscribe only while a viewport exists; a closed view
            # keeps its definition but not its observers.
            self._observe(self._dependencies())
            return viewport.show()
        except Exception:
            viewport.close()
            raise

    # [Estudo] Tanto fechar pelo código como fechar pela janela termina
    # [Estudo] em _closed, que desfaz as inscrições.
    def close(self):
        """Close the presentation without discarding the view."""
        if self._viewport is not None:
            self._viewport.close()

    def _closed(self, viewport):
        if self._viewport is viewport:
            self._observe(set())
            self._viewport = None
