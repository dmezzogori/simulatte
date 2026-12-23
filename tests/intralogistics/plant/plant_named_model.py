"""The small reference plant (``sr01_config()``) with its named policies as a decorated model, for the experiment of
``test_registry.py``: a configuration chooses the retrieval policy by its registry name.

This module is the model's source and is not imported by the tests: the experiment test copies it, with ``named.py``,
into a project of its own, whose child process imports the project's snapshot and the runtime only, never the
repository's ``tests`` package. So it imports nothing from ``tests`` and takes ``FixedComposer`` and ``SR01_POLICIES``
from the ``named`` module beside it.

``build`` reads ``plant.json`` beside this file, a declared input: the small reference plant with interarrival
exponential(600), a warm-up of :data:`WARM_UP` and an observation to :data:`HORIZON`, which the decorator's ``warmup``
and ``horizon`` equal, or ``build_plant`` refuses the environment. The demand is the built-in generator with the plant's
``fixed`` composer, drawn from the environment's ``demand.*`` streams; the plant's KPIs are attached.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from named import SR01_POLICIES, FixedComposer

import simulatte
from simulatte.intralogistics.plant import build_plant, builtin_demand, plant_controller
from simulatte.intralogistics.plant.config import PlantConfig

HORIZON = 3600.0
"""The end of the run, ``t_1``: one hour, as in ``sr01_config()``."""
WARM_UP = 300.0
"""The warm-up of the experiment, ``t_0``."""


@dataclass(frozen=True)
class Params:
    """The registry name of the retrieval policy."""

    retrieval: str = "FifoPallet"


@simulatte.model(params=Params, horizon=HORIZON, warmup=WARM_UP, inputs=("plant.json",))
def build(env, layout, params):
    """The small reference plant with its named policies, the retrieval policy of `params`, the built-in demand and the
    plant's KPIs."""
    config = PlantConfig.read(Path(__file__).with_name("plant.json"))
    controller = plant_controller(**(dict(SR01_POLICIES) | {"retrieval": params.retrieval}))
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    plant.attach_kpis()
