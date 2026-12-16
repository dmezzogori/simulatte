# Building and running a plant

`build_plant` turns a [configuration](configuration.md), a controller and a demand into a `Plant` in an
environment. This page is the reference for that call: what it checks and raises, the members of the `Plant` it
returns, and the rules a plant follows when an experiment runs it.

Read the [plant warehouse overview](../index.md) first: it builds and runs a first plant.

## The calls

```python
env = plant_environment(config)  # the seed run.seed, the KPI warm-up run.warm_up
plant = build_plant(env, config, controller=controller, demand=demand)
collectors = plant.attach_kpis()
plant.run()  # to plant.horizon = warm_up + observation_duration
```

The excerpt assumes a `controller` ([slots](slots.md#the-controller)) and a `demand`
([demand](demand.md#passing-a-demand)). `plant_environment(config, **kwargs)` passes its keyword arguments to
`Environment`.

## What `build_plant` checks

`build_plant` checks everything before it declares or creates anything:

| Raises | When |
|---|---|
| `ConfigError` | the configuration has an error |
| `TypeError`, `PreflightError` | a slot of the wrong kind, or a required slot left empty; see [preflight](slots.md#the-controller) |
| `ValueError` | the environment already has a coordinator; its KPI warm-up differs from `run.warm_up`; an entity of it has a name that the plant gives to a component, a node or a zone; a demand trace has other SKUs than the configuration |
| `RuntimeError` | the environment is already activated |
| `LayoutError` | the environment's layout already declares a network |

## The plant

`build_plant` then declares the network on `env.layout`, builds every component and returns a `Plant`:

| Member of `Plant` | Holds |
|---|---|
| `env`, `config`, `geometry`, `network` | the environment, the configuration and what [geometry](geometry.md) describes |
| `coordinator` | the plant's coordinator |
| `lines`, `stands`, `racks`, `areas`, `docks` | the components, in index order |
| `fleets` | the fleets by key: `A`, `B`, `C`, or `AB` and `C` |
| `parking`, `stations` | the parking areas and charging stations, by interface |
| `traffic_controller`, `router` | what the traffic and routing slots were built into |
| `horizon` | `warm_up + observation_duration` |
| `orders()` | the orders issued so far, by sequence |
| `fleet_of(role)` | the fleet that serves `"A"`, `"B"` or `"C"` |
| `demand_trace` | the [demand trace](demand.md#the-demand-trace) of the orders issued so far |
| `attach_kpis()` | attaches the [KPI collectors](kpis.md) |
| `run()` | runs the environment to the horizon |

To record the run for Studio, add a `TraceRecorder` to the environment before `build_plant` and close the
environment after `plant.run()`.

## A plant in an experiment

An [experiment](../../observe/experiments.md) runs a model function over configurations and replications. For a
plant these rules hold:

| Rule | Why |
|---|---|
| The configuration is a file, declared as an input: `@simulatte.model(..., inputs=("plant.json",))` | the file becomes part of every run, so a result records exactly which plant it ran |
| A parameter of the model that overrides a field is named by the field's path with `__` for each `.`: `energy__E_max` | a parameter name cannot hold a dot; `with_overrides` accepts both forms |
| The decorator's `warmup` equals `run.warm_up` | `build_plant` refuses an environment whose KPI warm-up differs from `run.warm_up` |
| The decorator's `horizon` equals `run.warm_up + run.observation_duration` | the plant's KPI window ends at that time |
| The model builds the plant in the environment it is given, attaches the KPIs and does not call `plant.run()` | the experiment runs the environment |
| `run.seed` is not read: replication `i` runs with the seed `base_seed + i` in every configuration | the configurations face the same demand at each index |
| Each successful replication publishes its demand trace, `demand-trace.jsonl`, and the results list its [hash](demand.md#the-demand-trace) | equal hashes show that two configurations faced the same orders |

A parameter's default is applied in every run, as an override of the file. Give a field a parameter only when the
experiment varies it.

[Run a plant experiment](../how-to/run-an-experiment.md) builds such a project step by step.
