# Site map and routing

The navigation in `zensical.toml` has these sections, in this order. Inside a section, pages are typed (overview,
tutorial, how-to, explanation, reference) and the navigation groups them by type once a section has more than a
few pages. A writer edits the block of their own section in `zensical.toml` (see "Moving and splitting pages" in
the skill).

## Sections

**Home.** What Simulatte does in five lines (production control, intralogistics, the plant benchmark, Studio,
experiments), a Studio screenshot, a task map ("I want to..."), the citation with the current version.

**Get started.** Installation (short; Windows and PyPy linked, not inlined). Quickstart: a shop with stochastic
arrivals and a release policy, its KPIs, then a recorded run opened in Studio. Concepts: the architecture in brief.

**Production control.** Overview. Tutorials: first shop, release control and dispatching, comparing policies,
extending the shop floor, many seeds with `Runner`. Galleries: the runnable example pages. Troubleshooting.

**Intralogistics.** Overview with `build_simple_system`. A tutorial series that grows one model: network and
buffers, fleet and dispatch, parking and rest, your own dispatch slot, charging, traffic control, KPIs. How-tos:
write a slot, add charging, enable traffic control and design the layout for it, choose a router, read KPIs,
diagnose a `RunFailure`, the holders (stand, rack, staging area, dock). Explanation: pallets, holders and missions;
the decision round; the traffic model with drawings; layouts and networks. Reference: view queries, triggers,
decisions and rule names, holder fields, KPIs, recorded state, placement rules, known limits. Examples, one page
each.

**Plant warehouse.** Overview: what it is, who it is for, a figure of the plant, the first plant. Tutorial from an
empty file: run, read KPIs, swap a named policy, write a retrieval policy, compare over replications. How-tos:
write a decision slot, size a plant, demand of your own and traces, batteries and charging, detect a standstill.
Reference: configuration, geometry and node ids, fixed rules, slots and triggers, `PlantView`, policy registry,
KPIs, failures, reference configurations, known limits. Explanation: why deadlocks happen and which traffic policy
to choose.

**Observe and experiment.** Events and KPIs; record and replay a trace; reproducibility (seeds, digest, manifest);
logging; experiments and comparisons; remote workers; writing components that emit events.

**Studio.** Quickstart (record, `simulatte view`); reading the map; running a model (`@simulatte.model`,
`simulatte run`, `simulatte studio`); experiments and comparisons in Studio; exporting; giving the map sizes and
positions.

**Reference.** API (members shown, split by subsystem); event catalogue; command line.

**Project.** Contributing; Studio development (renderer, protocol, checks); agent skills; changelog; upgrading;
PyPy; Windows; reinforcement learning (experimental).

## Routing: this content goes there

Ask what the reader would be doing when they need the sentence, and put it on the page for that.

| Content | Goes to |
|---------|---------|
| What a subsystem is and whether to use it | its section's overview |
| A first complete program | the overview (small) or the first tutorial |
| "How do I ..." with one answer | a how-to of that section |
| Why the model behaves as it does (the decision round, deadlocks) | an explanation page |
| A rule, a default, a formula, a field, a rule name, a KPI definition | the section's reference, once; other pages link |
| A table of slots, triggers, queries, policies, events | reference |
| A limit the user can meet, and what to do about it | the section's "known limits" reference, with one figure and the `benchmarks/` script |
| A whole example script with commentary | a page of its own under the section's examples |
| What you see and click in Studio | the Studio section |
| How Studio is built (renderer, protocol, caches, browser checks) | Project, Studio development |
| The command line: commands, options, exit codes | Reference, command line |
| An event's name, fields and when it is emitted | Reference, event catalogue |
| What a name of the API does, its arguments and return | its docstring |
| Platform notes (Windows, PyPy) | Project or the installation page's links, not the main flow |
| What changed in a version | `CHANGELOG.md` (shown as the changelog page) |
| What a user must change when upgrading | the upgrading note |

## Content that does not go on the site

| Content | Goes to |
|---------|---------|
| Why the code is written as it is | a comment beside the code, in plain words |
| A design under discussion, a plan of work | `specs/`, `plans/` on the feature branch, removed before the merge |
| Acceptance evidence: run counts, seeds, timings, machines, commit hashes | the pull request's description |
| How to reproduce a measurement | a script under `benchmarks/` and its own `--help` or header |
| A rule the tests pin | the test, with a name and a comment that say the rule |
| Release steps, CI details, repository conventions | `CLAUDE.md`, `CONTRIBUTING.md` |
| How a contributor checks a change to Studio | Project, Studio development (the commands), `CONTRIBUTING.md` |
| Something that was true of an earlier version only | nowhere on the site; the changelog has it already |

## Where the present pages sit

During the refactor each present page keeps its path and sits in the section where most of its content will end.
A worker splits it into typed pages there, and the old path becomes a redirect stub to the page that took over its
main subject.

| Present page | Section | It becomes |
|--------------|---------|------------|
| `index.md` | Home | the new home page |
| `introduction/installation.md`, `basic-usage.md`, `architecture.md` | Get started | Installation, Quickstart, Concepts |
| `guides/production-planning.md` | Production control | the overview |
| `tutorials/basic-manufacturing-system.md`, `release-control-and-dispatching.md`, `comparing-release-policies.md`, `shopfloor-extensibility.md`, `multi-run-experiments.md` | Production control | its tutorials |
| `examples/index.md` and the seven gallery pages | Production control | its galleries |
| `guides/troubleshooting.md` | Production control | its troubleshooting |
| `guides/intralogistics.md`, `pallets-and-missions.md`, `decisions.md`, `layout.md` | Intralogistics | overview, how-tos, explanation and reference |
| `tutorials/building-an-agv-system.md` | Intralogistics | the start of the tutorial series |
| `examples/intralogistics.md` | Intralogistics | one page per example; the plant examples go to Plant warehouse |
| `guides/plant.md`, `tutorials/plant-warehouse.md` | Plant warehouse | overview, tutorial, how-tos, reference, explanation |
| `guides/events-and-traces.md`, `tutorials/logging.md`, `guides/experiments.md`, `guides/remote-workers.md` | Observe and experiment | its pages; the event tables go to Reference |
| `guides/studio-map.md` | Studio | reading the map; giving the map sizes and positions |
| `development/studio.md` | Project | Studio development; its user parts move to the Studio section |
| `api/*.md` | Reference | the API pages |
| `development/contributing.md`, `agent-skill.md`, `changelog.md` | Project | the same |
| `running-on-pypy.md` | Project | PyPy |
| `guides/reinforcement-learning.md`, `tutorials/gymnasium-wrapper.md` | Project | reinforcement learning (experimental) |
| `guides/index.md`, `tutorials/index.md` | none | removed; their sections no longer exist. They are built and reachable until then |
