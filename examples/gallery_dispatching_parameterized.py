"""The dispatching rules that take a parameter, compared on one shop and one seed.

Each rule is made by a factory: call it with its parameter and pass what it returns as the dispatching rule. The
shop has six machines, no pool and tight due dates.

Run: python gallery_dispatching_parameterized.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.dispatching_rules import (
    apparent_tardiness_cost,
    cost_over_time,
    planned_slack_time,
    raghu_rajendran,
    slack_per_remaining_operation,
)
from simulatte.distributions import Uniform
from simulatte.scenario import Scenario

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0
# A job is due 10 to 18 time units after it arrives.
SHOP = Scenario(due_date_offset=Uniform(10.0, 18.0))

RULES = {
    "PST": planned_slack_time(allowance=2.0),
    "S/RO": slack_per_remaining_operation(allowance=2.0),
    "ATC": apparent_tardiness_cost(lookahead=2.0),
    "COVERT": cost_over_time(lookahead=2.0),
    "Raghu": raghu_rajendran(),
}


def run(rule) -> dict[str, float]:
    """Run the shop under one dispatching rule and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build_immediate_release_system(env=env, scenario=SHOP, priority_policies=rule)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'rule':<8}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}")
    for name, rule in RULES.items():
        k = run(rule)
        print(
            f"{name:<8}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}"
        )


if __name__ == "__main__":
    main()
