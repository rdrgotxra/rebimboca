"""Capture explicit elements and refresh linked selections together."""

import threading
from types import BuiltinMethodType, MethodType
from weakref import WeakSet

from . import _ifc
from ._query import _Query

# Updates are synchronous. A task created by a query must never
# inherit the pending snapshot through its copied asyncio context.
_current = threading.local()
_external = WeakSet()


def evaluating_queries():
    """Expose pending reads only while the queries are running."""
    return getattr(_current, "cycle", None) is not None


def _elements(selection, active):
    """Flatten nested inputs while keeping IFC entities intact."""
    from ._definition import Contribution

    if selection is None:
        return
    if isinstance(selection, _Query):
        raise TypeError(
            "Expected elements or a function returning elements. "
            "Use a value query in a setting or a boolean condition "
            "such as material @ (query == value)."
        )
    if isinstance(selection, Contribution):
        raise TypeError(
            "selection expects elements, not Styles, Materials or restrictions"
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


class _Cycle:
    """Share query results across all definitions in one update.

    Each query and file expands once per cycle. Pending snapshots stay
    private until every query succeeds. Only published results are
    visible outside the active cycle.
    """

    def __init__(self):
        self.products = {}
        self.queries = {}
        self.running = set()
        self.pending = {}
        self.snapshots = {}

    def expand(self, fixed, files, queries=()):
        """Combine fixed elements with the results of this cycle."""
        if not files and not queries:
            return fixed
        return _Elements(
            fixed.union(
                *(self.file(model) for model in files),
                *(self.query(fn) for fn in queries),
            )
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
            except Exception as error:
                error.add_note(f"Evaluating selection query {function!r}")
                raise
            finally:
                self.running.remove(key)
        return self.queries[key]

    def resolve(self, selection):
        """Evaluate links before consumers, once per cycle."""
        return selection._snapshot(self.snapshots, self)

    def refresh(self, group):
        if group not in self.pending:
            self.pending[group] = self.expand(
                group._fixed, group._files, group._queries
            )
        return self.pending[group]


def inputs(groups):
    """Find inputs, including local data in mixed selections."""
    found = set()
    seen = set()
    pending = list(groups)
    while pending:
        group = pending.pop()
        if group in seen:
            continue
        seen.add(group)
        if group._mutable:
            found.add(group)
        pending.extend(group._links)
    return found


def _split(value):
    """Separate fixed elements from files and queries in one pass."""
    if isinstance(value, _Elements):
        return value, (), (), ()
    fixed, files, queries, links = set(), set(), [], set()
    for item in _elements(value, set()):
        if _ifc.is_model(item):
            files.add(item)
        elif isinstance(item, _Expression):
            links.add(item)
        elif callable(item):
            queries.append(item)
        else:
            fixed.add(item)
    return _Elements(fixed), files, queries, links


def element_set(selection, cycle=None):
    """Take a snapshot of elements without retaining a definition."""
    fixed, files, queries, links = _split(selection)
    if queries:
        raise TypeError("Expected elements as a selection result")
    cycle = cycle or _Cycle()
    if links:
        fixed = _Elements(fixed.union(*(link() for link in links)))
    return cycle.expand(fixed, files)


def bind(value):
    """Reuse an expression or capture a new source."""
    return value if isinstance(value, _Expression) else _Source(value)


class _Algebra:
    """Combine expressions and snapshots in either order."""

    __slots__ = ()

    def __or__(self, other):
        """Select elements present in either current result."""
        return _combine(frozenset.union, self, other)

    def __ror__(self, other):
        """Select elements present in either current result."""
        return _combine(frozenset.union, other, self)

    def __and__(self, other):
        """Select elements present in both current results."""
        return _combine(frozenset.intersection, self, other)

    def __rand__(self, other):
        """Select elements present in both current results."""
        return _combine(frozenset.intersection, other, self)

    def __sub__(self, other):
        """Select elements in this result but not the other."""
        return _combine(frozenset.difference, self, other)

    def __rsub__(self, other):
        """Select elements in the other result but not this one."""
        return _combine(frozenset.difference, other, self)


class _Elements(_Algebra, frozenset):
    """Immutable members that can still participate in composition."""

    __slots__ = ("_names",)

    def _strings(self):
        # Index each immutable snapshot only when a rule needs names.
        if not hasattr(self, "_names"):
            self._names = frozenset(v for v in self if isinstance(v, str))
        return self._names


def _operand(value):
    """Capture ordinary collections but keep external inputs live."""
    if isinstance(value, _Algebra):
        return value
    source = _Source(value)
    if source._mutable or source._links:
        return source
    return source._local


def _combine(operation, left, right):
    """Evaluate fixed pairs now and preserve links otherwise."""
    if isinstance(left, _Expression) or isinstance(right, _Expression):
        return _Operation(operation, bind(left), bind(right))
    left, right = _operand(left), _operand(right)
    if isinstance(left, _Elements) and isinstance(right, _Elements):
        return _Elements(operation(left, right))
    return _Operation(operation, bind(left), bind(right))


class _Expression(_Algebra):
    """Read and combine selections without retaining derived results."""

    _links = ()
    _mutable = False

    def __call__(self) -> frozenset:
        """Evaluate the expression using the current input snapshots."""
        cycle = getattr(_current, "cycle", None)
        if cycle is not None:
            return cycle.resolve(self)
        return self._snapshot()

    def _snapshot(self, snapshots=None, cycle=None):
        """Expose the result while keeping intermediate sets native."""
        if cycle is None and not self._links:
            return self._local
        if snapshots is None:
            snapshots = {}
        if self not in snapshots:
            self._read(snapshots, cycle)
        if not isinstance(snapshots[self], _Elements):
            snapshots[self] = _Elements(snapshots[self])
        return snapshots[self]

    def _read(self, snapshots, cycle=None, targets=None):
        """Evaluate shared operands once, without recursive calls."""
        stack = [(self, False)]
        while stack:
            group, ready = stack.pop()
            if group in snapshots:
                continue
            if group._links and not ready:
                stack.append((group, True))
                stack.extend((link, False) for link in group._links)
            else:
                snapshots[group] = group._evaluate(snapshots, cycle, targets)
        return snapshots[self]

    def __iter__(self):
        return iter(self())

    def __len__(self):
        return len(self())

    def __contains__(self, element):
        if isinstance(element, set):
            element = frozenset(element)
        return self._matches((element,))

    def _strings(self):
        """Find candidate strings without expanding set operations."""
        if evaluating_queries():
            return self()._strings()
        pending = [self]
        seen = set()
        names = set()
        while pending:
            group = pending.pop()
            if group in seen:
                continue
            seen.add(group)
            if hasattr(group, "_local"):
                names.update(group._local._strings())
            pending.extend(group._links)
        return names

    def _matches(self, targets):
        """Limit point queries to the candidates at each input."""
        if not self._links or evaluating_queries():
            return not self().isdisjoint(targets)
        return bool(self._read({}, targets=targets))


class _Source(_Expression):
    """Fixed members and confirmed external values, plus live links."""

    def __init__(self, value):
        self._fixed, self._files, self._queries, self._links = _split(value)
        self._local = _Cycle().expand(self._fixed, self._files, self._queries)
        self._mutable = bool(self._files or self._queries)
        if self._mutable:
            _external.add(self)

    def _evaluate(self, snapshots, cycle, targets):
        local = self._local
        if cycle is not None and self._mutable:
            local = cycle.refresh(self)
        # Intersection with a fixed set distributes over |, & and -.
        if targets is not None:
            local = local.intersection(targets)
        if not local and len(self._links) == 1:
            return snapshots[next(iter(self._links))]
        if self._links:
            return local.union(*(snapshots[s] for s in self._links))
        return local


class _Operation(_Expression):
    """Keep only the operation and its two operands."""

    def __init__(self, operation, left, right):
        self._operation = operation
        self._links = (left, right)

    def _evaluate(self, snapshots, cycle, targets):
        left, right = self._links
        return self._operation(snapshots[left], snapshots[right])


class Selection(_Expression):
    """Share an interactive selection. Call it to read its elements."""

    _mutable = True

    def __init__(self, *, on_change=None):
        if on_change is not None and not callable(on_change):
            raise TypeError("Expected a callable on_change")
        self._on_change = on_change
        self._local = _Elements()

    def _evaluate(self, snapshots, cycle, targets):
        if targets is None:
            return self._local
        return self._local.intersection(targets)

    def set(self, *elements):
        """Replace the selection; with no elements, clear it."""
        from ._runtime import select

        select(self, elements)

    def __ior__(self, other):
        """Add the current elements of another set to this cursor."""
        target = bind(other)
        self.set(*(self() | target()))
        return self

    def __iand__(self, other):
        """Keep only elements shared with another set on this cursor."""
        target = bind(other)
        self.set(*(self() & target()))
        return self

    def __isub__(self, other):
        """Remove another set's current elements from this cursor."""
        target = bind(other)
        self.set(*(self() - target()))
        return self


def refresh_inputs(groups):
    """Refresh previously collected mutable inputs.

    Callers must expand expressions with inputs() before passing them
    here. Skip cursors and publish sources only if every query succeeds.
    """
    cycle = _Cycle()
    _current.cycle = cycle
    try:
        for group in groups:
            if isinstance(group, _Source):
                cycle.refresh(group)
    finally:
        del _current.cycle

    changed = set()
    for group, elements in cycle.pending.items():
        if elements != group._local:
            group._local = elements
            changed.add(group)
    return changed


selection = Selection()
