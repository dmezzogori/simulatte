"""Events emitted by release policies."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simulatte.events import DomainEvent, event_type

if TYPE_CHECKING:  # pragma: no cover
    from simulatte.environment import Environment
    from simulatte.job import ProductionJob

__all__ = ["PolicyDecision"]


@event_type("policy.decision")
class PolicyDecision(DomainEvent):
    """A release policy decided something about a job; it changes no entity state.

    `policy` is the class name of the deciding policy (policies are not entities). `action` is ``"release"``
    (the job leaves the pool for the shop floor), ``"postpone"`` (the job leaves the pool now and reaches the
    shop floor after a short delay) or ``"force_pin"`` (DRACO pins the winner at the server's queue head). The
    resulting ``psp.exited`` and ``shopfloor.entered`` events carry the state changes.
    """

    policy: str
    job: str
    action: str


def emit_decision(env: Environment, policy: object, job: ProductionJob, action: str) -> None:
    """Emit a :class:`PolicyDecision` of `policy`, named by its class, when something listens to it."""
    if env.wants(PolicyDecision):
        env.emit(PolicyDecision(policy=type(policy).__name__, job=job.id, action=action))
