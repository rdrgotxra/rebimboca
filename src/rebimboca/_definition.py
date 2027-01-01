"""Compose live declarations and test their applicability."""

from dataclasses import dataclass
from typing import NamedTuple

from . import _ifc, _validate
from ._query import PENDING, Evaluation, _Query
from ._selection import _Expression, bind, inputs

_MISSING = object()


def _same_value(left, right):
    """Compare safely, treating ambiguous equality as different."""
    if left is right:
        return True
    try:
        result = left == right
        if result is NotImplemented:
            return False
        return bool(result)
    except Exception:  # noqa: BLE001
        # Equality may be undefined or ambiguous for array-like values.
        return False


class Setting:
    """Describe one typed declaration for a view or its content.

    ``rule`` is a type checked with isinstance, or a validator returning
    the accepted value. Stored callables are data: resolution returns
    them without invoking them. ``default`` and ``doc`` are optional
    read-only metadata for consumers; an absent declaration is never
    filled with ``default`` by resolve().
    """

    def __init__(
        self,
        rule,
        *,
        default=_MISSING,
        doc=None,
    ):
        if not isinstance(rule, type) and not callable(rule):
            raise TypeError("Setting rule must be a type or callable")
        if rule is callable:
            raise TypeError(
                "Use collections.abc.Callable or object to store callable data"
            )
        if isinstance(rule, type):
            try:
                isinstance(None, rule)
            except TypeError as error:
                raise TypeError(
                    "Setting type rule must support isinstance"
                ) from error
        if doc is not None and not isinstance(doc, str):
            raise TypeError("Expected a string doc")
        if (
            default is not _MISSING
            and default is not None
            and isinstance(rule, type)
            and not isinstance(default, rule)
        ):
            raise TypeError(
                f"default expects {rule.__name__} for this Setting"
            )
        self.rule = rule
        self._default = default
        self._doc = doc
        if doc:
            self.__doc__ = doc

    @property
    def default(self):
        """The optional read-only default metadata, or None."""
        return None if self._default is _MISSING else self._default

    @property
    def has_default(self):
        """Whether a default was supplied, including explicit None."""
        return self._default is not _MISSING

    @property
    def doc(self):
        """The optional read-only documentation string."""
        return self._doc

    def __set_name__(self, owner, name):
        if name.startswith("_"):
            raise TypeError(f"Setting name cannot be private: {name!r}")
        for base in owner.__mro__:
            if name not in vars(base):
                continue
            existing = vars(base)[name]
            if existing is self or isinstance(existing, Setting):
                continue
            raise TypeError(
                f"Setting {name!r} conflicts with {base.__name__}.{name}"
            )
        if not issubclass(owner, _Definition):
            raise TypeError(
                "Style only groups sources and cannot declare settings"
            )
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return instance._declared.get(self.name)

    def _validate(self, value):
        if not isinstance(self.rule, type):
            return self.rule(value)
        if not isinstance(value, self.rule):
            raise TypeError(f"{self.name} expects {self.rule.__name__}")
        return value

    def _store(self, instance, value):
        """Store a valid declaration and report changes."""
        values = instance._declared
        if value is None:
            return values.pop(self.name, _MISSING) is not _MISSING
        if isinstance(value, _Query):
            if not isinstance(instance, _Content):
                raise TypeError("Queries require a Material or Behavior")
        else:
            value = self._validate(value)
        previous = values.get(self.name, _MISSING)
        values[self.name] = value
        return previous is _MISSING or not _same_value(previous, value)

    def __set__(self, instance, value):
        if self._store(instance, value):
            from ._runtime import notify

            notify(instance)

    def __delete__(self, instance):
        self.__set__(instance, None)


def _class_setting(cls, name):
    """Return the Setting visible on cls, honoring shadowing."""
    for base in cls.__mro__:
        if name in vars(base):
            value = vars(base)[name]
            return value if isinstance(value, Setting) else None
    return None


def _declares_setting(cls, name):
    """Return whether any base declares name as a Setting."""
    return any(
        isinstance(vars(base).get(name), Setting) for base in cls.__mro__
    )


def _setting_hint(cls, name):
    """Suggest the owner of a misplaced built-in setting."""
    from ._behavior import Behavior
    from ._camera import Camera
    from ._environment import Environment
    from ._material import Material

    for family in (Material, Behavior, Environment, Camera):
        if not issubclass(cls, family) and _class_setting(family, name):
            location = f"view.{family.__name__.lower()}"
            return (
                f"{name!r} belongs to {family.__name__}. "
                f"Use bim.{family.__name__}({name}=...) in {location}."
            )
    return None


class Composition:
    """Declare a homogeneous tuple of shared sources.

    Positional sources are fixed and belong to the declaring family.
    Only named channels with an explicit family may be replaced.
    """

    def __init__(self, family=None, *, restrictions=False, replaceable=False):
        if replaceable and family is None:
            raise TypeError(
                "replaceable=True requires an explicit family. "
                "Positional composition is read-only."
            )
        self.family = family
        self.restrictions = restrictions
        self.replaceable = replaceable

    def __set_name__(self, owner, name):
        self.name = name
        self.owner = owner
        self.positional = self.family is None
        if self.positional:
            self.family = owner
        self.__doc__ = f"Ordered tuple of {self.family.__name__} sources."

    def validate(self, value):
        items = as_tuple(value)
        for item in items:
            source = source_of(item) if self.restrictions else item
            if not isinstance(source, self.family):
                raise TypeError(_composition_error(self, item))
        return items

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        if self.positional:
            return instance._composition
        return instance._channels[self.name]

    def __set__(self, instance, value):
        if not self.replaceable:
            raise AttributeError(f"{self.name} is read-only")
        items = self.validate(value)
        previous = instance._channels[self.name]
        if items is previous or (
            len(items) == len(previous)
            and all(a is b for a, b in zip(items, previous, strict=True))
        ):
            return
        instance._channels[self.name] = items
        instance._composition_changed(self, previous, items)

    def __delete__(self, instance):
        self.__set__(instance, None)


def _composition_error(channel, item):
    """Explain how to move a misplaced contribution to its channel."""
    name = channel.family.__name__
    source = source_of(item)
    family = (
        type(source).composition.family.__name__
        if isinstance(source, _Node)
        else None
    )
    if not channel.positional:
        owner = channel.owner.__name__
        if not channel.replaceable:
            return (
                f"{owner}({channel.name}=...) expects {name} "
                "or a flat tuple of that family."
            )
        hint = ""
        if family:
            suggested = family.lower()
            if hasattr(channel.owner, suggested):
                hint = f" Use {owner.lower()}.{suggested}."
            elif suggested in ("material", "behavior", "environment"):
                hint = f" Use Style({suggested}=...)."
        return (
            f"Expected {name} or a flat tuple of {name} "
            f"in {owner.lower()}.{channel.name}.{hint}"
        )
    if isinstance(item, tuple):
        return (
            f"Expected individual {name} sources. "
            f"Use {name}(*sources) to unpack a tuple."
        )
    if channel.restrictions and family == "Camera":
        return "Expected Style. Assign a Camera to view.camera."
    if channel.restrictions and isinstance(source, _Definition):
        return (
            f"Expected Style as a positional source. "
            f"Use Style({family.lower()}=...) for {family}."
        )
    if isinstance(item, _Restriction) and not channel.restrictions:
        key = family.lower()
        return (
            f"Expected unrestricted {name} sources. "
            f"Use Style({key}={key} @ targets)."
        )
    from ._environment import _GLOBAL_ONLY, Environment

    if isinstance(source, Environment):
        return _GLOBAL_ONLY
    return f"Expected {name} in composition"


def channels(owner, **values):
    """Validate initial channels before attaching observers."""
    return {
        key: getattr(owner, key).validate(value)
        for key, value in values.items()
    }


class _Node:
    """Keep the identity and fixed sources of a composition."""

    __slots__ = ("__weakref__", "_composition", "_description", "_name")

    def __init__(self, sources, name, description):
        self._name = _validate.name(name)
        self._description = _validate.description(description)
        self._composition = type(self).composition.validate(sources)

    def _unknown(self, key):
        hint = _setting_hint(type(self), key)
        raise TypeError(
            hint
            or f"{type(self).__name__}() got an unexpected keyword "
            f"argument {key!r}"
        )

    def __setattr__(self, name, value):
        try:
            super().__setattr__(name, value)
        except AttributeError:
            if any(name in vars(base) for base in type(self).__mro__):
                raise
            if hint := _setting_hint(type(self), name):
                raise AttributeError(hint) from None
            raise

    @property
    def name(self):
        """The optional label of this definition."""
        return self._name

    @name.setter
    def name(self, value):
        self._name = _validate.name(value)

    @property
    def description(self):
        """The optional free-form description of this definition."""
        return self._description

    @description.setter
    def description(self, value):
        self._description = _validate.description(value)

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)

    def _is_empty(self):
        return not self._composition


class _Definition(_Node):
    """Add editable declarations to a homogeneous composition."""

    __slots__ = ("_declared",)

    def __init__(self, sources, name, description, **settings):
        super().__init__(sources, name, description)
        self._declared = {}
        for key, value in settings.items():
            setting = _class_setting(type(self), key)
            if setting is None:
                if value is None and _declares_setting(type(self), key):
                    continue
                self._unknown(key)
            if value is not None:
                # A new definition cannot have consumers yet.
                setting._store(self, value)

    @property
    def declared(self):
        """A copy of the local declarations on this definition."""
        return self._declared.copy()

    def _is_empty(self):
        return not self._composition and not self._declared


class _Content:
    """Resolve and restrict a graphical contribution."""

    __slots__ = ()

    def __matmul__(self, target) -> _Restriction:
        """Restrict a shared definition to a set or a predicate."""
        return _Restriction(self, (_scope(target),))

    def resolve(self, element=None, *, surface=None):
        """Resolve unrestricted content or a specific target."""
        return resolve((self,), element, surface)

    def explain(self, element=None, *, surface=None):
        """Trace the winning and shadowed declarations."""
        from ._inspect import explain_definition

        return explain_definition(self, element, surface)


def _scope(target):
    return target if isinstance(target, _Query) else bind(target)


@dataclass(frozen=True, slots=True, eq=False)
class _Restriction(_Content):
    """Require each scope to match the current element or surface."""

    source: _Content
    selections: tuple[_Expression | _Query, ...]

    @property
    def groups(self):
        return tuple(s for s in self.selections if isinstance(s, _Expression))

    @property
    def has_content(self):
        return isinstance(self.source, _Definition) or bool(
            self.source._content_sources
        )

    def _match(self, matches, possible, evaluation):
        if matches is None:
            return False
        result = True
        for scope in self.selections:
            if isinstance(scope, _Query):
                # A possible surface match still guards later queries.
                if possible is not None and result is PENDING:
                    continue
                match = evaluation.read(scope) if evaluation else PENDING
                if match is PENDING:
                    result = PENDING
                elif not match:
                    return False
            elif not matches(scope):
                if possible is None or scope not in possible:
                    return False
                result = PENDING
        return result

    @property
    def selection(self):
        """The set or predicate of a single restriction."""
        if len(self.selections) != 1:
            raise AttributeError("Multiple scopes: use .selections")
        return self.selections[0]

    def _is_empty(self):
        return False

    def __matmul__(self, target):
        # A window and its finish may satisfy separate conditions.
        return _Restriction(self.source, (*self.selections, _scope(target)))

    def __repr__(self):
        from ._inspect import describe_style

        return describe_style(self)


Contribution = _Node | _Restriction


def as_tuple(value):
    if value is None:
        return ()
    return value if isinstance(value, tuple) else (value,)


def source_of(item):
    return item.source if isinstance(item, _Restriction) else item


def _walk(
    sources,
    matches,
    *,
    trace=None,
    feedback=None,
    possible=None,
    domain="content",
    evaluation=None,
):
    """Visit local declarations before their sources, last layer first.

    Without a target, skip entire restricted subtrees. Inspection
    preserves each path through a shared definition. Before tessellation
    a surface may still satisfy a condition that the element missed.
    """
    paths = trace is not None or feedback is not None
    pending = [(s, i, (), False) for i, s in enumerate(sources)]
    visited = set()
    while pending:
        item, index, parent, conditional = pending.pop()
        path = parent + (item,) if paths else ()
        # Restrictions only filter content, including inherited styles.
        if domain == "content" and isinstance(item, _Restriction):
            if not item.has_content:
                continue
            guarded = conditional and possible is not None
            match = item._match(
                matches, possible, None if guarded else evaluation
            )
            if not match:
                continue
            conditional |= match is PENDING
        node = source_of(item)
        if trace is None:
            key = node, conditional
            if key in visited:
                continue
            visited.add(key)
        if isinstance(node, _Definition):
            yield node, index, path, conditional
        children = (
            node._composition
            if isinstance(node, _Definition)
            else getattr(node, f"_{domain}_sources")
        )
        pending.extend((s, index, path, conditional) for s in children)


def resolve(
    sources,
    element=None,
    surface=None,
    *,
    trace=None,
    domain="content",
    feedback=None,
):
    """Resolve one point without expanding live selections."""
    evaluation = Evaluation(element, surface, {}, inspect=True)
    if element is None and surface is None:
        return _values(
            sources, None, trace=trace, domain=domain, evaluation=evaluation
        )
    name = _ifc.surface_name(element if surface is None else surface)
    targets = tuple(x for x in (element, surface, name) if x is not None)
    aliases = None

    def matches(scope):
        nonlocal aliases
        if scope._matches(targets):
            return True
        if not _ifc.is_entity(element):
            return False
        if aliases is None:
            strings = {
                s
                for group in dependencies(sources).scopes
                for s in group._strings()
            }
            aliases = _ifc.aliases(element, strings)
        return bool(aliases) and scope._matches(aliases)

    return _values(
        sources, matches, trace=trace, feedback=feedback, evaluation=evaluation
    )


def _values(
    sources,
    matches,
    *,
    trace=None,
    domain="content",
    feedback=None,
    evaluation=None,
    possible=None,
):
    """Keep the first applicable value per property across families."""
    result = {}
    protected = None
    if feedback is not None:
        cursor, protected = feedback
    pending = set()
    for node, index, path, conditional in _walk(
        sources,
        matches,
        trace=trace,
        feedback=feedback,
        possible=possible,
        domain=domain,
        evaluation=evaluation,
    ):
        for name, value in node._declared.items():
            if possible is not None and name not in ("visible", "opacity"):
                continue
            if name in result or name in pending:
                if trace is not None:
                    trace.skipped(index, path, node, name, name in pending)
                continue
            if conditional:
                value = PENDING
            elif isinstance(value, _Query):
                value = evaluation.read(
                    value, _class_setting(type(node), name)
                )
                if value is None:
                    if trace is not None:
                        trace(index, path, node, name, None, "missing")
                    continue
            if value is PENDING:
                pending.add(name)
                if trace is not None:
                    trace(index, path, node, name, None, "pending")
                continue
            if trace is not None:
                trace(index, path, node, name, value, "winner")
            if protected is not None and depends_on_cursor(path, cursor):
                protected.add(name)
            result[name] = value
    return result


def depends_on_cursor(path, cursor):
    return any(
        isinstance(item, _Restriction) and cursor in inputs(item.groups)
        for item in path
    )


class _Dependencies(NamedTuple):
    definitions: set[_Node]
    scopes: set[_Expression]
    predicates: tuple[_Query, ...]

    def value_domains(self):
        """Include editable declarations at the start of each frame."""
        return {
            value.domain
            for node in self.definitions
            if isinstance(node, _Definition)
            for value in node._declared.values()
            if isinstance(value, _Query)
        }


def dependencies(sources):
    """Collect bindings once, even for currently empty scopes."""
    definitions = set()
    scopes = set()
    predicates = {}
    pending = list(sources)
    while pending:
        item = pending.pop()
        if isinstance(item, _Restriction):
            scopes.update(item.groups)
            if item.has_content:
                for scope in item.selections:
                    if isinstance(scope, _Query):
                        predicates[id(scope)] = scope
            item = item.source
        if not isinstance(item, _Node) or item in definitions:
            continue
        definitions.add(item)
        if isinstance(item, _Definition):
            pending.extend(item._composition)
        else:
            pending.extend(item.composition)
            pending.extend(item.material)
            pending.extend(item.behavior)
            pending.extend(item.environment)
    return _Dependencies(definitions, scopes, tuple(predicates.values()))
