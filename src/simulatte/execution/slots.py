"""Execution slots of one coordinator.

The coordinator always owns the ``interactive`` slot (one request at a time, a newer one superseding it; also used by
``simulatte run``) and ``local-1`` .. ``local-N`` experiment slots. Each slot owns
one transport: one supervisor and at most one execution child at a time. Remote
``<worker>-1`` .. ``<worker>-<slots>`` slots of kind ``uv`` run over SSH.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os

from simulatte.execution.workers import WorkerSpec

# A bound against configuration mistakes, not a performance limit.
MAX_LOCAL_SLOTS = 64


def default_local_slots() -> int:
    """The default number of local experiment slots: four, capped at ``cpu_count - 1`` (at least one).

    Returns:
        The number of ``local-<n>`` slots a coordinator starts when none is given.
    """
    # Four and not two: throughput of short replications grew almost linearly from one to four slots on a
    # ten-core machine, while four slots kept only about two cores busy.
    return min(4, max(1, (os.cpu_count() or 1) - 1))


@dataclass(frozen=True, slots=True)
class SlotConfig:
    """The slots a coordinator runs replications on.

    Args:
        local: The number of local experiment slots; 0 leaves only the interactive slot.
        workers: The remote workers, each contributing its own slots.

    Raises:
        ValueError: `local` is not an integer between 0 and 64.
    """

    local: int = field(default_factory=default_local_slots)
    workers: tuple[WorkerSpec, ...] = ()

    def __post_init__(self):
        if type(self.local) is not int or not 0 <= self.local <= MAX_LOCAL_SLOTS:
            raise ValueError(f"Local slots must be an integer between 0 and {MAX_LOCAL_SLOTS}")
        object.__setattr__(self, "workers", tuple(self.workers))
        names = [spec.name for spec in self.workers if type(spec) is WorkerSpec]
        if len(names) != len(self.workers) or len(set(names)) != len(names):
            raise ValueError("Workers must be distinct WorkerSpec entries")

    def names(self) -> tuple[str, ...]:
        """The local experiment slots."""
        return tuple(f"local-{index}" for index in range(1, self.local + 1))


def remote_slots(spec: WorkerSpec) -> tuple[str, ...]:
    return tuple(f"{spec.name}-{index}" for index in range(1, spec.slots + 1))
