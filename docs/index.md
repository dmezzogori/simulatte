<figure>
  <img src="assets/logo.png" alt="Simulatte" width="200">
  <figcaption>
    <a href="https://github.com/dmezzogori/simulatte">GitHub</a> ·
    <a href="https://pypi.org/project/simulatte/">PyPI</a>
  </figcaption>
</figure>

# Simulatte

Simulatte is a Python library for discrete-event simulation of production planning and control and of
intralogistics, built on [SimPy](https://simpy.readthedocs.io/). You use it to compare the policies that run a
factory, on the same demand and the same seeds:

- **Production control.** Job shops and flow shops with stochastic arrivals, release policies that hold jobs in a
  pre-shop pool, and dispatching rules at the machines.
- **Intralogistics.** Pallets moved between buffers, racks, staging areas and docks by fleets of AGVs (automated
  guided vehicles), with dispatching, charging and traffic control that you choose or write.
- **The plant warehouse.** A complete finished-goods warehouse, from production lines to trucks, made to compare
  policies as a benchmark.
- **Studio.** A viewer in your browser that replays a recorded run on a map, with its events and KPIs.
- **Experiments.** Replications of several configurations, on your machine or on remote workers, reported with
  confidence intervals and paired differences.

This page shows what a model looks like and where each task is documented. To write your first model, go to the
[Quickstart](introduction/quickstart.md).

## A recorded run in Studio

<!-- Figure: examples/plant_mini.py as it is (seed 0, the configuration's own); `simulatte view plant_mini.simtrace`,
     window 1280 x 800, timeline at t = 2,240 s, Overview tab and vehicle B-1 selected. It is the map and the top
     of the panel cut from assets/studio/viewer-plant.png, which scripts/docs/studio_screenshots.mjs captures. -->
![Studio showing a small plant warehouse: a production line, a rack, two staging areas and a dock on the map, two vehicles carrying pallets, the route of the selected one, and the Overview panel listing vehicles and orders](assets/studio-plant-mini.png)

A small plant warehouse, replayed in Studio. The map shows the rack, the staging areas and the truck at the dock,
with the route of the selected vehicle; the panel on the right lists what every vehicle is doing and the state
of each order.

## A first model

A shop of six machines with stochastic arrivals, run for 1,000 time units. Press **Run** to execute it in your
browser.

```python { .run }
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

The [Quickstart](introduction/quickstart.md) builds on this: it adds a release policy and KPIs, runs several
seeds, and opens a recorded run in Studio.

## I want to...

| I want to... | Go to |
|---|---|
| install Simulatte | [Installation](introduction/installation.md) |
| write and run a first model | [Quickstart](introduction/quickstart.md) |
| understand how the parts fit together | [Concepts](introduction/concepts.md) |
| model a job shop with release control and dispatching rules | [Production control](guides/production-planning.md) |
| compare release policies | [Comparing release policies](tutorials/comparing-release-policies.md) |
| try a release rule of my own | [Write a release rule](production/write-a-release-rule.md) |
| move pallets with a fleet of AGVs | [Intralogistics](intralogistics/index.md) |
| build an AGV model step by step | [The intralogistics tutorial](intralogistics/tutorial/network-and-buffers.md) |
| write my own dispatching, rest or charging decisions | [Write a decision slot](intralogistics/how-to/write-a-decision-slot.md) |
| draw a transport network and place facilities on it | [Declare a network and place facilities](intralogistics/how-to/declare-a-network.md) |
| make vehicles wait for one another | [Enable traffic control](intralogistics/how-to/enable-traffic-control.md) |
| find out why a run failed | [Diagnose a RunFailure](intralogistics/how-to/diagnose-a-run-failure.md) |
| benchmark warehouse policies on a complete plant | [The plant warehouse](plant/index.md) |
| write a policy for the plant | [The plant tutorial](plant/tutorial.md) |
| measure KPIs | [Events and KPIs](observe/events-and-kpis.md) |
| record a run and read it back | [Record and replay a trace](observe/traces.md) |
| watch a recorded run in my browser | [Studio quickstart](studio/index.md) |
| read the map that Studio draws | [Reading the map](studio/reading-the-map.md) |
| run replications and compare configurations | [Experiments and comparisons](observe/experiments.md) |
| run an experiment on other machines | [Remote workers](observe/remote-workers.md) |
| look up a class or a function | [API reference](api/index.md) |
| look up an event or a command | [Event catalogue](reference/events.md), [Command line](reference/cli.md) |
| move my code to a newer version | [Upgrading](development/upgrading.md) |
| get help from an AI coding agent | [Agent skills](development/agent-skill.md) |
| contribute | [Contributing](development/contributing.md) |

## Simulatte in 60 seconds

<video id="intro-video" controls preload="metadata" playsinline poster="assets/video/poster.jpg" style="width: 100%; border-radius: 8px;">
  <source src="assets/video/simulatte-promo.mp4" type="video/mp4">
  <track kind="captions" src="assets/video/simulatte-promo.en.vtt" srclang="en" label="English">
  Simulatte in 60 seconds: <a href="assets/video/simulatte-promo.mp4">download the video</a>.
</video>

## Citing Simulatte

If you use Simulatte in your research, cite it through its
[Zenodo record](https://doi.org/10.5281/zenodo.21027366). The DOI
[`10.5281/zenodo.21027366`](https://doi.org/10.5281/zenodo.21027366) always resolves to the latest version. Each
release also has a DOI of its own, listed on the record: cite that one to pin the version you ran.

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
