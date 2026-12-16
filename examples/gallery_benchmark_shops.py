"""The three benchmark shops compared on one seed.

A pure job shop, a general flow shop and a pure flow shop, each with six machines loaded to the same target
utilization and no release policy. The shops differ only in the routing of their jobs.

Run: python gallery_benchmark_shops.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario

SEED = 42
WARMUP = 200.0
UNTIL = 2200.0

SHOPS = {
    "pure job shop": Scenario.pure_job_shop(),
    "general flow shop": Scenario.general_flow_shop(),
    "pure flow shop": Scenario.pure_flow_shop(),
}


def run(scenario: Scenario) -> dict[str, float]:
    """Run one shop with no pool and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build_immediate_release_system(env=env, scenario=scenario)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'shop':<19}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'throughput':>12}{'utilization':>13}")
    for name, scenario in SHOPS.items():
        k = run(scenario)
        print(
            f"{name:<19}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['throughput']:>12.3f}{k['utilization']:>13.3f}"
        )


if __name__ == "__main__":
    main()
