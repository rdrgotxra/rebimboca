"""Capture explicit elements and refresh linked selections together."""

import threading
from types import BuiltinMethodType, MethodType
from weakref import WeakSet

from . import _ifc, _validate

# Updates are synchronous. A task created by a query must never
# inherit the pending snapshot through its copied asyncio context.
_current = threading.local()
_derived = WeakSet()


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


def _query_key(function):
    # Each lookup of a bound method creates a distinct object.
    if isinstance(function, MethodType):
        return id(function.__self__), function.__func__
    if isinstance(function, BuiltinMethodType):
        return id(function.__self__), function.__name__
    return id(function)


def query_groups(function):
    """Find live inputs that directly include this query."""
    key = _query_key(function)
    return {
        group
        for group in _derived
        if any(_query_key(fn) == key for fn in group._queries)
    }


class _Cycle:
    """Share query results across all definitions in one update.

    Each query and file expands once per cycle. Pending snapshots stay
    private until ``_publish`` commits them; only published results are
    visible outside the active cycle.
    """

    def __init__(self):
        self.recompute = None
        self.products = {}
        self.queries = {}
        self.running = set()
        self.pending = {}
        self.own_results = {}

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
        key = _query_key(function)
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
        """Evaluate links before consumers, once per cycle."""
        if selection in self.pending:
            return self.pending[selection]
        stack = [(selection, False)]
        while stack:
            group, ready = stack.pop()
            if group in self.pending:
                continue
            if self.recompute is not None and group not in self.recompute:
                self.pending[group] = group._result
            elif group._links and not ready:
                stack.append((group, True))
                stack.extend((link, False) for link in group._links)
            else:
                self.pending[group] = group._evaluate(self)
        return self.pending[selection]


def _split(value):
    """Separate fixed elements from files and queries in one pass."""
    fixed, files, queries, links = set(), set(), [], set()
    for item in _elements(value, set()):
        if _ifc.is_model(item):
            files.add(item)
        elif isinstance(item, _ElementSet):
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


class _ElementSet:
    """Share a selection across views and styles."""

    _queries = ()
    _files = frozenset()
    _dependents = None
    _users = None

    @classmethod
    def _bind(cls, value):
        """Reuse an existing selection or capture a new definition."""
        return value if isinstance(value, cls) else cls(value)

    def __init__(self, value):
        self._fixed, self._files, self._queries, self._links = _split(value)
        self._own_result = _Cycle().expand(
            self._fixed, self._files, self._queries
        )
        self._result = self._combine(
            self._own_result, (s() for s in self._links)
        )
        self._connect(bool(self._files or self._queries))

    def _connect(self, own_dynamic=False):
        """Track derived groups only when membership can change."""
        dynamic = own_dynamic
        for group in self._links:
            if group._dependents is not None:
                group._dependents.add(self)
                dynamic = True
        if dynamic:
            _derived.add(self)
            self._dependents = WeakSet()

    def __call__(self) -> frozenset:
        """Read the snapshot for the current update, if any."""
        cycle = getattr(_current, "cycle", None)
        if cycle is not None:
            return cycle.resolve(self)
        return self._result

    def _snapshot(self):
        """Return the current snapshot without running queries."""
        cycle = getattr(_current, "cycle", None)
        if cycle is not None and self in cycle.pending:
            return cycle.pending[self]
        return self._result

    def __contains__(self, element):
        return element in self()

    def _evaluate(self, cycle):
        """Reevaluate queries only on model updates."""
        local = self._own_result
        if cycle.recompute is None:
            local = cycle.expand(self._fixed, self._files, self._queries)
            cycle.own_results[self] = local
        return self._combine(local, (cycle.pending[s] for s in self._links))

    def _intersect(self, target):
        """Keep both definitions live as their membership changes."""
        return _Intersection(self, _ElementSet._bind(target))

    def __or__(self, other):
        """Select elements present in either current result."""
        return _Union(self, _ElementSet._bind(other))

    def __ror__(self, other):
        """Select elements present in either current result."""
        return _Union(_ElementSet._bind(other), self)

    def __and__(self, other):
        """Select elements present in both current results."""
        return _Intersection(self, _ElementSet._bind(other))

    def __rand__(self, other):
        """Select elements present in both current results."""
        return _Intersection(_ElementSet._bind(other), self)

    def __sub__(self, other):
        """Select elements in this result but not the other."""
        return _Difference(self, _ElementSet._bind(other))

    def __rsub__(self, other):
        """Select elements in the other result but not this one."""
        return _Difference(_ElementSet._bind(other), self)

    def _combine(self, local, linked):
        return local.union(*linked) if self._links else local


class _Intersection(_ElementSet):
    """Select the elements common to two current results."""

    def __init__(self, left, right):
        self._links = (left, right)
        self._queries = ()
        self._files = frozenset()
        self._own_result = frozenset()
        self._result = left() & right()
        self._connect()

    def _evaluate(self, cycle):
        left, right = self._links
        return cycle.pending[left] & cycle.pending[right]


class _Union(_ElementSet):
    """Select the elements present in either current result."""

    def __init__(self, left, right):
        self._links = (left, right)
        self._queries = ()
        self._files = frozenset()
        self._own_result = frozenset()
        self._result = left() | right()
        self._connect()

    def _evaluate(self, cycle):
        left, right = self._links
        return cycle.pending[left] | cycle.pending[right]


class _Difference(_ElementSet):
    """Select the elements in the left result but not the right one."""

    def __init__(self, left, right):
        self._links = (left, right)
        self._queries = ()
        self._files = frozenset()
        self._own_result = frozenset()
        self._result = left() - right()
        self._connect()

    def _evaluate(self, cycle):
        left, right = self._links
        return cycle.pending[left] - cycle.pending[right]


class Selection(_ElementSet):
    """Share an interactive selection. Call it to read its elements."""

    def __init__(self, *, on_change=None):
        self._on_change = _validate.callback(on_change)
        self._links = ()
        self._queries = ()
        self._files = frozenset()
        self._own_result = frozenset()
        self._result = frozenset()
        self._dependents = WeakSet()

    def set(self, *elements):
        """Replace the selection; with no elements, clear it."""
        from ._runtime import select

        select(self, elements)

    def __ior__(self, other):
        """Add the current elements of another set to this cursor."""
        target = _ElementSet._bind(other)
        self.set(*(self() | target()))
        return self

    def __iand__(self, other):
        """Keep only elements shared with another set on this cursor."""
        target = _ElementSet._bind(other)
        self.set(*(self() & target()))
        return self

    def __isub__(self, other):
        """Remove another set's current elements from this cursor."""
        target = _ElementSet._bind(other)
        self.set(*(self() - target()))
        return self

    def _evaluate(self, cycle):
        return self._result


def inputs(*groups):
    """Walk explicit selection links without executing queries."""
    pending = list(groups)
    seen = set()
    while pending:
        group = pending.pop()
        if group not in seen:
            yield group
            seen.add(group)
            pending.extend(group._links)


def renew_models(groups):
    """Reevaluate linked selections using one query snapshot."""
    cycle = _Cycle()
    # A query may read another selection before its own turn.
    _current.cycle = cycle
    try:
        for group in groups:
            cycle.resolve(group)
    finally:
        del _current.cycle
    return _propagate(cycle)


def renew_selection(selection, active):
    """Recombine cursor-dependent selections without running queries."""
    cycle = _Cycle()
    cycle.pending[selection] = active
    return _propagate(cycle)


def _propagate(cycle):
    """Recombine dependents without rerunning unrelated queries."""
    affected = set(cycle.pending)
    stack = list(affected)
    while stack:
        group = stack.pop()
        for dependent in group._dependents or ():
            if dependent not in affected:
                affected.add(dependent)
                stack.append(dependent)
    cycle.recompute = affected
    for group in affected:
        cycle.resolve(group)
    return _publish(cycle)


def _publish(cycle):
    """Publish new snapshots only after every evaluation succeeds."""
    changed = set()
    for group, local in cycle.own_results.items():
        group._own_result = local
    for group, elements in cycle.pending.items():
        if elements != group._result:
            changed.add(group)
            group._result = elements
    return changed


selection = Selection()
