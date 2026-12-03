"""Support for the tests of pallets, positions and holders: a stand-in mission and the invariants checked after every
event (conservation, one pallet per position, every reservation owned by a mission that is not over)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from simulatte.environment import Environment
from simulatte.events import DomainEvent
from simulatte.intralogistics.pallet import Position, live_pallets

OVER = {"concluded", "revoked"}
"""The states of a mission that ended: a reservation it owns would be orphaned."""


@dataclass
class FakeMission:
    """A mission as the positions see it before the fleet layer has one: an id and a state."""

    id: str
    state: str = "confirmed"


class PalletInvariants:
    """Asserts, after every domain event, that each live pallet is at exactly one position or on exactly one vehicle,
    that the holder of each pallet agrees with the place that holds it, that a position holds at most one pallet, and
    that every reservation, entry or exit, has an owner whose state is not ``concluded`` or ``revoked``. ``checked``
    counts the events checked."""

    def __init__(self, env: Environment) -> None:
        self.env = env
        self.checked = 0
        env.bus.subscribe(self, "*")

    def __call__(self, event: DomainEvent) -> None:
        env = self.env
        located: Counter[str] = Counter()
        for entity in env.entities.live():
            for position in getattr(entity, "positions", ()):
                assert isinstance(position, Position)
                self._position(position, located, event)
            carried = getattr(entity, "pallet", None)
            if entity.kind == "agv" and carried is not None:
                located[carried.id] += 1
                assert carried.holder is entity, (event, entity.id, carried)
        live = live_pallets(env)
        assert sorted(located) == sorted(pallet.id for pallet in live), (event, dict(located))
        assert all(count == 1 for count in located.values()), (event, dict(located))
        assert [pallet.id for pallet in live] == sorted(
            (pallet.id for pallet in live), key=lambda text: int(text.rsplit("-", 1)[1])
        ), "creation order"
        self.checked += 1

    @staticmethod
    def _position(position: Position, located: Counter[str], event: Any) -> None:
        pallet = position.pallet
        if pallet is not None:
            located[pallet.id] += 1
            assert pallet.holder is position, (event, position.id, pallet)
            assert position.reserved_by is None, (event, position.id)
        for owner in (position.reserved_by, position.exit_reserved_by):
            if owner is not None:
                state = getattr(owner.state, "value", owner.state)  # type: ignore[attr-defined]
                assert state not in OVER, (event, position.id, owner)
        if position.exit_reserved_by is not None:
            assert pallet is not None, (event, position.id)
