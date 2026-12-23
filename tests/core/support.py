"""Support shared by the tests of the core's events: a recorder of events and the replay of a run's deltas."""

from __future__ import annotations

from typing import Any

from simulatte.environment import Environment
from simulatte.events import DomainEvent, Event, apply_deltas


def record(env: Environment, types: Any = "**") -> list[Event]:
    """A list that receives every event of `types` that `env` emits from now on; by default all of them, those of the
    observers too."""
    seen: list[Event] = []
    env.bus.subscribe(seen.append, types)
    return seen


class ReplayChecker:
    """Applies the deltas of every domain event and compares the result with the live registry."""

    def __init__(self, env: Environment) -> None:
        self.env = env
        self.state: dict[str, dict[str, Any]] = {}
        self.checked: list[str] = []
        env.bus.subscribe(self, "*")

    def __call__(self, event: DomainEvent) -> None:
        apply_deltas(self.state, event.deltas)
        assert self.state == self.env.entities.snapshot(), event
        self.checked.append(event.type_name)
