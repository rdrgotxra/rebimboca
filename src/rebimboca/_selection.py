"""Capture explicit elements and refresh linked selections together."""

from contextvars import ContextVar
from types import MethodType
from weakref import WeakSet

from . import _ifc

_current_cycle = ContextVar("selection_cycle", default=None)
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
        self.running = set()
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
            if key in self.running:
                raise ValueError("cyclic selection query")
            self.running.add(key)
            try:
                self.queries[key] = element_set(function(), self)
            finally:
                self.running.remove(key)
        return self.queries[key]

    def resolve(self, selection):
        if selection in self.pending:
            return self.pending[selection]
        if self.interactive and selection not in _interactive:
            return selection()
        elements = selection._evaluate(self)
        self.pending[selection] = elements
        return elements


def _split(value):
    """Separate fixed elements from files and queries in one pass."""
    fixed, files, queries, links = set(), set(), [], set()
    for item in _elements(value, set()):
        if _ifc.is_model(item):
            files.add(item)
        elif isinstance(item, Selection):
            links.add(item)
        elif callable(item):
            queries.append(item)
        else:
            fixed.add(item)
    return frozenset(fixed), files, queries, links


def element_set(selection, cycle=None):
    """Take a snapshot of elements without retaining a definition."""
    fixed, files, queries, links = _split(selection)
    if queries:
        raise TypeError("Expected elements as a selection result")
    cycle = cycle or _Cycle()
    if links:
        fixed = fixed.union(*(link() for link in links))
    return cycle.expand(fixed, files)


class Selection:
    """Share a selection across views and styles."""

    @classmethod
    def _bind(cls, value):
        """Reuse an existing selection or capture a new definition."""
        return value if isinstance(value, cls) else cls(value)

    def __init__(self, value):
        self._fixed, self._files, queries, self._links = _split(value)
        self._active = any(fn is selection for fn in queries)
        self._queries = [fn for fn in queries if fn is not selection]
        self._local = _Cycle().expand(self._fixed, self._files, self._queries)
        self._elements = self._combine(self._local, (s() for s in self._links))
        if (
            self._files
            or self._queries
            or any(s in _linked for s in self._links)
        ):
            _linked.add(self)
        if self._active or any(s in _interactive for s in self._links):
            _interactive.add(self)

    def __call__(self) -> frozenset:
        """Read the snapshot for the current update, if any."""
        cycle = _current_cycle.get()
        if cycle is not None:
            return cycle.resolve(self)
        return self._elements

    def __contains__(self, element):
        return element in self()

    def _evaluate(self, cycle):
        """Reevaluate queries only on model updates."""
        local = self._local
        if not cycle.interactive:
            local = cycle.expand(self._fixed, self._files, self._queries)
            cycle.locals[self] = local
        return self._combine(local, (cycle.resolve(s) for s in self._links))

    def _intersect(self, target):
        """Keep both definitions live as their membership changes."""
        return _Intersection(self, Selection._bind(target))

    def _combine(self, local, linked):
        if self._active:
            local = local | _active
        return local.union(*linked) if self._links else local


class _Intersection(Selection):
    """Select the elements common to two current results."""

    def __init__(self, left, right):
        self._left = left
        self._right = right
        self._elements = left() & right()
        if left in _linked or right in _linked:
            _linked.add(self)
        if left in _interactive or right in _interactive:
            _interactive.add(self)

    def _evaluate(self, cycle):
        return cycle.resolve(self._left) & cycle.resolve(self._right)


def set_active(elements):
    """Refresh selection bindings without rerunning IFC queries."""
    global _active
    _active = elements
    return renew(interactive=True)


def renew(*, interactive=False):
    """Publish new snapshots only after every query succeeds."""
    cycle = _Cycle(interactive=interactive)
    # A query may read another selection before its turn in the loop.
    with _current_cycle.set(cycle if not interactive else None):
        for selection in tuple(_interactive if interactive else _linked):
            cycle.resolve(selection)
    changed = set()
    for selection, local in cycle.locals.items():
        selection._local = local
    for selection, elements in cycle.pending.items():
        if elements != selection():
            changed.add(selection)
            selection._elements = elements
    return changed
