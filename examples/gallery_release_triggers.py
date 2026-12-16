"""Two minimal release rules compared with a shop with no pool, on one seed.

The starvation rule releases a job when its first machine is idle; a builder of the library makes its shop.
The periodic rule releases the whole pool every ten time units; this script builds its shop by hand and
starts the rule with periodic_trigger.

Run: python gallery_release_triggers.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_immediate_release_system, build_starvation_avoidance_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.distributions import Exponential, TruncatedErlang, Uniform, pure_job_shop_routing
from simulatte.policies.triggers import periodic_trigger
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.scenario import Scenario
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor
from simulatte.typing import BuiltSystem

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0
N_MACHINES = 6
# The arrival rate of the default scenario, which the two builders use.
ARRIVAL_RATE = Scenario().resolved_arrival_rate()


def build_periodic_release_system(env: Environment, interval: float = 10.0) -> BuiltSystem:
    """Build the default shop with a pool that is emptied every `interval` time units.

    The machines, the shop floor, the pool and the router have the names the builders give them. The random
    streams are named after those names, so this shop draws the same jobs as the two built by the library.
    """
    shop_floor = ShopFloor(env=env, name="shopfloor")
    machines = tuple(Server(env=env, capacity=1, shopfloor=shop_floor, name=f"wc-{i}") for i in range(N_MACHINES))
    pool = PreShopPool(env=env, shopfloor=shop_floor, name="psp")
    router = Router(
        env=env,
        name="router",
        shopfloor=shop_floor,
        servers=machines,
        psp=pool,
        inter_arrival_distribution=Exponential(ARRIVAL_RATE),
        sku_distributions={"F1": 1},
        sku_routings={"F1": pure_job_shop_routing(machines)},
        sku_service_times={"F1": {m: TruncatedErlang(rate=2.0, shape=2, max_value=4.0) for m in machines}},
        due_date_offset_distribution={"F1": Uniform(30, 45)},
    )

    def release_all(pool: PreShopPool) -> None:
        for job in list(pool.jobs):
            pool.release(job)

    env.process(periodic_trigger(pool, interval, release_all))
    return BuiltSystem(psp=pool, servers=machines, shop_floor=shop_floor, router=router, policy=None)


SYSTEMS = {
    "immediate": build_immediate_release_system,
    "starvation": build_starvation_avoidance_system,
    "periodic": build_periodic_release_system,
}


def run(build) -> dict[str, float]:
    """Run the default shop under one rule and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build(env=env)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'rule':<12}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}{'throughput':>12}")
    for name, build in SYSTEMS.items():
        k = run(build)
        print(
            f"{name:<12}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
        )


if __name__ == "__main__":
    main()
