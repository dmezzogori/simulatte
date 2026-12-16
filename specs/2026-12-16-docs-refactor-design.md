# Documentation refactor: design note

Date: 2026-12-16. Status: agreed with Davide. This file lives on feature branches only and is deleted before the merge to `main`, like everything under `specs/` and `plans/`.

Cortex task: `task-f5012e96-cb92-44fa-a9f1-bdcf3f2231c1`. Review record: `capture-3a806c14-e48c-4983-9219-37ae17b845d5`.

## 1. Why

The site (`docs/`, about 150,000 words, built with Zensical, published at simulatte.dev) was reviewed at `259ac9f2`. It is accurate, but it is a specification and an acceptance record, not user documentation. A reader who knows Python and some simulation, and none of the library's internals, cannot learn from it what Simulatte is or how to use it.

## 2. Findings the refactor answers

1. The word budget is inverted. Basic Usage has 138 words, the production guide 464, troubleshooting 119; the plant guide has 35,235, the intralogistics examples page 19,277, the intralogistics guide 16,841.
2. The landing page does not mention Studio, the plant or experiments. Its example is one job on one server and Basic Usage repeats it. Its citation block says version 0.14.0. "Running on PyPy" is third in the Introduction.
3. Guides are ordered by subsystem, not by task. In the plant guide the KPI table starts about 26,000 words in and the policy registry 19,000. The intralogistics guide never names `build_simple_system`; its first complete program comes after 2,300 words; KPIs after 15,000. No guide has a from-scratch runnable dispatch slot or charging wired end to end. No page states its audience.
4. Internal identifiers are in the text: about 443 occurrences in `plant.md` of codes such as `W96`, `SR-04`, `AC-53`, `G-36`, with paths into `specs/`. Run counts, seeds, commit hashes, machine load and timings are in the main flow. Pages describe the software relative to 0.18.0.
5. Paragraphs are unreadable: 26 lines of `plant.md` exceed 1,500 characters, the longest paragraph has 957 words. Caveats in parentheses carry the same weight as the main point and real warnings are lost in them.
6. Studio has no user section. Its manual is `development/studio.md` (8,167 words, organised by version, mixed with contributor notes, renderer design and a release checklist). `@simulatte.model`, `simulatte run` and `simulatte studio` are documented only there. `events-and-traces.md` still calls Studio a development preview.
7. The docs tree has five images and no screenshot of Studio, no figure of the plant, the traffic model or the mission lifecycle.
8. The API reference renders mostly signatures and class docstrings: 275 of 356 mkdocstrings directives set `members: false`. `experiments`, `statistics`, `collectors`, `execution` and `@model` have no entry. Docstrings carry about 1,976 internal codes.
9. Page types are mixed and rules are stated in two or three places (service nodes, give-ups, battery failure). The plant tutorial is a tour of slices of pre-written scripts; the logging tutorial ends in a payload catalogue; the examples page is 85 % inlined scripts plus a ten-seed study.

Worth keeping: the production tutorials and runnable galleries; the AGV tutorial; the `plant_mini` first plant; the opening of the decisions guide; lines 1 to 120 of the experiments guide; the tables (slots, triggers, view queries, policy registry, KPIs, event catalogue); "Designing a layout that avoids deadlocks"; the `{ .run }` blocks and their tests.

## 3. Decisions

- **Reader.** A researcher or engineer who knows Python and some discrete-event simulation and has never seen Simulatte's source. Every page opens by saying what it is for and what the reader will be able to do, and names its prerequisites.
- **One type per page**: overview, tutorial, how-to, explanation, reference. A tutorial is built from an empty file and every step runs. A how-to answers one task. Reference states each rule once; other pages link to it.
- **Nothing internal on the site, with no exception**: no codes (`W…`, `SR-…`, `AC-…`, `S-…`, `G-…`, `F-…`, `X-…`, `SP…`, `P3-D5`, `§…` of a spec), no `specs/` or `plans/` path, no seed lists, commit hashes, run counts of acceptance work, machine load, "as first built", and no comparison with an earlier version outside the changelog and an upgrading note. The plant's reference configurations get plain names on first use (for example "the small reference plant"); the API names `sr01_config()` stay as code.
- **The docs are the public statement of the plant's rules.** With the specification gone from `main`, the plant's reference pages state every rule, formula and default a user of the benchmark needs, in plain words.
- **Measured claims** that a user needs (a known limit, a recommendation) are stated as a rule with at most one figure and name the `benchmarks/` script that reproduces them. The rest is dropped.
- **Docstrings are part of the site.** Same bans; public methods get Args and Returns when they are documented.
- **Figures.** A page about something spatial or visual has a figure: Studio screenshots from real recordings, map frames from `studio/harness`, mermaid for flows and state machines.
- **`specs/` and `plans/`** are development files: committed on feature branches, removed before the merge, not archived. `main` tracks neither; a CI gate on pull requests to `main` checks it. Code carries its reasons in plain words. History is not rewritten.
- **Enforcement.** Tests fail on codes and `specs/` paths under `docs/` (a per-file ceiling that only goes down during the refactor, zero at its end) and in `src/` docstrings (ceiling per directory), and on paragraphs over a word limit in pages already migrated.

## 4. Target site map

Sections are by domain; inside each, pages are typed. Old URLs keep working through `redirect.html` stubs.

- **Home**: what Simulatte does in five lines (production control, intralogistics, the plant benchmark, Studio, experiments), a Studio screenshot, a task map ("I want to…"), citation with the current version.
- **Get started**: Installation (short; Windows and PyPy linked, not inlined); Quickstart (a shop with stochastic arrivals and a release policy, its KPIs, then a recorded run opened in Studio); Concepts (the present architecture page, shortened).
- **Production control**: overview; tutorials (first shop, release control and dispatching, comparing policies, extending the shop floor, many seeds with `Runner`); galleries (the present runnable example pages); troubleshooting.
- **Intralogistics**: overview with `build_simple_system`; a tutorial series that grows one model (network and buffers, fleet and dispatch, parking and rest, your own dispatch slot, charging, traffic control, KPIs); how-tos (write a slot, add charging, enable traffic control and design the layout for it, choose a router, read KPIs, diagnose a `RunFailure`, holders: stand, rack, staging area, dock); explanation (pallets, holders and missions; the decision round; the traffic model with drawings; layouts and networks); reference (view queries, triggers, decisions and rule names, holder fields, KPIs, recorded state, placement rules, known limits); examples, one page each.
- **Plant warehouse**: overview (what it is, who it is for, a figure of the plant, the first plant); tutorial from an empty file (run, read KPIs, swap a named policy, write a retrieval policy, compare over replications); how-tos (write a decision slot, size a plant, demand of your own and traces, batteries and charging, detect a standstill); reference (configuration, geometry and node ids, fixed rules, slots and triggers, `PlantView`, policy registry, KPIs, failures, reference configurations, known limits); explanation (why deadlocks happen and which traffic policy to choose).
- **Observe and experiment**: events and KPIs; record and replay a trace; reproducibility (seeds, digest, manifest); logging; experiments and comparisons; remote workers; writing components that emit events.
- **Studio**: quickstart (record, `simulatte view`); reading the map; running a model (`@simulatte.model`, `simulatte run`, `simulatte studio`); experiments and comparisons in Studio; exporting; giving the map sizes and positions.
- **Reference**: API (members on, split by subsystem, missing modules added); event catalogue; command line.
- **Project**: contributing; Studio development (renderer, protocol, checks); agent skills; changelog; upgrading; PyPy; reinforcement learning (experimental).

## 5. Work

Each workstream is one worker, one worktree, one branch, one pull request. A worker edits only its own files; `zensical.toml` and the skill belong to the coordinator after phase 0.

**Phase 0, foundation** (`feature/docs-foundation`): `.claude/skills/simulatte-docs/` (rules of section 3 with before/after pairs from the present pages, the site map, the routing table "this content goes there", the maintenance workflow and the checks to run); lines in `CLAUDE.md` and `CONTRIBUTING.md`; the tests of the enforcement paragraph with their ceilings; the nav skeleton in `zensical.toml` with the present pages mapped into the new sections and redirect stubs.

**Phase 1, pilot**: (a) Home, Installation, Quickstart, Concepts; (b) the Studio section with screenshots. The skill is revised from what they show.

**Phase 2, bulk**, in parallel: production; intralogistics overview, tutorials and how-tos; intralogistics explanation and reference; plant; observe and experiment; examples pages; API reference and docstring codes.

**Phase 3, cleanup**: codes in comments across `src`, `tests`, `benchmarks`, `studio` and CI replaced by their reasons; `CLAUDE.md` likewise; `specs/` and `plans/` deleted from `main`; the gate turned on.

## 6. Rules for workers

- Read the `simulatte-docs` skill first and follow it. Where it is silent or wrong, say so in the report; do not improvise a new rule.
- Do not change library behaviour. A page that needs an API that does not exist is reported, not written around.
- Every code block that claims to run is run; `{ .run }` blocks stay under `tests/test_docs_run_blocks.py`.
- Before reporting: `uv run --all-extras zensical build`, the link checker, the run-block tests and the new checks.
- Conventional commits, signed. Push the branch and open a draft pull request. Never push `main`, never merge.
- Record a Cortex checkpoint at the end with the branch, the commit and what is unfinished.
