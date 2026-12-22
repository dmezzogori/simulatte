"""Type aliases and shared structured types for jobshop components."""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, NamedTuple, TypeAlias, TypeVar

from simpy.events import ProcessGenerator

from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

S = TypeVar("S")
PolicyT = TypeVar("PolicyT")

# NOTE: a `TypeAlias` rather than PEP 695's `type X[T] = ...`: a PEP 695 alias is a `TypeAliasType` at run time
# (pyproject.toml ignores UP040).
Builder: TypeAlias = Callable[..., S]


# NOTE: `Generic[PolicyT]` rather than the PEP 695 `class BuiltSystem[PolicyT]` form (pyproject.toml ignores
# UP046); NamedTuple + Generic multiple inheritance works on every supported interpreter.
class BuiltSystem(NamedTuple, Generic[PolicyT]):
    """Structured result returned by every ``build_*_system`` factory.

    A ``NamedTuple`` so the historical 5-target tuple unpacking still works
    (``psp, servers, shop_floor, router, policy = build_lumscor_system(...)``)
    and positional indexing is preserved (``result[2]`` is the shop floor),
    while also exposing named-field access (``result.policy``, ``result.router``).

    The ``PolicyT`` type parameter lets each builder annotate its precise policy
    type, e.g. ``BuiltSystem[LumsCor]`` for ``build_lumscor_system`` and
    ``BuiltSystem[None]`` for the push / no-policy builders.

    Attributes:
        psp: The Pre-Shop Pool, or ``None`` for push systems with no release control.
        servers: The processing servers (machines) on the shop floor, in order.
        shop_floor: The central ``ShopFloor`` orchestrator.
        router: The ``Router`` driving job arrivals and routing.
        policy: The wired release/dispatching policy instance (the *same* object
            installed during construction), or ``None`` when the builder wires
            plain callbacks rather than a policy object.
    """

    psp: PreShopPool | None
    servers: tuple[Server, ...]
    shop_floor: ShopFloor
    router: Router
    policy: PolicyT


__all__ = ["Builder", "BuiltSystem", "ProcessGenerator"]
