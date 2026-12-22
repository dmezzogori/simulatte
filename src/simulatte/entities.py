"""Entity identity, state schemas and lifecycle.

An *entity* is a component that the trace refers to by id: servers, jobs, pools, shop floors, routers and
user-defined kinds. A class becomes an entity kind by mixing in :class:`Entity` with a ``kind`` and a
:class:`StateSchema`::

    class Widget(Entity, kind="widget"):
        state_schema = StateSchema({"size": FieldSpec("float")})

        def __init__(self, env, *, name=None, label=None):
            self.size = 1.0
            env.entities.attach(self, name=name, label=label)

Every kind's schema also has the presentation field ``label``. Attachment assigns the id (the ``name`` when
given, otherwise ``f"{kind}-{n}"`` with a per-kind counter of the environment) and emits
:class:`EntityCreated`, the only event that carries a ``create`` delta. :meth:`EntityRegistry.retire` emits
:class:`EntityRetired` and drops the registry's strong reference.
"""

from __future__ import annotations

import re
import sys
import weakref
from collections.abc import Iterator, Mapping, MutableMapping, MutableSequence, MutableSet
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from simulatte._wire import FrozenMap, Wire, exact_int, freeze
from simulatte.events import (
    CATALOG,
    LIFECYCLE_OWNERS,
    Deltas,
    DomainEvent,
    Event,
    FieldInfo,
    Op,
    check_op_shape,
    event_type,
    matches_wire_type,
)

if TYPE_CHECKING:  # pragma: no cover
    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import Node, NodeBinding

__all__ = [
    "KINDS",
    "LABEL_FIELD",
    "Entity",
    "EntityCreated",
    "EntityRegistry",
    "EntityRetired",
    "FieldSpec",
    "StateSchema",
    "base_kinds",
    "presentation_of",
    "validate_event",
]

_WIRE_TYPES = frozenset({"str", "int", "float", "bool", "array", "map", "any"})
_KIND_PATTERN = re.compile(r"[a-z][a-z0-9_]*")


# ---------------------------------------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FieldSpec:
    """Declaration of one entity state field.

    `wire_type` is one of ``str``, ``int``, ``float``, ``bool``, ``array``, ``map`` or ``any``; for a
    collection field (`collection` ``"list"`` or ``"map"``) it is the type of the items. Presentation fields
    are excluded from the semantic projection.
    """

    wire_type: str
    nullable: bool = False
    collection: Literal["list", "map"] | None = None
    presentation: bool = False

    def __post_init__(self) -> None:
        if self.wire_type not in _WIRE_TYPES:
            raise ValueError(f"unknown wire type {self.wire_type!r}; expected one of {sorted(_WIRE_TYPES)}")
        if self.collection not in (None, "list", "map"):
            raise ValueError(f"collection must be None, 'list' or 'map', got {self.collection!r}")

    def accepts(self, value: object) -> bool:
        """Whether `value` (a wire value) matches this declaration (debug validation)."""
        if value is None:
            return self.nullable
        wire_type = self.wire_type
        if self.collection is None:
            return matches_wire_type(wire_type, value)
        if self.collection == "list":
            return isinstance(value, (tuple, list)) and all(matches_wire_type(wire_type, v) for v in value)
        return isinstance(value, Mapping) and all(matches_wire_type(wire_type, v) for v in value.values())


LABEL_FIELD = FieldSpec("str", presentation=True)
"""The ``label`` field every kind has: display only, excluded from the semantic projection."""


class StateSchema(Mapping[str, FieldSpec]):
    """The state fields of an entity kind, in declaration order.

    Field names are non-empty strings that do not start with ``$`` (``"$kind"`` is reserved in state maps).
    """

    __slots__ = ("_fields", "_presentation")

    def __init__(self, fields: Mapping[str, FieldSpec]) -> None:
        for name, spec in fields.items():
            if not isinstance(name, str) or not name or name.startswith("$"):
                raise ValueError(f"invalid state field name {name!r}: must be a non-empty str not starting with '$'")
            if not isinstance(spec, FieldSpec):
                raise TypeError(f"state field {name!r} must be declared with a FieldSpec, got {type(spec).__name__}")
        self._fields: dict[str, FieldSpec] = dict(fields)
        self._presentation = frozenset(name for name, spec in self._fields.items() if spec.presentation)

    def __getitem__(self, name: str) -> FieldSpec:
        return self._fields[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._fields)

    def __len__(self) -> int:
        return len(self._fields)

    def __repr__(self) -> str:
        return f"StateSchema({self._fields!r})"

    @property
    def presentation(self) -> frozenset[str]:
        """Names of the presentation fields."""
        return self._presentation

    def to_wire(self) -> FrozenMap:
        """The schema as stored in trace headers and catalog extensions: field name to its declaration."""
        return FrozenMap(
            {
                name: FrozenMap(
                    {
                        "type": spec.wire_type,
                        "nullable": spec.nullable,
                        "collection": spec.collection,
                        "presentation": spec.presentation,
                    }
                )
                for name, spec in self._fields.items()
            }
        )

    @classmethod
    def from_wire(cls, wire: Wire) -> StateSchema:
        """Invert :meth:`to_wire`. Raises `TypeError` or `ValueError` for a malformed schema."""
        if not isinstance(wire, Mapping):
            raise TypeError(f"a state schema is a map, got {type(wire).__name__}")
        fields: dict[str, FieldSpec] = {}
        for name, spec in wire.items():
            if not isinstance(spec, Mapping):
                raise TypeError(f"state field {name!r}: a field declaration is a map, got {type(spec).__name__}")
            nullable, presentation = spec["nullable"], spec["presentation"]
            if not isinstance(nullable, bool) or not isinstance(presentation, bool):
                raise TypeError(f"state field {name!r}: nullable and presentation must be booleans")
            fields[name] = FieldSpec(
                spec["type"], nullable, spec["collection"], presentation
            )  # FieldSpec checks type and collection
        return cls(fields)


# ---------------------------------------------------------------------------------------------------------
# Kinds
# ---------------------------------------------------------------------------------------------------------

_KINDS: dict[str, StateSchema] = {}
KINDS: Mapping[str, StateSchema] = MappingProxyType(_KINDS)
"""Registered entity kinds and their state schemas (global, read-only view)."""

_PRESENTATION: dict[str, frozenset[str]] = {}
_NO_FIELDS: frozenset[str] = frozenset()
_BASES: dict[str, tuple[str, ...]] = {}


def presentation_of(kind: str) -> frozenset[str]:
    """Presentation state fields of the registered `kind` (empty for an unknown kind)."""
    return _PRESENTATION.get(kind, _NO_FIELDS)


def base_kinds(kind: str) -> tuple[str, ...]:
    """The kinds of the entity classes `kind`'s class derives from, nearest first (empty for a kind declared on a
    class with no kind above it, and for an unknown kind).

    Debug mode accepts a field operation on an entity when the event type declares the field for its kind, or for one
    of these and the entity's own schema has the field: a subclass of
    :class:`~simulatte.intralogistics.coordinator.Coordinator` with a kind of its own takes the request events'
    touches of ``coordinator``. A kind declared again must have the same bases (``ValueError``), as it must have the
    same schema.
    """
    return _BASES.get(kind, ())


_reserved: re.Pattern[str] | None = None


def _register_kind(kind: object, schema: StateSchema) -> None:
    global _reserved
    if not isinstance(kind, str) or not _KIND_PATTERN.fullmatch(kind):
        raise ValueError(f"invalid entity kind {kind!r}: use lowercase letters, digits and '_'")
    existing = _KINDS.get(kind)
    if existing is not None and existing != schema:
        raise ValueError(f"entity kind {kind!r} is already registered with a different state schema")
    _KINDS[kind] = schema
    _PRESENTATION[kind] = schema.presentation
    _reserved = None


def _reserved_pattern() -> re.Pattern[str]:
    global _reserved
    if _reserved is None:
        kinds = "|".join(re.escape(kind) for kind in sorted(_KINDS))
        _reserved = re.compile(rf"(?:{kinds})-\d+")
    return _reserved


class Entity:
    """Mixin for components with an identity in their environment.

    Subclasses declare ``kind=...`` in the class statement and a ``state_schema`` class attribute, and call
    ``env.entities.attach(self, ...)`` in their constructor once the state fields exist. Subclasses without
    ``kind`` inherit their parent's kind; a subclass with a kind of its own takes, in debug mode, the touches event
    types declare for the kinds of its bases (:func:`base_kinds`). :meth:`snapshot` returns the current state.
    """

    __slots__ = ()

    kind: ClassVar[str]
    state_schema: ClassVar[StateSchema]
    id: str
    label: str

    def __init_subclass__(cls, kind: str | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if kind is None:
            return
        schema = cls.__dict__.get("state_schema")
        if not isinstance(schema, StateSchema):
            raise TypeError(f"entity kind {kind!r} ({cls.__name__}) must define state_schema as a StateSchema")
        if "label" not in schema:
            schema = StateSchema({**schema, "label": LABEL_FIELD})
        elif schema["label"] != LABEL_FIELD:
            raise ValueError(f"entity kind {kind!r}: the label field must be {LABEL_FIELD!r}")
        found = dict.fromkeys(base.__dict__["kind"] for base in cls.__mro__[1:] if "kind" in base.__dict__)
        bases = tuple(base for base in found if base != kind)
        known = _BASES.get(kind)
        if known is not None and known != bases:
            raise ValueError(
                f"entity kind {kind!r} is already registered with the base kinds {list(known)}, not {list(bases)}"
            )
        _register_kind(kind, schema)
        _BASES[kind] = bases
        cls.kind = kind
        cls.state_schema = schema

    def snapshot(self) -> dict[str, Any]:
        """Current state as a map from each schema field (presentation included) to its value.

        The default reads attributes named after the fields; override it when the state is derived.
        """
        return {name: getattr(self, name) for name in self.state_schema}


# ---------------------------------------------------------------------------------------------------------
# Lifecycle events
# ---------------------------------------------------------------------------------------------------------


@event_type("entity.created", presentation=frozenset({"label"}))
class EntityCreated(DomainEvent):
    """An entity was attached; the ``create`` delta carries its initial state."""

    entity: str
    kind: str
    label: str


@event_type("entity.retired")
class EntityRetired(DomainEvent):
    """An entity was retired; the ``retire`` delta removes it."""

    entity: str
    kind: str


# ---------------------------------------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------------------------------------


class EntityRegistry:
    """The entities of one environment: ids, live entities and lifecycle events.

    Ids are unique across kinds. Live entities are held strongly in attachment order; retired ones only
    weakly, and their ids are never reused.
    """

    __slots__ = ("_counters", "_env", "_live", "_names", "_nodes", "_retired", "_retiring")

    def __init__(self, env: Environment) -> None:
        self._env = env
        self._counters: dict[str, int] = {}
        self._live: dict[str, Entity] = {}
        self._names: set[str] = set()
        self._retired: weakref.WeakValueDictionary[str, Entity] = weakref.WeakValueDictionary()
        self._retiring: str | None = None
        self._nodes: dict[str, NodeBinding] = {}

    def attach(self, obj: Entity, *, name: str | None = None, label: str | None = None) -> str:
        """Register `obj`, set its ``id`` and ``label`` and emit :class:`EntityCreated`; return the id.

        `name` becomes the id; without it the id is ``f"{kind}-{n}"``. Names must be non-empty, must not
        contain ``/`` or NUL and must not look like a generated id of any registered kind. Raises
        `ValueError` for invalid or duplicate ids and for an object that already has an id: an entity is
        attached once, so a live, retired or foreign entity (attached in another environment) is rejected
        instead of having its id rebound. Slotted kinds may initialize the ``id`` slot to None before attaching,
        which spares the registry an ``AttributeError`` for every new object.
        """
        kind = getattr(type(obj), "kind", None)
        if kind is None:
            raise TypeError(f"{type(obj).__name__} is not an entity kind (subclass Entity with kind=...)")
        live = self._live
        current = getattr(obj, "id", None)
        if current is not None:
            raise ValueError(
                f"{type(obj).__name__} already has the id {current!r}: it is attached (live or retired) in this or "
                "another environment, and an entity is attached only once"
            )
        if name is None:
            n = self._counters.get(kind, 0)
            entity_id = f"{kind}-{n}"
            if entity_id in self._names:
                raise ValueError(f"generated id {entity_id!r} is already used as a name")
        else:
            self._check_name(name)
            entity_id = name
        layout = self._env._layout
        # after activation the layout is final and new entities are no targets
        if layout is not None and not self._env._activated:
            layout._before_attach(obj, entity_id)
        if name is None:
            self._counters[kind] = n + 1
        else:
            self._names.add(name)
        target: Any = obj  # the slots for id and label are declared by the concrete class
        target.id = entity_id
        target.label = label = entity_id if label is None else label
        live[entity_id] = obj
        env = self._env
        if env.wants(EntityCreated):
            env.emit(
                EntityCreated(
                    entity=entity_id,
                    kind=kind,
                    label=label,
                    deltas=Deltas.build().create(entity_id, kind, obj.snapshot()).done(),
                )
            )
        return entity_id

    def _check_name(self, name: object) -> None:
        if not isinstance(name, str):
            raise TypeError(f"entity name must be a str, got {type(name).__name__}")
        if not name or "/" in name or "\0" in name:
            raise ValueError(f"invalid entity name {name!r}: must be non-empty without '/' or NUL")
        if _reserved_pattern().fullmatch(name):
            raise ValueError(f"entity name {name!r} is reserved: it matches the generated id pattern '<kind>-<n>'")
        if name in self._names:
            raise ValueError(f"entity id {name!r} is already used in this environment")

    def retire(self, obj: Entity) -> None:
        """Drop `obj` from the live registry and emit :class:`EntityRetired`.

        Raises `ValueError` when `obj` is not a live entity of this environment and `TypeError`, leaving the
        registry unchanged, when its class does not support weak references (a slotted kind must list
        ``"__weakref__"`` in its ``__slots__`` to be retired).
        """
        entity_id = getattr(obj, "id", None)
        if entity_id is None or self._live.get(entity_id) is not obj:
            refs = sys.modules.get("simulatte.layout.refs")  # a handle exists only once its module is imported
            if refs is not None and isinstance(obj, refs._Ref):
                raise ValueError(
                    "env.entities.retire takes an entity attached to this environment; "
                    f"{type(obj).__name__} is a layout handle, which stands for a part of the layout when "
                    "constructing a component, and is not an entity"
                )
            raise ValueError(f"{obj!r} is not live in this environment")
        try:
            self._retired[entity_id] = obj  # first: the only step that can fail
        except TypeError as exc:
            raise TypeError(
                f"cannot retire {entity_id!r}: {type(obj).__name__} does not support weak references "
                "(add '__weakref__' to its __slots__)"
            ) from exc
        del self._live[entity_id]
        env = self._env
        if env.wants(EntityRetired):
            self._retiring = entity_id
            try:
                env.emit(EntityRetired(entity=entity_id, kind=obj.kind, deltas=Deltas.build().retire(entity_id).done()))
            finally:
                self._retiring = None

    def bind_node(self, node: Node) -> NodeBinding:
        """The environment-local entity of the graph `node`, created and attached on first use.

        The layout binds every node of its network when it is prepared; binding the node again returns the existing
        binding. Raises `LayoutError` for a node that is not a canonical node of the layout's network.
        """
        self._env.layout._validate_node(node)
        binding = self._nodes.get(node.id)
        if binding is None:
            from simulatte.intralogistics.graph import NodeBinding  # lazy: the intralogistics subsystem is optional

            binding = NodeBinding(self._env, node)
            self._nodes[node.id] = binding
        return binding

    def node_binding(self, node: Node) -> NodeBinding | None:
        """The binding of `node` in this environment, or None when it is not bound."""
        binding = self._nodes.get(node.id)
        if binding is None or binding.node != node:
            return None
        return binding

    def is_named(self, entity_id: str) -> bool:
        """Whether this id was explicitly named at attachment (including retired ids)."""
        return entity_id in self._names

    def is_live(self, obj: Entity) -> bool:
        """Whether `obj` is a live entity of this environment."""
        entity_id = getattr(obj, "id", None)
        return entity_id is not None and self._live.get(entity_id) is obj

    def get(self, entity_id: str) -> Entity:
        """The entity with `entity_id`: live, or retired and still referenced elsewhere (`KeyError` otherwise)."""
        obj = self._live.get(entity_id)
        if obj is None:
            obj = self._retired[entity_id]
        return obj

    def live(self) -> tuple[Entity, ...]:
        """Live entities in attachment order."""
        return tuple(self._live.values())

    def kind_of(self, entity_id: str) -> str | None:
        """Kind of the live entity `entity_id`, or None."""
        obj = self._live.get(entity_id)
        return None if obj is None else obj.kind

    def snapshot(self, *, include_presentation: bool = True) -> dict[str, dict[str, Wire]]:
        """State of the live entities as wire values, sorted by id; each map has ``"$kind"`` first."""
        result: dict[str, dict[str, Wire]] = {}
        live = self._live
        for entity_id in sorted(live):
            obj = live[entity_id]
            schema = obj.state_schema
            fields: dict[str, Wire] = {"$kind": obj.kind}
            for name, value in obj.snapshot().items():
                if include_presentation or not schema[name].presentation:
                    fields[name] = freeze(value)
            result[entity_id] = fields
        return result

    def _collection_of(self, entity_id: str, field: str) -> str | None:
        """``"list"``, ``"map"`` or ``"scalar"`` for a declared field of a live entity; None when it is not known."""
        schema = _KINDS.get(self.kind_of(entity_id) or "")
        spec = None if schema is None else schema.get(field)
        if spec is None:
            return None
        if spec.collection is not None:
            return spec.collection
        # A whole array or map value: the list or map operations replay on it.
        return {"array": "list", "map": "map", "any": None}.get(spec.wire_type, "scalar")

    def check_lifecycle_op(self, op: Op) -> None:
        """Validate a ``create`` against its kind's schema and a ``retire`` against the live entities."""
        if op[0] == "retire":
            if op[1] not in self._live and op[1] != self._retiring:
                raise ValueError(f"retire: entity {op[1]!r} is not live")
            return
        kind, state = op[2], op[3]
        schema = _KINDS.get(kind)
        if schema is None:
            raise ValueError(f"create: unknown entity kind {kind!r}")
        if not isinstance(state, Mapping):
            raise TypeError(f"create: state of {op[1]!r} must be a map, got {type(state).__name__}")
        if set(state) != set(schema):
            raise ValueError(
                f"create: state fields of {kind} {op[1]!r} are {sorted(state)}, the schema declares {sorted(schema)}"
            )
        for name, spec in schema.items():
            if not spec.accepts(state[name]):
                raise TypeError(f"create: {kind}.{name} of {op[1]!r} does not match {spec!r}: {state[name]!r}")


# ---------------------------------------------------------------------------------------------------------
# Debug validation
# ---------------------------------------------------------------------------------------------------------


def validate_event(event: Event, entities: EntityRegistry) -> None:
    """Validate `event` against the catalog and the live `entities` (debug mode).

    Checks that:

    - the type is registered, and each payload value matches its declared wire type and nullability;
    - payload values and delta operations are deep-immutable wire values (tuples and :class:`FrozenMap`, never lists,
      dicts or other mutable containers);
    - every operation has the shape the trace writer's replay requires (:func:`~simulatte.events.check_op_shape`);
    - a field operation targets a field declared in ``touches`` for the kind of the addressed entity or, for a field of
      the entity's own schema, for one of its :func:`base_kinds` (skipped for an entity that is not live);
    - only ``entity.created`` carries ``create`` and only ``entity.retired`` carries ``retire``, and both match the
      schemas and the live entities (:meth:`EntityRegistry.check_lifecycle_op`).

    Errors name the event type.
    """
    cls = type(event)
    name = cls.__dict__.get("type_name")
    if name is None:
        raise TypeError(f"{cls.__name__} is not registered with @event_type")
    for info in CATALOG.get(name).fields:
        _check_value(name, info, getattr(event, info.name))
    ops = event.deltas.ops
    _check_immutable(f"{name}: the delta operations", ops)
    for op in ops:
        try:
            check_op_shape(op, entities._collection_of)
        except (TypeError, ValueError) as exc:
            raise type(exc)(f"{name}: {exc}") from exc
        op_name = op[0]
        owner = LIFECYCLE_OWNERS.get(op_name)
        if owner is not None:
            if name != owner:
                raise ValueError(f"{name}: only {owner} may carry {op_name!r} entity operations")
            entities.check_lifecycle_op(op)
            continue
        kind, field = entities.kind_of(op[1]), op[2]
        if kind is None or field in cls.touches.get(kind, ()):
            continue
        bases = base_kinds(kind) if field in _KINDS.get(kind, ()) else ()
        if not any(field in cls.touches.get(base, ()) for base in bases):
            raise ValueError(f"{name}: {op_name} on {kind}.{field} is outside the declared touches")


def _check_value(event_name: str, info: FieldInfo, value: object) -> None:
    if value is None:
        if not info.nullable:
            raise TypeError(f"{event_name}.{info.name} is not nullable")
        return
    if not matches_wire_type(info.wire_type, value):
        raise TypeError(f"{event_name}.{info.name} expects {info.wire_type}, got {type(value).__name__}")
    _check_immutable(f"{event_name}.{info.name}", value)


def _check_immutable(where: str, value: object) -> None:
    """Raise unless `value` is a deep-immutable wire value.

    Scalars (subclasses of ``str``, ``int`` and ``float`` included), tuples and :class:`FrozenMap` with ``str`` keys
    are accepted; lists, dicts, sets and other mutable containers raise `TypeError`, as does anything that is not a
    wire value; integers outside +/-(2**53 - 1) raise `OverflowError`. Calls no user code (subclasses are read through
    the base type's methods).
    """
    stack: list[object] = [value]
    while stack:
        item = stack.pop()
        t = type(item)
        if item is None or t is str or t is bool or t is float:
            continue
        if issubclass(t, int):
            freeze(exact_int(item))  # ty: ignore[invalid-argument-type]  # OverflowError outside the safe range
        elif issubclass(t, (str, float)):
            continue
        elif issubclass(t, tuple):
            stack.extend(tuple.__getitem__(item, slice(None)))
        elif issubclass(t, FrozenMap):
            data: dict[Any, object] = item._data  # ty: ignore[missing-attribute]
            if not all(type(key) is str for key in data):
                raise TypeError(f"{where}: map keys must be str")
            stack.extend(data.values())
        elif issubclass(t, (MutableMapping, MutableSequence, MutableSet, bytearray)):
            raise TypeError(
                f"{where} holds a mutable {t.__name__}; event contents must be immutable (use a tuple or a FrozenMap)"
            )
        else:
            raise TypeError(f"{where} holds {t.__name__}, which is not a wire value")
