"""Read IFC values when a content rule reaches its target."""

import operator
from dataclasses import dataclass


def element(source):
    """Read a selector path or call a function on each element."""
    return _Query("element", source)


def surface(source):
    """Read a path or call a function on each IfcSurfaceStyle."""
    return _Query("surface", source)


_SYMBOLS = {
    operator.eq: "==",
    operator.ne: "!=",
    operator.lt: "<",
    operator.le: "<=",
    operator.gt: ">",
    operator.ge: ">=",
}


@dataclass(frozen=True, slots=True, eq=False)
class _Query:
    """A shared value with optional mappings and comparisons."""

    domain: str
    source: object
    parent: _Query | None = None
    comparison: object = None

    def __post_init__(self):
        if isinstance(self.source, _Query):
            raise TypeError("Compare a query to a constant")
        if self.comparison is None and not callable(self.source):
            if self.parent is not None or not isinstance(self.source, str):
                raise TypeError("Expected a selector path or a function")
            if not self.source.strip():
                raise ValueError("Expected a nonempty selector path")

    def map(self, function):
        """Transform each available value, preserving missing data."""
        return _Query(self.domain, function, self)

    def __bool__(self):
        raise TypeError("A query needs a target. Use @ or a content setting.")

    def __eq__(self, other):
        return _Query(self.domain, other, self, operator.eq)

    def __ne__(self, other):
        return _Query(self.domain, other, self, operator.ne)

    def __lt__(self, other):
        return _Query(self.domain, other, self, operator.lt)

    def __le__(self, other):
        return _Query(self.domain, other, self, operator.le)

    def __gt__(self, other):
        return _Query(self.domain, other, self, operator.gt)

    def __ge__(self, other):
        return _Query(self.domain, other, self, operator.ge)

    def __repr__(self):
        if self.comparison:
            symbol = _SYMBOLS[self.comparison]
            return f"({self.parent!r} {symbol} {self.source!r})"
        name = self.domain if self.parent is None else f"{self.parent!r}.map"
        return f"{name}({self.source!r})"

    def read(self, target, cache):
        # Comparisons build expressions, so cache by identity.
        key = id(self), target
        if key not in cache:
            if self.parent is None:
                if isinstance(self.source, str):
                    from ifcopenshell.util.selector import get_element_value

                    value = get_element_value(target, self.source)
                else:
                    value = self.source(target)
            else:
                value = self.parent.read(target, cache)
                if value is not None:
                    if self.comparison:
                        value = self.comparison(value, self.source)
                    else:
                        value = self.source(value)
            if isinstance(value, _Query):
                raise TypeError("A query must return a concrete value")
            cache[key] = value
        return cache[key]


PENDING = object()


class Evaluation:
    """Share query results within a point read or a view frame."""

    def __init__(self, element, surface, cache, *, inspect=False):
        self.element = element
        self.surface = surface
        self.cache = cache
        self.inspect = inspect

    def read(self, query, setting=None):
        target = getattr(self, query.domain)
        if target is None:
            return PENDING if self.inspect else None
        try:
            value = query.read(target, self.cache)
            if value is not None:
                if setting is not None:
                    return setting._validate(value)
                if not isinstance(value, bool):
                    raise TypeError("A query after @ must return a boolean")
            return value
        except Exception as error:
            error.add_note(f"Evaluating {query!r} on {target!r}")
            raise
