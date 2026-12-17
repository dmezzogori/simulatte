"""FOCUS with three sets of weights, compared with first come first served on one seed.

FOCUS scores a queued job by five mechanisms and reads the state of the whole shop, so a builder of its own,
build_focus_system, makes the shop. The shop has six machines, no pool and tight due dates.

Run: python gallery_dispatching_focus.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_focus_system, build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.dispatching_rules import first_come_first_served
from simulatte.distributions import Uniform
from simulatte.scenario import Scenario

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0
# A job is due 10 to 18 time units after it arrives.
SHOP = Scenario(due_date_offset=Uniform(10.0, 18.0))

# The weights of shortest processing time, starvation response, slack timing, pacing and WIP balancing.
# None stands for the shop under first come first served.
ROWS = {
    "first come first served": None,
    "FOCUS, default weights": (0.25, 0.25, 0.25, 0.25, 0.0),
    "FOCUS, mostly SPT": (0.6, 0.1, 0.1, 0.1, 0.1),
    "FOCUS, equal weights": (0.2, 0.2, 0.2, 0.2, 0.2),
}


def run(weights) -> dict[str, float]:
    """Run the shop under one set of weights and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        if weights is None:
            system = build_immediate_release_system(env=env, scenario=SHOP, priority_policies=first_come_first_served)
        else:
            system = build_focus_system(env=env, scenario=SHOP, focus_weights=weights)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'rule':<25}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}")
    for name, weights in ROWS.items():
        k = run(weights)
        print(
            f"{name:<25}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}"
        )


if __name__ == "__main__":
    main()
