"""Capture explicit elements and refresh linked selections together."""

from types import MethodType
from weakref import WeakSet

from . import _ifc

_linked = WeakSet()
_interactive = WeakSet()
_active = frozenset()


def selection():
    """Return the current application selection."""
    return _active


def _elements(selection, active):
    """Flatten nested inputs while keeping IFC entities intact."""
    from ._style import Contribution

    if selection is None:
        return
    if isinstance(selection, Contribution):
        raise TypeError(
            "selection expects elements, not Styles or restrictions"
        )
    if (
        _ifc.is_model(selection)
        or _ifc.is_entity(selection)
        or isinstance(selection, (str, bytes))
        or callable(selection)
    ):
        yield selection
        return
    try:
        items = iter(selection)
    except TypeError:
        yield selection
        return
    key = id(selection)
    if key in active:
        raise ValueError("cyclic selection")
    active.add(key)
    for item in items:
        yield from _elements(item, active)
    active.remove(key)


class _Cycle:
    """Share query results across all definitions in one update."""

    def __init__(self, *, interactive=False):
        self.interactive = interactive
        self.products = {}
        self.queries = {}
        self.pending = {}
        self.locals = {}

    def expand(self, fixed, files, queries=()):
        """Combine fixed elements with the results of this cycle."""
        if not files and not queries:
            return fixed
        return fixed.union(
            *(self.file(model) for model in files),
            *(self.query(fn) for fn in queries),
        )

    def file(self, model):
        if model not in self.products:
            self.products[model] = frozenset(_ifc.products(model))
        return self.products[model]

    def query(self, function):
        if isinstance(function, MethodType):
            key = id(function.__self__), function.__func__
        else:
            key = id(function)
        if key not in self.queries:
            self.queries[key] = element_set(function(), self)
        return self.queries[key]

    def resolve(self, selection):
        if selection in self.pending:
            return self.pending[selection]
        if self.interactive and selection not in _interactive:
            return selection.elements
        elements = selection.evaluate(self)
        self.pending[selection] = elements
        return elements


def _split(value):
    """Separate fixed elements from files and queries in one pass."""
    fixed, files, queries = set(), set(), []
    for item in _elements(value, set()):
        if _ifc.is_model(item):
            files.add(item)
        elif callable(item):
            queries.append(item)
        else:
            fixed.add(item)
    return frozenset(fixed), files, queries


def element_set(selection, cycle=None):
    """Take a snapshot of elements without retaining a definition."""
    fixed, files, queries = _split(selection)
    if queries:
        raise TypeError("Expected elements as a selection result")
    cycle = cycle or _Cycle()
    return cycle.expand(fixed, files)


class Selection:
    """Keep an immutable result and the inputs needed to renew it."""

    @classmethod
    def bind(cls, value):
        """Reuse an existing selection or capture a new definition."""
        return value if isinstance(value, cls) else cls(value)

    def __init__(self, value):
        self.fixed, self.files, self.queries = _split(value)
        self.active = any(fn is selection for fn in self.queries)
        if self.active:
            self.queries = [fn for fn in self.queries if fn is not selection]
        self.local = _Cycle().expand(self.fixed, self.files, self.queries)
        self.elements = self._combine(self.local)
        if self.files or self.queries:
            _linked.add(self)
        if self.active:
            _interactive.add(self)

    def evaluate(self, cycle):
        """Reevaluate queries only on model updates."""
        if cycle.interactive:
            return self._combine(self.local)
        local = cycle.expand(self.fixed, self.files, self.queries)
        cycle.locals[self] = local
        return self._combine(local)

    def intersect(self, target):
        """Keep both definitions live as their membership changes."""
        return _Intersection(self, Selection.bind(target))

    def _combine(self, local):
        """Keep cached query results separate from cursor changes."""
        return local | _active if self.active else local


class _Intersection(Selection):
    """Select the elements common to two current results."""

    def __init__(self, left, right):
        self.left = left
        self.right = right
        self.elements = left.elements & right.elements
        if left in _linked or right in _linked:
            _linked.add(self)
        if left in _interactive or right in _interactive:
            _interactive.add(self)

    def evaluate(self, cycle):
        return cycle.resolve(self.left) & cycle.resolve(self.right)


def set_active(elements):
    """Refresh selection bindings without rerunning IFC queries."""
    global _active
    _active = elements
    return renew(interactive=True)


def renew(*, interactive=False):
    """Publish new snapshots only after every query succeeds."""
    cycle = _Cycle(interactive=interactive)
    for selection in tuple(_interactive if interactive else _linked):
        cycle.resolve(selection)
    changed = set()
    for selection, local in cycle.locals.items():
        selection.local = local
    for selection, elements in cycle.pending.items():
        if elements != selection.elements:
            changed.add(selection)
            selection.elements = elements
    return changed
