# AI Coding Agent Skills

Simulatte ships two skills for AI coding agents — one for production planning simulations and one for intralogistics. When installed, the agent automatically knows how to choose policies, configure systems, avoid common pitfalls, and interpret results.

## Supported agents

The skills work with any agent that supports the [Vercel Skills](https://github.com/vercel-labs/skills) format, including:

- [Claude Code](https://claude.ai/code)
- Cursor
- Windsurf
- Any agent that reads SKILL.md files

## Installation

Install using the Vercel Skills CLI:

```bash
# Production planning (job-shop, release policies, dispatching)
npx skills add https://github.com/dmezzogori/simulatte/tree/main/skills/simulatte-dev

# Intralogistics (pallets, AGV fleets, material transport)
npx skills add https://github.com/dmezzogori/simulatte/tree/main/skills/simulatte-intralogistics
```

Install one or both depending on what you're building.

## Usage

Skills trigger automatically when the agent detects relevant imports or requests. You can also invoke them explicitly:

```
/simulatte:dev                    # production planning
/simulatte-intralogistics         # intralogistics
```

## simulatte:dev — Production Planning

Covers job-shop simulation with release control and dispatching:

- **Policy selection** — guidance on when to use Immediate Release, LumsCor, or SLAR, and which parameters to vary in experiments
- **Build workflow** — using builder functions for quick setup or manual composition for custom configurations
- **Custom dispatching** — writing priority policies (SPT, EDD, custom rules)
- **Operation hooks** — injecting setup times, breakdowns, or other logic before/after processing
- **Multi-run experiments** — configuring `Runner` with seeds, parallel execution, and result extraction
- **Result inspection** — accessing job-level, server-level, and shopfloor-level metrics, EMA and window-aware KPI collectors, and time-series plots
- **Events, traces and reproducibility** — subscribing to the event bus, named RNG streams, the semantic digest and run manifest, recording and reading traces, writing custom `Collector` subclasses
- **Gymnasium wrapper** — wrapping simulations as Gymnasium environments for RL training with `SimulatteEnv`
- **Common pitfalls** — generator hooks, absolute due dates, arrival rate semantics, opaque callables and the global `random` module, entity prefixes, and more

## simulatte-intralogistics — Pallet and AGV Simulation

Covers the `simulatte.intralogistics` subpackage:

- **Layout design** — constructing graphs with nodes and arcs (lengths, speed limits, passing lanes); avoiding common topology traps (one-way dead ends, placement deadlocks, single lanes without passing places)
- **Pallets, buffers and missions** — pallets and positions, `Buffer` as source or sink, a mission per pallet, the `Fleet` commands (`assign`, `revoke`, `replace_pallet`, `send`, `charge`) and the rules they check
- **Composition** — the manual sequence for a custom system: layout, buffers, vehicle type, fleet, coordinator and controller
- **Decision slots** — the dispatch, rest and charging slots (`NearestIdle`, `RoundRobin`, `StayInPlace`, `NearestParking`, `ThresholdThenFull`, `EnergyAware`), `Wait`, the view, writing your own slot, and invalid decisions
- **Traffic control and routing** — `FreeFlowController` versus `ReservationController`, vehicle length, zones, deadlocks, stuck waits and give-ups with retry delays, `WaitOnly` versus `StandardTrafficPolicy`, `TrafficKPIs`; `ShortestDistanceRouter`, `FastestRouter` and `CongestionAwareRouter`
- **Fleet configuration** — AGV types, trapezoidal speed profiles, battery lifecycle, managed time parameters (numbers and distributions) versus opaque callables
- **Battery and failures** — no energy planning in travels, `RunFailure` kinds (`invalid_decision`, `deadlock`, `battery_depleted`, `stalled`), sizing a battery against the slots' thresholds
- **Plant warehouse model** — `simulatte.intralogistics.plant`: `PlantConfig` and its JSON, `size`, `build_plant` and the preflight, the plant's slots and view, the built-in demand generator, the named reference policies, the demand and its trace, `PlantKPIs`, failures and the known limits of its traffic
- **Metrics and plots** — `FleetKPIs`, `TrafficKPIs` and `FleetTimeSeries` collectors on the event bus
- **Tracking and debugging** — missions and requests of a run, diagnosing a failed run from its diagnosis
- **Common pitfalls** — specific failure modes discovered during development, with fixes

## Skill structure

```
skills/
├── simulatte-dev/
│   ├── SKILL.md                        # Production planning guidance
│   └── references/
│       └── api-reference.md            # Core API signatures
└── simulatte-intralogistics/
    ├── SKILL.md                        # Intralogistics guidance
    └── references/
        └── api-reference.md            # Intralogistics API signatures
```

The agent loads `SKILL.md` when a skill triggers, and reads `api-reference.md` on demand for exact constructor signatures and parameter types.
