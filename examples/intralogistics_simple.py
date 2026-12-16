from __future__ import annotations

import math

from simulatte.environment import Environment
from simulatte.intralogistics import SKU, MissionState
from simulatte.intralogistics.builders import build_simple_system


def fmt_time(value: float | None) -> str:
    return "-" if value is None else f"{value:6.1f}"


def main() -> None:
    with Environment(seed=0) as env:
        # The builder declares its five-node line on the environment's layout and builds everything on handles: a
        # source buffer WH-A, a sink buffer WH-B, a fleet of two vehicles and the coordinator that dispatches them.
        system = build_simple_system(env)

        sku = SKU("A", weight=1.0, volume=0.1)

        # Four transfers of one pallet each from WH-A to WH-B: transport requests the coordinator's dispatch slot
        # assigns to the vehicles.
        requests = [system.transfer(sku) for _ in range(4)]

        env.run(until=120.0)

        missions = [request.mission for request in requests]
        completed = sum(mission is not None and mission.state is MissionState.CONCLUDED for mission in missions)

        print("Simple intralogistics example")
        print(f"Layout nodes: {len(system.fleet.graph.nodes)}")
        print(f"AGVs: {len(system.agvs)}")
        print(f"Simulation time: {env.now:.1f}")
        print(f"Completed transfers: {completed}/{len(requests)}")
        print()
        print(f"WH-A pallets of {sku.id}: {len(system.source.pallets(sku))} (a source refills each position)")
        print(f"WH-B pallets received: {completed} (a sink removes each pallet)")
        print()
        print("transfer pallet    state      confirm   pick   drop agv")
        for idx, (request, mission) in enumerate(zip(requests, missions, strict=True), start=1):
            state = "open" if mission is None else mission.state.value
            print(
                f"{idx:>8} {request.pallet.id:<9} {state:<10}"
                f" {fmt_time(None if mission is None else mission.confirmed_at)}"
                f" {fmt_time(None if mission is None else mission.picked_up_at)}"
                f" {fmt_time(None if mission is None else mission.dropped_off_at)}"
                f" {'-' if mission is None else mission.agv.id}"
            )

        print()
        utilization = math.fsum(agv.utilization() for agv in system.agvs) / len(system.agvs)
        print(f"Fleet utilization: {utilization:.1%}")
        for agv in system.agvs:
            level = agv.battery_level_now()
            battery = "-" if level is None or agv.battery is None else f"{level / agv.battery.capacity:.1%}"
            print(f"{agv.id}: state={agv.state.name}, battery={battery}, node={agv.current_node.id}")


if __name__ == "__main__":
    main()
