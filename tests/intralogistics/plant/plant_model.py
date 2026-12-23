"""The small reference plant (``sr01_config()``) as a decorated model for the experiments of ``test_failures.py``: how
an experiment reports a replication that fails, and one that raises.

This module is the model's source and is not imported by the tests: the experiment test copies it, with
``policies.py``, into a project of its own, whose child process imports the project's snapshot and the runtime only,
never the repository's ``tests`` package. So it imports nothing from ``tests``, and takes ``test_controller`` from the
``policies`` module beside it.

``build`` reads ``plant.json`` beside this file, a declared input (an experiment takes the plant's configuration as a
declared input file), applies every field of :class:`Params` whose name holds ``__`` as an override of the
configuration path it names (``energy__E_max`` is ``energy.E_max``), and builds the plant with ``test_controller`` and
the five fixed orders of :data:`ORDERS`, or, with ``demand="broken"``, a demand whose first order names a SKU the
configuration does not have, which the plant refuses at the order's issue with a ``DemandError``: an error that is not
a ``RunFailure``. It
attaches the plant's KPIs. The warm-up comes from the decorator, which the managed run applies to the environment
before the build: ``plant.json`` holds ``run.warm_up == WARM_UP`` and ``run.observation_duration == HORIZON -
WARM_UP``, and no field of :class:`Params` overrides either.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Literal

from policies import test_controller

import simulatte
from simulatte.intralogistics.plant import build_plant
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.demand import Order

HORIZON = 3600.0
"""The end of the run, ``t_1``: one hour, as in ``sr01_config()``."""
WARM_UP = 300.0
"""The warm-up of the experiment, ``t_0``: above 0, so that the window of a failed replication, from the warm-up to the
failure, differs from the failure's instant."""

ORDERS = tuple(
    Order(
        sequence=n,
        issue=600.0 * n,
        composition=(("S1", 4), ("S2", 2)),
        appointment=600.0 * n + 1200.0,
        deviation=0.0,
        deadline=600.0 * n + 1800.0,
    )
    for n in range(1, 6)
)
"""The small reference plant's five orders: issued every 600 s from 600 s, lead 1200 s, allowance 600 s, deviation 0."""


@dataclass(frozen=True)
class Params:
    """The scalar parameters of an experiment's configuration: the battery of every fleet (read only when it is
    active) and the demand, ``fixed`` (:data:`ORDERS`) or ``broken``.

    Every field whose name holds ``__`` is applied to the configuration in every run, its default included: a model
    parameter is a scalar and cannot default to None (the parameter schema refuses it), so there is no "leave
    ``plant.json`` as it is". A field's default is therefore the value the model runs with, whatever ``plant.json``
    holds at that path, and a path meant to keep its value from ``plant.json`` must not be a field. Here the energy
    defaults are an inactive battery, as the test's ``plant.json`` has it (the only energy path it sets), and the
    capacity and rates of ``sr02_config()`` with a full battery, which an inactive battery does not read."""

    energy__battery: Literal["active", "inactive"] = "inactive"
    energy__E_max: float = 1.0
    energy__consumption_by_meter: float = 0.0001
    energy__charging_rate: float = 0.001
    energy__initial_charge: float = 1.0
    demand: Literal["fixed", "broken"] = "fixed"


class _Orders:
    """A demand generator that yields `orders` in turn, then None."""

    def __init__(self, name: str, orders: tuple[Order, ...]) -> None:
        self.name = name
        self._orders = iter(orders)

    def next_order(self) -> Order | None:
        return next(self._orders, None)


def _fixed(context: object) -> _Orders:
    return _Orders("sr01-fixed", ORDERS)


def _broken(context: object) -> _Orders:
    first = ORDERS[0]
    return _Orders("sr01-broken", (Order(1, first.issue, (("S9", 6),), first.appointment, 0.0, first.deadline),))


@simulatte.model(params=Params, horizon=HORIZON, warmup=WARM_UP, inputs=("plant.json",))
def build(env, layout, params):
    """The small reference plant with ``test_controller``, the overrides of `params` and its demand; the plant's KPIs
    attached."""
    config = PlantConfig.read(Path(__file__).with_name("plant.json"))
    config = config.with_overrides({f.name: getattr(params, f.name) for f in fields(params) if "__" in f.name})
    demand = _broken if params.demand == "broken" else _fixed
    plant = build_plant(env, config, controller=test_controller(config), demand=demand)
    plant.attach_kpis()
