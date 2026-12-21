"""Capture explicit elements and refresh linked selections together."""

import threading
from types import MethodType
from weakref import WeakSet

from . import _ifc

# Updates are synchronous. A task created by a query must never inherit
# the pending snapshot through its copied asyncio context.
_current = threading.local()
_linked = WeakSet()
_interactive = WeakSet()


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
        """Evaluate links before consumers, once per cycle."""
        if selection in self.pending:
            return self.pending[selection]
        stack = [(selection, False)]
        while stack:
            group, ready = stack.pop()
            if group in self.pending:
                continue
            if self.interactive and group not in _interactive:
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

    _files = frozenset()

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
        if (
            self._files
            or self._queries
            or any(s in _linked for s in self._links)
        ):
            _linked.add(self)
        if any(s in _interactive for s in self._links):
            _interactive.add(self)

    def __call__(self) -> frozenset:
        """Read the snapshot for the current update, if any."""
        cycle = getattr(_current, "cycle", None)
        if cycle is not None:
            return cycle.resolve(self)
        return self._result

    def __contains__(self, element):
        return element in self()

    def _evaluate(self, cycle):
        """Reevaluate queries only on model updates."""
        local = self._own_result
        if not cycle.interactive:
            local = cycle.expand(self._fixed, self._files, self._queries)
            cycle.own_results[self] = local
        return self._combine(local, (cycle.pending[s] for s in self._links))

    def _intersect(self, target):
        """Keep both definitions live as their membership changes."""
        return _Intersection(self, Selection._bind(target))

    def _combine(self, local, linked):
        return local.union(*linked) if self._links else local


class _Intersection(Selection):
    """Select the elements common to two current results."""

    def __init__(self, left, right):
        self._links = (left, right)
        self._result = left() & right()
        if left in _linked or right in _linked:
            _linked.add(self)
        if left in _interactive or right in _interactive:
            _interactive.add(self)

    def _evaluate(self, cycle):
        left, right = self._links
        return cycle.pending[left] & cycle.pending[right]


class _ActiveSelection(Selection):
    """Keep the cursor selection independent of model queries."""

    def __init__(self):
        self._links = ()
        self._result = frozenset()
        _interactive.add(self)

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


def renew_models():
    """Reevaluate linked selections using one query snapshot."""
    cycle = _Cycle()
    # A query may read another selection before its turn in the loop.
    _current.cycle = cycle
    try:
        for group in tuple(_linked):
            cycle.resolve(group)
    finally:
        del _current.cycle
    return _publish(cycle)


def renew_selection(selection, active):
    """Recombine cursor-dependent selections without running queries."""
    cycle = _Cycle(interactive=True)
    cycle.pending[selection] = active
    for group in tuple(_interactive):
        cycle.resolve(group)
    return _publish(cycle)


def _publish(cycle):
    """Publish new snapshots only after every evaluation succeeds."""
    changed = set()
    for group, local in cycle.own_results.items():
        group._own_result = local
    for group, elements in cycle.pending.items():
        if elements != group():
            changed.add(group)
            group._result = elements
    return changed
