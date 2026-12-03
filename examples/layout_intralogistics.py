"""Run the five-node builder through the layout's deferred handle binding.

Run with: uv run --all-extras python examples/layout_intralogistics.py
intralogistics_simple.py builds the same system and never mentions the layout; this example reads env.layout first
and prepares it before the run.
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.intralogistics import FleetKPIs
from simulatte.intralogistics.builders import build_simple_system


def main() -> None:
    with Environment(seed=17) as env:
        layout = env.layout
        system = build_simple_system(env)
        assert system.graph == layout.graph()
        kpis = FleetKPIs(system.fleet).attach(env)
        requests = [system.transfer() for _ in range(4)]

        # Constructors and requests above use handles. Preparation resolves all
        # endpoints without advancing time or assigning the open requests.
        layout.prepare()
        print("Layout-backed intralogistics example")
        print(f"Prepared at time: {env.now}")
        print(f"Layout nodes: {len(system.fleet.graph.nodes)}")
        print(f"AGVs: {', '.join(agv.id for agv in system.agvs)}")
        print(f"Destination: {system.sink.node.id}")
        env.run(until=120)
        completed = sum(request.mission is not None and not request.mission.live for request in requests)
        print(f"Completed transfers: {completed}/{len(requests)}")
        print(f"WH-A pallets: {len(system.source.pallets())}")
        print(f"WH-B pallets: {len(system.sink.pallets())}")
        print(f"Mission time: {kpis.scalars()['fleet/mission_time']:.2f}")


if __name__ == "__main__":
    main()
