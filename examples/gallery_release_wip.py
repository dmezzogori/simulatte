"""The two release policies that limit the number of jobs on the floor, compared on one seed.

ConWIP keeps at most a fixed number of jobs on the floor. DRACO takes release and dispatching as one decision
for each machine. Every run has the same seed, so both policies face the same jobs.

Run: python gallery_release_wip.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_conwip_system, build_draco_system
from simulatte.collectors import ShopFloorKPIs

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0

# Each row is a builder and the parameters of its policy.
POLICIES = {
    "ConWIP": (build_conwip_system, {"wip_cap": 18}),
    "DRACO": (build_draco_system, {"wip_target": 8, "loop_target": 4}),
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
    print(f"{'policy':<8}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}{'throughput':>12}")
    for name, (build, parameters) in POLICIES.items():
        k = run(build, **parameters)
        print(
            f"{name:<8}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
        )


if __name__ == "__main__":
    main()
