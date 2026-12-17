<p align="center">
  <img src="https://raw.githubusercontent.com/dmezzogori/simulatte/main/docs/assets/logo.png" alt="Simulatte" width="200">
</p>

# Simulatte

[![PyPI](https://img.shields.io/pypi/v/simulatte)](https://pypi.org/project/simulatte/)
[![Python](https://img.shields.io/pypi/pyversions/simulatte)](https://pypi.org/project/simulatte/)
[![License](https://img.shields.io/pypi/l/simulatte)](https://github.com/dmezzogori/simulatte/blob/main/LICENSE)
[![codecov](https://codecov.io/gh/dmezzogori/simulatte/graph/badge.svg)](https://codecov.io/gh/dmezzogori/simulatte)
[![Docs](https://img.shields.io/badge/docs-online-blue)](https://simulatte.dev)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21027366.svg)](https://doi.org/10.5281/zenodo.21027366)

Discrete-event simulation framework for production planning and control and intralogistics, built on [SimPy](https://simpy.readthedocs.io/).

<p align="center">
  <a href="https://simulatte.dev/#intro-video">
    <img src="https://raw.githubusercontent.com/dmezzogori/simulatte/main/docs/assets/video/poster-play.jpg" alt="Watch Simulatte in 60 seconds" width="640">
  </a>
  <br>
  <em>Simulatte in 60 seconds. Click to watch on simulatte.dev.</em>
</p>

> **Note:** Simulatte is under active development. All APIs — including those outside `simulatte.experimental` — should be considered unstable and may change between releases without prior deprecation. Pin your dependency to a specific version if you need stability.

---

## What is Simulatte?

Simulatte is a Python library for discrete-event simulation of production planning and control and of intralogistics. You use it to compare the policies that run a factory, on the same demand and the same seeds:

- **Production control.** Job shops and flow shops with stochastic arrivals, release policies that hold jobs in a pre-shop pool, and dispatching rules at the machines.
- **Intralogistics.** Pallets moved between buffers, racks, staging areas and docks by fleets of AGVs (automated guided vehicles), with dispatching, charging and traffic control that you choose or write.
- **The plant warehouse.** A complete finished-goods warehouse, from production lines to trucks, made to compare policies as a benchmark.
- **Studio.** A viewer in your browser that replays a recorded run on a map, with its events and KPIs.
- **Experiments.** Replications of several configurations, on your machine or on remote workers, reported with confidence intervals and paired differences.

<p align="center">
  <img src="https://raw.githubusercontent.com/dmezzogori/simulatte/main/docs/assets/studio-plant-mini.png" alt="Studio showing a small plant warehouse: the map with a rack, two staging areas and a truck at the dock, and the Overview panel listing vehicles, orders and facilities" width="800">
  <br>
  <em>A small plant warehouse (<code>examples/plant_mini.py</code>), replayed in Studio.</em>
</p>

---

## Features

### Job-Shop Scheduling
- Multi-server routing with configurable processing times
- Due dates and tardiness tracking
- Queue time and utilization metrics per server

### Release Control
- **Pre-Shop Pool (PSP)** for workload-based job release
- Built-in policies: Immediate Release, LumsCor, SLAR, SLAR-Limit, DRACO, ConWIP, and Continuous Release
- Event callbacks (`psp.on_arrival`, `shopfloor.on_processing_end`) and composable triggers
- Starvation avoidance mechanisms

### Extensibility
- **Operation hooks**: sync or generator-based, before/after processing (e.g., setup times, dispatching)
- **Event callbacks**: `on_processing_end`, `on_job_finished`, `on_arrival` for reactive logic
- **Dispatcher protocol**: one-call wiring of multi-event controllers via `attach_dispatcher()`
- **WIP strategies**: Standard and Corrected workload estimation
- **Custom collectors**: subclass `Collector` to compute your own metrics from events on the event bus

### Time-Series Analysis
- Built-in collectors for WIP, throughput, job count, lateness
- Matplotlib integration: `plot_wip()`, `plot_throughput()`, `plot_lateness()`
- Window-aware KPIs (`ShopFloorKPIs`, `FleetKPIs`, `TrafficKPIs`) with a configurable warm-up

### Reinforcement Learning Integration *(experimental)*
- **Gymnasium wrapper** ([`SimulatteEnv`](https://simulatte.dev/guides/reinforcement-learning/)): subclass a single ABC to turn any simulation into a Gymnasium environment (`from simulatte.experimental.gymnasium import SimulatteEnv`)
- Can be used with Stable-Baselines3, CleanRL, and other Gymnasium-compatible RL libraries
- Built-in lifecycle guards, seeding support, and resource cleanup

### Intralogistics
- **Pallets** as individual objects held in positions of **holders** (`Buffer`, with an endless source or sink); a **mission** moves one pallet with one vehicle, and conservation is checked at every event
- **AGV fleet** (`Fleet`) with trapezoidal speed profiles, battery lifecycle, parking areas and charging stations with a first-in-first-out queue; vehicles do no energy planning, and an emptied battery ends the run with a typed `RunFailure`
- **Coordinator and decision slots**: a `Coordinator` asks a `Controller` of three slots (dispatch, rest, charging) at the end of each instant, validates every decision and applies it; stock slots `NearestIdle`, `RoundRobin`, `StayInPlace`, `NearestParking`, `ThresholdThenFull` and `EnergyAware`, or your own
- Traffic control: free flow by default, or `ReservationController` with claims on nodes, lane segments, zones and corridors, deadlock detection and resolution (`StandardTrafficPolicy`) or none (`WaitOnly`), give-ups with retry delays, and vehicles that pass nodes at speed
- Routers by distance (default), by travel time (`FastestRouter`) or by congestion (`CongestionAwareRouter`, a heuristic)
- Window-aware KPIs (`FleetKPIs`, `TrafficKPIs`: time by vehicle state, missions, mission times, energy, waits and deadlocks) and time series with `plot_fleet_utilization()`, `plot_throughput()`, `plot_open_requests()` and `plot_buffer_fill()`
- Ten progressive [examples](https://github.com/dmezzogori/simulatte/tree/main/examples): simple setup, manufacturing plant floor, multi-buffer distribution hub, traffic control on a two-way corridor, holder components (a stand, a rack, a staging area and a dock with trucks), and five plant warehouse examples, from a mini warehouse that records its run for Studio to a realistic plant of 1,080 rack slots and 22 vehicles

### Plant warehouse
The finished-goods warehouse of a production plant, built on the layers above: production lines that deliver pallets, a block of racks, staging areas, docks with trucks and three fleets of AGVs, with a built-in demand generator, named reference policies for every decision slot (area assignment, storage, retrieval, missions, rest, charging and traffic) and the plant's own KPIs. It is a first version of a benchmark: it exists to compare the policies that fill those slots, the reference ones or your own, on the same plant, the same demand and the same seeds, and to report the comparison as replication-level KPIs with confidence intervals and paired differences. Start with the [overview](https://simulatte.dev/plant/), which runs a first plant, and the [tutorial](https://simulatte.dev/plant/tutorial/), which goes from a configuration to a compared experiment.

### Events, Traces and Logging
- Typed events with state deltas for every component (Server, ShopFloor, Router, Buffer, pallets, missions, AGV, traffic, charging), delivered on a per-environment event bus
- Per-environment RNG streams derived from the seed, a semantic digest and a run manifest for reproducibility
- `TraceRecorder` writes a run to a seekable trace file; `Trace` replays, seeks and verifies it
- Log sinks: text or JSON output, SQLite, and a queryable in-memory history with filtering by component, level, time range

### Multi-Run Experiments
- **Runner** class for stochastic experiments across multiple seeds
- Automatic seed management for reproducibility
- Parallel execution with multiprocessing support
- Progress bars via tqdm

---

## Installation

Simulatte requires Python 3.12 or later and `simpy>=4.1.2`.

```bash
pip install simulatte
```

or with [uv](https://docs.astral.sh/uv/):

```bash
uv init --bare   # `uv add` needs a project: this makes a pyproject.toml, skip it in an existing one
uv add simulatte
```

The base install includes production and intralogistics simulation, collectors, traces, and `Runner`.
Plotting, reinforcement learning and Studio are optional:

```bash
pip install "simulatte[plot]"    # Collector plot_* methods and plotting examples
pip install "simulatte[rl]"      # Experimental SimulatteEnv Gymnasium wrapper
pip install "simulatte[studio]"  # Studio: the trace viewer (simulatte view) and the local server (simulatte studio)
pip install "simulatte[all]"     # All three integrations
```

With uv, use `uv add "simulatte[plot]"`, `uv add "simulatte[rl]"`, `uv add "simulatte[studio]"`, or `uv add "simulatte[all]"`.
Collecting time series and KPIs does not require plotting dependencies.

---

## Quick Start

A shop of six machines with stochastic arrivals, run for 1,000 time units:

```python
from simulatte import Environment
from simulatte.builders import build_immediate_release_system

env = Environment(seed=7)
system = build_immediate_release_system(env=env)
env.run(until=1000)

print(f"jobs completed: {len(system.shop_floor.jobs_done)}")
for server in system.servers:
    print(f"{server.id}: utilization {server.utilization_rate:.1%}")
```

```text
jobs completed: 1552
wc-0: utilization 89.8%
wc-1: utilization 87.5%
wc-2: utilization 92.3%
wc-3: utilization 92.3%
wc-4: utilization 88.3%
wc-5: utilization 89.6%
```

The [Quickstart](https://simulatte.dev/introduction/quickstart/) builds on this: it adds a release policy and KPIs, runs several seeds, and opens a recorded run in Studio.

---

## AI Coding Agent Skills

Simulatte ships two skills for AI coding agents (Claude Code, Cursor, Windsurf and others that read `SKILL.md`): instructions that help an agent write correct Simulatte models, from choosing a release policy to diagnosing a failed fleet run.

Install one or both with the [Skills CLI](https://github.com/vercel-labs/skills):

```bash
# production control: job shops, release policies, dispatching
npx skills add https://github.com/dmezzogori/simulatte/tree/main/skills/simulatte-dev

# intralogistics: pallets, AGV fleets, the plant warehouse
npx skills add https://github.com/dmezzogori/simulatte/tree/main/skills/simulatte-intralogistics
```

An agent loads a skill by itself when your request or your code concerns Simulatte. You can also ask for one by its name, `simulatte:dev` or `simulatte-intralogistics`. [Agent skills](https://simulatte.dev/development/agent-skill/) says what each covers.

---

## Documentation

Full documentation is available at [simulatte.dev](https://simulatte.dev): start with the [Quickstart](https://simulatte.dev/introduction/quickstart/), or with the overview of [production control](https://simulatte.dev/guides/production-planning/), [intralogistics](https://simulatte.dev/intralogistics/), the [plant warehouse](https://simulatte.dev/plant/) or [Studio](https://simulatte.dev/studio/).

---

## Citation

If you use Simulatte in your research, cite it through its [Zenodo record](https://doi.org/10.5281/zenodo.21027366). The DOI [`10.5281/zenodo.21027366`](https://doi.org/10.5281/zenodo.21027366) always resolves to the latest version. Each release also has a DOI of its own, listed on the record: cite that one to pin the version you ran.

```bibtex
@software{Mezzogori2026Simulatte,
  author  = {Mezzogori, Davide and Mercogliano, Nicola},
  title   = {{Simulatte}: A discrete-event simulation framework for production planning and control and intralogistics},
  year    = {2026},
  version = {0.19.0},
  doi     = {10.5281/zenodo.21027366},
  url     = {https://doi.org/10.5281/zenodo.21027366}
}
```

---

## Contributing

Contributions are welcome — please read [CONTRIBUTING.md](https://github.com/dmezzogori/simulatte/blob/main/CONTRIBUTING.md) for the workflow (branching, PR requirements, merge process).

---

## License

Simulatte is released under the [MIT License](https://github.com/dmezzogori/simulatte/blob/main/LICENSE).
