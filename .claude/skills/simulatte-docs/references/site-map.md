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

**Production control.** Overview. Tutorials, a series on one shop: build a shop by hand, release control and
dispatching, extend the shop floor, comparing release policies, many seeds with `Runner`. Galleries: the runnable
example pages. Reference. Troubleshooting.

**Intralogistics.** Overview with `build_simple_system`. A tutorial series that grows one model: network and
buffers, fleet and dispatch, parking and rest, your own dispatch slot, charging, traffic control, KPIs. How-tos:
write a slot, add charging, enable traffic control and design the layout for it, choose a router, read KPIs,
diagnose a `RunFailure`, the holders (stand, rack, staging area, dock). Explanation: pallets, holders and missions;
the decision round; the traffic model with drawings; layouts and networks. Reference: view queries, triggers,
decisions and rule names, holder fields, KPIs, recorded state, placement rules, known limits. Examples, one page
each.

**Plant warehouse.** Overview: what it is, who it is for, a figure of the plant, the first plant. Tutorial from an
empty file: run, read KPIs, swap a named policy, write a retrieval policy, compare over replications. How-tos:
write a decision slot, size a plant, demand of your own and traces, batteries and charging, run an experiment,
detect a standstill. Explanation: why deadlocks happen and which traffic policy to choose. Reference:
configuration, sizing, geometry and node ids, fixed rules, slots and triggers, `PlantView`, policy registry,
demand, KPIs, failures, reference plants, known limits. Examples, one page each.

**Observe and experiment.** Events and KPIs; KPI declarations and the `Collector` class (reference); record and
replay a trace; reproducibility (seeds, digest, manifest); logging; experiments and comparisons; experiment files
and results (reference); remote workers; writing components that emit events.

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
| What changed in a version | `CHANGELOG.md` (the changelog page links to it) |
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

## The pages of the site

A page's directory follows its section, with three exceptions kept so that published addresses stay valid: the
Production control overview, tutorials and galleries are in `guides/`, `tutorials/` and `examples/`. A new page
goes in the directory of its section and type, and is added to that section's block of the navigation.

| Directory or file | Section | What goes in it |
|-------------------|---------|-----------------|
| `index.md` | Home | the home page: the overview of the library, the task map, the citation |
| `introduction/` | Get started | `installation.md`, `quickstart.md`, `concepts.md`; nothing else |
| `guides/production-planning.md` | Production control | the section's overview |
| `tutorials/` | Production control | its tutorials, one page for each step of the series |
| `examples/` | Production control | its galleries: `index.md` and one page for each family of policies or rules, each embedding a script of `examples/` |
| `production/` | Production control | `reference.md`, and any further reference page of the section |
| `guides/troubleshooting.md` | Production control | the symptom tables of a production model |
| `intralogistics/` | Intralogistics | `index.md`, the overview |
| `intralogistics/tutorial/` | Intralogistics | the tutorial series that grows one model, in order |
| `intralogistics/how-to/` | Intralogistics | one task per page |
| `intralogistics/explanation/` | Intralogistics | the model and its reasons |
| `intralogistics/reference/` | Intralogistics | rules, tables, rule names, KPIs, known limits |
| `intralogistics/examples/` | Intralogistics | `index.md` and one page for each script of `examples/intralogistics_*.py` |
| `plant/` | Plant warehouse | `index.md`, the overview, and `tutorial.md` |
| `plant/how-to/`, `plant/explanation/`, `plant/reference/`, `plant/examples/` | Plant warehouse | as for Intralogistics; the examples are the scripts `examples/plant_*.py` |
| `observe/` | Observe and experiment | every page of the section, how-to and reference alike |
| `studio/` | Studio | what a user sees and does in Studio; `index.md` is its quickstart |
| `api/`, `api/intralogistics/` | Reference | the API pages, made of mkdocstrings directives with a short introduction |
| `reference/` | Reference | `events.md`, the event catalogue, and `cli.md`, the command line |
| `development/` | Project | contributing, Studio development, agent skills, the changelog page, upgrading |
| `running-on-windows.md`, `running-on-pypy.md` | Project | the platform pages |
| `guides/reinforcement-learning.md` | Project | the experimental Gymnasium wrapper |
| `assets/` | none | images (`assets/studio/` for Studio's), stylesheets, scripts and the video |

Every other Markdown file under `docs/` is a redirect stub (`template: redirect.html`) at the address of a page
that moved: `getting-started.md`, `reference.md`, `ai-skill.md`, `experimental/`, and the old names in
`introduction/`, `guides/`, `tutorials/` and `examples/`. A stub is never linked from a page and never edited,
except to change its `location` when its target moves again.

`docs/assets/stylesheets/tables.css` keeps a name in a table from breaking in the middle. A hyphenated name that
a narrow column still cuts is wrapped as `<span class="nowrap">`.
