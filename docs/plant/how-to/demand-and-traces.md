# Use your own demand and demand traces

This page gives a plant orders from a generator of your own, records the orders of a run in a demand trace, and
replays the trace in a second run. After it you can run a plant on any stream of orders and give two runs
exactly the same demand.

You should have done the [tutorial](../tutorial.md).

## The three forms of demand

`build_plant(env, config, controller=, demand=)` takes the demand in one of three forms:

- `builtin_demand()`, the plant's generator, which draws orders as the configuration describes;
- a **factory** of your own, called once at the start of the run, that returns a generator;
- a **`DemandTrace`**, a recorded list of orders, issued as recorded.

## Steps

1. **Write a generator.** It has a `name`, and a method `next_order()` that returns the next `Order`, or `None`
   to end the demand. The plant asks for the first order at the start and for the next one each time an order
   is issued. Declare `quantity` when every order has the same number of pallets.
2. **Build each order.** An `Order` is `(sequence, issue, composition, appointment, deviation, deadline)`: its
   number from 1, the time it is issued, its `(SKU, quantity)` pairs, the time its truck is due, how much later
   than that the truck arrives, and the time by which the truck must be loaded.
3. **Draw from the context's streams.** The factory receives a `DemandContext`: `context.skus` are the SKU ids,
   `context.k` is the production lead `k`, and `context.stream(name)` is a random stream of the run's seed. A
   class whose constructor takes the context is a factory: pass the class itself as `demand`.
4. **Record the trace.** Every run keeps the orders it issued in `plant.demand_trace`. `trace.write(path)`
   saves them, and `trace.sha256` is a hash of the orders that identifies the demand.
5. **Replay it.** Pass `DemandTrace.read(path)` as the `demand` of another run. That run calls no generator
   and issues the recorded orders at their times.

The program records the orders of a run with one retrieval policy and replays them with another:

```python
from pathlib import Path

from simulatte.intralogistics.plant import (
    DemandTrace,
    Order,
    build_plant,
    plant_controller,
    plant_environment,
    sr01_config,
)


class Rush:
    """Orders of 4 S1 and 2 S2: one every 300 s in the first half hour, then one every 900 s."""

    name = "rush"  # names the generator in a DemandError
    quantity = 6  # the size the plant checks every order against

    def __init__(self, context):
        self.skus, self.k = context.skus, context.k
        self.jitter = context.stream("jitter")  # the environment's stream `demand.jitter`
        self.issue, self.sequence = 0.0, 0

    def next_order(self):
        self.issue += (300 if self.issue < 1800 else 900) + self.jitter.uniform(-60, 60)
        self.sequence += 1
        appointment = self.issue + self.k + 600
        composition = ((self.skus[0], 4), (self.skus[1], 2))
        return Order(self.sequence, self.issue, composition, appointment, 0.0, appointment + 600)


def run(demand, retrieval):
    config = sr01_config().replace("run.observation_duration", 2 * 3600)
    controller = plant_controller(
        area_assignment="AssignAtRetrievalStart",
        storage="RandomNearestSlot",
        retrieval=retrieval,
        missions_ab="OldestRequestNearestVehicle",
        missions_c="ByAssignmentNearestVehicle",
        rest="NearestParking",
        traffic="WaitOnly",
        routing="ShortestDistanceRouter",
    )
    plant = build_plant(plant_environment(config), config, controller=controller, demand=demand)
    collectors = plant.attach_kpis()
    plant.run()
    return plant.demand_trace, collectors.plant.scalars()


# 1. A run with the generator. The plant records the orders it issued.
recorded, first = run(Rush, "FifoPallet")
path = Path("demand-trace.jsonl")
recorded.write(path)
print(f"recorded {len(recorded.orders)} orders, {recorded.sha256[:23]}...")

# 2. A run of another policy on the recorded orders. No generator is called.
replayed, second = run(DemandTrace.read(path), "NearestPallet")
print(f"replayed {len(replayed.orders)} orders, the same demand: {replayed.sha256 == recorded.sha256}")
for name in ("orders_due_completed", "late_share", "b_mission_time_mean"):
    print(f"{name}: {first[f'coordinator/{name}']:.2f} and {second[f'coordinator/{name}']:.2f}")
```

```text
recorded 12 orders, sha256:50363387daa6a024...
replayed 12 orders, the same demand: True
orders_due_completed: 10.00 and 10.00
late_share: 0.00 and 0.00
b_mission_time_mean: 55.15 and 52.37
```

This block has no Run button, because it writes a file.

The two hashes are equal: both runs faced the same twelve orders, so the 2.8 s between the two mean mission
times come from the retrieval policy.

## What the plant checks in an order

The plant checks every order when it issues it. Among the conditions: each issue is later than the one before,
the appointment is at least `k` after the issue, and the deadline is not before the appointment. An order that
breaks one stops the run with a `DemandError` that names the generator, the order and the condition. A
`DemandError` is an error of your generator, not a `RunFailure` of the plant.
[The checks at the issue](../reference/demand.md#the-checks-at-the-issue) lists every condition, and
[The demand trace](../reference/demand.md#the-demand-trace) gives the format of the trace file.

## When to use a trace

- **To compare policies on one demand**, as above. Two runs with the same seed and the same generator also face
  the same orders; a trace makes it certain and lets you check it by the hash.
- **To repeat a study on another machine.** A generator that draws random numbers can give different orders on
  another platform, where the maths library rounds differently. A trace is the same bytes everywhere. Publish
  the hash with your results.
- **To run recorded orders**, from a real plant for instance: build the `Order`s and a
  `DemandTrace(skus, orders)` yourself.

A trace holds the orders issued before the end of its run. Replayed in a longer run it issues those orders and
nothing after them.

In an [experiment](run-an-experiment.md) each replication publishes its demand trace, and the results list the
hashes by replication.
