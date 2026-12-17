"""Four release policies that control the load of the machines, compared with a shop with no pool.

LUMS COR, SLAR, SLAR-Limit and continuous release hold arriving jobs in a pre-shop pool and release them by
the load of the machines or the urgency of the jobs. Every run has the same seed, so every policy faces the
same jobs.

Run: python gallery_release_workload.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import (
    build_continuous_release_system,
    build_immediate_release_system,
    build_lumscor_system,
    build_slar_limit_system,
    build_slar_system,
)
from simulatte.collectors import ShopFloorKPIs

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0

# Each row is a builder and the parameters of its policy.
POLICIES = {
    "immediate": (build_immediate_release_system, {}),
    "LUMS COR": (build_lumscor_system, {"check_timeout": 10.0, "wl_norm_level": 6.0, "allowance_factor": 2}),
    "SLAR": (build_slar_system, {"allowance_factor": 3.0}),
    "SLAR-Limit": (build_slar_limit_system, {"allowance_factor": 3.0, "wl_norm_level": 6.0}),
    "continuous": (build_continuous_release_system, {"wl_norm_level": 6.0, "allowance_factor": 2}),
}


def run(build, **parameters) -> dict[str, float]:
    """Run the default shop under one policy and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build(env=env, **parameters)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'policy':<12}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}{'throughput':>12}")
    for name, (build, parameters) in POLICIES.items():
        k = run(build, **parameters)
        print(
            f"{name:<12}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
        )


if __name__ == "__main__":
    main()
