# CLAUDE.md

Guidance for agents working in this repository. `AGENTS.md` is a symbolic link to this file.

Simulatte is a discrete-event simulation framework for production planning and control and for intralogistics, built
on SimPy. It needs Python 3.12 or later and `simpy>=4.1.2`. Every API is unstable, also outside
`simulatte.experimental`: a release may break it without a deprecation.

## Commands

```bash
# Setup
uv sync --dev --all-extras
uv run --all-extras pre-commit install

# Tests: serial, as CI runs them, or on every core, as the pre-commit hook does
uv run --all-extras pytest
uv run --all-extras pytest -n auto

# Lint, format, types
uv run --all-extras ruff check src tests
uv run --all-extras ruff format --check
uv run --all-extras ty check src

# Docs
uv run --all-extras zensical build
uv run --all-extras zensical serve
uv run --all-extras python scripts/check_docs_links.py
uv run python scripts/check_docs_internal.py

# Studio (Node.js 24, pnpm through corepack)
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio typecheck && pnpm --dir studio test && pnpm --dir studio build
uv run python studio/scripts/package_assets.py
```

The suite has a coverage floor of 99 % (branch coverage, set in `pyproject.toml`); pass `--no-cov` when you run a
part of it. The whole suite takes about 40 minutes serially, so run the tests of what you changed while you work.
`ruff format` also formats the code blocks of Markdown files.

## Repository structure

```
src/simulatte/            # the package
├── environment.py        # Environment: SimPy wrapper, event bus, entities, RNG streams, activation, log sinks
├── events.py, entities.py, rng.py, digest.py, provenance.py   # typed events, entity registry, streams, digest, manifest
├── kpi.py, collectors.py, logsinks.py, statistics.py          # KPIs and collectors, log sinks, replication statistics
├── trace/                # trace file: TraceRecorder (writer) and Trace (reader)
├── shopfloor.py, job.py, server.py, psp.py, router.py         # production control
├── builders.py, distributions.py, scenario.py, runner.py      # shop builders, distributions, scenarios, many seeds
├── dispatching_rules/    # dispatching rules
├── policies/             # release policies and their triggers
├── layout/               # the layout of an environment: placement, transport network, stages, bundle
├── intralogistics/       # pallets, holders, AGV fleets, missions, coordinator and decision slots, traffic, routing
│   └── plant/            # the plant warehouse model
├── model.py, cli.py      # @simulatte.model and the simulatte command
├── experiments/          # experiment definitions, expansion, run(), results
├── execution/            # managed execution: coordinator, store, slots, scheduler, SSH workers, replay
├── studio/               # the Studio server (optional extra)
└── experimental/         # unstable modules (Gymnasium wrapper)
studio/                   # TypeScript workspace (pnpm): packages trace, playback, scene, export; apps viewer, player
├── harness/, fixtures/   # renders fixture frames of the map to PNG
└── browser/, bench/      # Playwright specs with screenshot baselines; frame-time benches
tests/                    # core/, execution/, intralogistics/ (plant/ inside), layout/, experimental/, fixtures/
└── test_docs_*.py        # the tests of the site's pages
benchmarks/               # overhead benchmarks (CI gate) and measurement scripts; each says in its header what it runs
examples/                 # runnable scripts shown on the site; uv_project/ is a sample project for managed execution
docs/                     # sources of simulatte.dev, built with Zensical
scripts/                  # docs checks; scripts/docs/ draws the site's figures and captures its screenshots
skills/                   # the two agent skills that users install: simulatte-dev, simulatte-intralogistics
.claude/skills/           # skills for work in this repository: simulatte-docs, simulatte-release
overrides/                # theme overrides of the site
zensical.toml             # site configuration and navigation
```

## Architecture

The site explains the model to users, and its reference pages state the rules. Do not repeat them here or in code
comments: read the page, and link it. The entries below say what a module is for and what to know before editing it.

### Core

- **Environment** (`environment.py`): wraps SimPy and carries the event bus (`env.emit`, `env.wants`), the entity
  registry, named RNG streams (`env.rng`, `env.bind`, seeded by `Environment(seed=)`), activation, the digest and
  manifest, the KPI collectors and the log sinks. `env.run()` activates on first use; a manual `env.step()` needs
  `env.activate()` first.
- **Events and entities** (`events.py`, `entities.py`): every state change is a typed event registered with
  `@event_type`. Emit behind `if env.wants(Cls): env.emit(Cls(...))`, and call no user code while building an event.
  Observers never change results: `tests/core/test_invariance.py` checks it, so a new subscriber, collector or sink
  must draw nothing and decide nothing.
- **Trace** (`trace/`): `TraceRecorder` writes a chunked, checksummed file at level `full` or `kpi`; `Trace` reads,
  seeks, verifies and checks it. `studio/packages/trace` is the TypeScript reader: a change of format changes both.
- **Distributions** (`distributions.py`): descriptions bound to named streams by `env.bind`. A plain callable is
  accepted but opaque, and makes the run manifest incomplete.
- Site: `docs/introduction/concepts.md`, `docs/observe/`, `docs/reference/events.md`.

### Production control

- **ShopFloor** (`shopfloor.py`) orchestrates the job flow, tracks WIP and attaches an `EMACollector` as
  `shopfloor.metrics`. It is extended through operation hooks, WIP strategies, collectors and
  `attach_dispatcher()`.
- **Jobs, servers, pool, router** (`job.py`, `server.py`, `psp.py`, `router.py`); release policies in `policies/`
  (LumsCor, SLAR, SLAR-Limit, DRACO, ConWIP, continuous release, starvation avoidance); builders in `builders.py`.
- Component ids are `job-<n>`, `server-<n>` or the given `name=`; builders name `wc-<i>`, `shopfloor`, `router` and
  `psp`, with an optional `prefix=`.
- Site: `docs/guides/production-planning.md`, `docs/production/reference.md`.

### Layout

Every environment has one layout, `env.layout`. It positions entities, holds the transport network and is written to
every trace and manifest. A network is declared once before activation with
`env.layout.set_network(Explicit(graph) | Lattice(...) | Lanes(...))`. Components take handles (`layout.graph()`,
`layout.node(id)`); physical fields such as `agv.current_node` raise `LayoutNotReady` until `env.layout.prepare()`
or activation. `import simulatte` imports neither the layout nor the intralogistics graph: keep it so.

Site: `docs/intralogistics/explanation/layouts.md`, `docs/intralogistics/reference/placement.md`,
`network-declarations.md` and `layout-files.md` beside it.

### Intralogistics

Pallet transport between holders by AGV fleets. The generic layer has no operating rules: every decision is taken by
a slot the user fills, and is validated before it is applied.

- **Holders** (`pallet.py`, `buffer.py`, `stand.py`, `rack.py`, `staging.py`, `dock.py`): positions change at the
  physical event, and pallet conservation holds after every event. Holders other than a `Truck` are built before
  activation.
- **Fleet and missions** (`fleet.py`, `mission.py`, `agv.py`): a `Fleet` takes no decision. Its commands validate
  completely and raise `InvalidDecision(rule, ...)` with nothing changed; keep that property in every new check.
- **Coordinator and slots** (`coordinator.py`, `control.py`, `view.py`, `policies.py`): one `Coordinator` per
  environment runs the decision round when a trigger was raised. Slots read the `View` only. An invalid decision
  fails the run with a `RunFailure` and a diagnosis.
- **Travel and lanes** (`travel.py`, `lanes.py`): the travel executor reads only its `TravelHost`. Every router call
  of the fleet layer goes through `lane_route`, which joins the router's route with the path inside a staging row;
  routers know nothing of rows.
- **Traffic** (`traffic.py`, `network.py`, `reservation.py`, `traffic_*.py`): `FreeFlowController` is the default;
  `ReservationController` enforces occupancy with a `TrafficPolicy` (`StandardTrafficPolicy`, `WaitOnly`).
- **Routing** (`routing.py`; `route_search.py` is internal): the routers keep searches between requests. A kept
  search must answer exactly as a fresh one, to the last bit of the cost: `tests/intralogistics/route_oracle.py`
  and `idle_search_oracle.py` compare every request of a run with the plain search. Functions a router calls
  (`limits`, `corner_speed`, `turn_time`, `travel_time`) must be pure.
- **Metrics and events** (`metrics.py`, `events.py`): collectors scoped to a fleet; none is attached by default.
- Site: `docs/intralogistics/` (explanation for the model, reference for the view's queries, triggers, decisions,
  rule names, KPIs and recorded state; `reference/known-limits.md` for the limits and their figures).

### Plant warehouse

`intralogistics/plant/` builds a finished-goods warehouse from one `PlantConfig` and leaves its decisions to nine
slots. Nothing outside the package imports it, and neither `import simulatte` nor `import simulatte.intralogistics`
loads it.

- A policy is chosen by name (`REFERENCE_POLICIES`, `plant_controller`) or written; no slot has a default, and
  `preflight` refuses an empty one.
- A slot reads the `PlantView` and the documented fields of what it returns, and never a realisation of the demand
  before its event. `forbidden_reads` in `view.py` checks a policy module's text for the direct forms.
- `PLANT_RULE_IDS`, the `rule` of a `Problem` and the bracketed ids in validation and preflight messages are values
  that tests and users' code compare. They look like internal codes and are not: leave them.
- The reference configurations are `sr01_config()` to `sr04_config()` in `scenarios.py`. The plant's tests share
  `tests/intralogistics/plant/support.py`, `named.py` (the reference set of policies) and `policies.py`.
- The demand generator draws with `random.Random`. A seed's orders are equal across interpreters on one platform
  and not guaranteed across platforms; a `DemandTrace` and its `sha256` are how runs are compared across machines.
- Site: `docs/plant/` (reference for the configuration, geometry, fixed rules, slots, view, policies, KPIs and
  failures; `reference/known-limits.md` and `explanation/traffic.md` for deadlocks and the choice of traffic
  policy).

### Experiments and managed execution

An experiment (`*.experiment.json`, the `simulatte.experiments` API or a Studio form) expands configurations by
replications into execution requests; replication `i` has seed `base_seed + i` in every configuration. The
coordinator (`execution/`) dispatches them over slots, local or on SSH workers named in the user's `workers.toml`.
A `lost` attempt is dispatched again at most twice; a `failed` one never. The store (`execution/store.py`) has a
schema version: a change of what it holds is a migration. The fake-ssh, staging and provisioning tests are
POSIX-only.

Site: `docs/observe/experiments.md`, `experiment-reference.md`, `remote-workers.md`, `docs/reference/cli.md`.

### Studio

The server is `src/simulatte/studio/`; the front end is the `studio/` workspace. The scene builds a pure `MapModel`
from a frame (`studio/packages/scene/src/map/`) and draws it (`src/draw/`); the Overview panel and the click detail
are built from the same model. Text on the map is placed by a pure placer in pixels, so that the same frame gives
the same picture on every host.

- Built assets are fingerprinted and packaged into the wheel: after a change to a frontend input, build and run
  `studio/scripts/package_assets.py`. Keep scripts that are not part of Studio out of `studio/`.
- `node studio/harness/render.mjs <out-dir>` renders the fixture frames; the output directory must be outside
  `studio/`. `tests/fixtures/traces/generate_map_frames.py` makes the fixtures.
- `pnpm --dir studio test:browser` compares thirteen map canvases with baselines made on Linux Chromium
  (`studio/browser/README-baselines.md`).
- Site: `docs/studio/` for users, `docs/development/studio.md` for the renderer, the protocol and the checks.

## CI

Workflows are in `.github/workflows/`.

- **ci.yml**
    - `test`: CPython 3.12 to 3.15, the whole suite, serially. Lint, format, types and the lockfile check run on
      3.14. Coverage and its floor are measured on 3.14 and 3.15 (3.14 uploads to Codecov); 3.12 and 3.13 run with
      `--no-cov`, because the line tracer is two to three times slower there. Limit: 140 minutes; the test step
      takes up to about 90.
    - `test-pypy`: PyPy 3.12 on `tests/core`, `execution`, `intralogistics` and `layout`. Limit: 120 minutes.
    - `execution-native`: macOS and Windows; the execution, statistics, experiment and Studio tests, a two-slot
      local experiment through the command line, and on Windows the check that `workers check` reports SSH workers
      as untested.
    - `release-windows`: the intralogistics, layout and plant tests, the docs' runnable blocks and the plant
      examples as scripts on Windows, CPython 3.12, 3.14 and 3.15, in two parts. Limit: 90 minutes; a part takes up
      to about an hour.
    - `trace-ts`: the TypeScript workspace, the browser specs and the packaged wheel.
    - `bench`: gates the overhead of a run with no subscriber against `simulatte==0.12.0`.
- **docs.yml**: builds the site, checks its links, runs the `{ .run }` blocks under Pyodide, and deploys to GitHub
  Pages on a push to `main`.
- **publish.yml**: publishes to PyPI by trusted publishing when a `v*` tag is pushed. Its `build-and-test` job can
  be run by hand, which publishes nothing.

## Releasing

Releases are run by agents on the maintainer's instruction. He does not carry the steps in his head: do all of
them, in this order, and report each result.

1. **Before the merge**, on the release branch, in commits of their own:
    - `CHANGELOG.md`: the version's heading carries the day of the tag (`## X.Y.Z — YYYY-MM-DD`). Set the date
      last, since one written when the work started is stale.
    - `CITATION.cff`: `version` and `date-released` of this release. Zenodo reads this file at the tagged commit.
      It carries the concept DOI only (`10.5281/zenodo.21027366`, which resolves to the latest version); a version
      DOI cannot be known before the release.
    - `README.md` and `docs/index.md`: the version in the citation blocks, which a test compares with
      `CITATION.cff`.
    - `pyproject.toml`: `version`, then `uv lock`, so that `uv lock --check` passes in the publish job.
    - Run `publish.yml` by hand on the release branch (`gh workflow run publish.yml --ref <release-branch>`, then
      `gh run watch`). Its `build-and-test` job is not a lane of `ci.yml`: it runs the whole suite under coverage
      on the interpreter of `.python-version`, then lint, the Studio assets and the build. A manual run is the only
      way to see it fail before the tag. Check that it ends well inside its limit of 140 minutes; the test step
      takes 70 to 90.
    - `specs/` and `plans/` are removed (see below).
2. **Merge**: with every check green on the release pull request, squash-merge it. The pull request's title and
   body become the commit on `main`. The push deploys the site through `docs.yml`: check that run.
3. **Tag**: an annotated tag `vX.Y.Z` on the merge commit, pushed. That starts `publish.yml` (suite, lint, Studio
   assets, build, then PyPI; the `release` environment has no approval step). Wait for it and check the version on
   PyPI.
4. **GitHub release**: `gh release create vX.Y.Z` as a full release, not a draft and not a pre-release, with notes
   in the form of the earlier releases: a sentence, then Highlights from the changelog. This step is not optional.
   A webhook on the `release` event makes Zenodo archive the tag and mint the version DOI; a tag without a GitHub
   release gets no DOI.
5. **After**: check the new version under the concept record
   (`https://zenodo.org/api/records?q=conceptrecid:21027366&all_versions=true&sort=mostrecent`) and report its DOI.
   Then re-lock `examples/uv_project` against the published version in a small pull request.

Do not print the repository's webhook configuration: `gh api repos/.../hooks` shows the Zenodo hook's URL, which
contains its access token. To check that the hook exists, select the `name`, `active` and `events` fields only.

## Contributing

`CONTRIBUTING.md` has the workflow. Branch from `main` as `feature/<name>` or `fix/<name>`, open a pull request,
all checks pass, and the maintainer squash-merges. Update `docs/` when you add or change functionality.

## Development files and internal references

`specs/` and `plans/` hold design notes and plans of work. They are files of a feature branch: commit them there, so
that reviewers and workers can read them, and remove them in a commit before the merge to `main`. They are not
archived, and `main` tracks neither directory.

Since those files do not stay, nothing that stays may point at them. In code, comments, docstrings, test names,
messages, benchmarks, CI files and the site:

- No id of a development file: scenario, rule, decision, work-item or task ids, section signs, "plan 2", "the
  design", "the review", and no path into `specs/` or `plans/`. Write the rule or the reason itself, in plain
  words, where it is needed.
- No record of the work: "as first built", "the review added", what an earlier version did, dates, hosts and commit
  hashes of measurements. That goes in the pull request's description and the changelog.
- A measured figure a reader needs is a plain statement, with the script under `benchmarks/` that reproduces it.
- Names that are part of behaviour stay: values a test or a user's code compares, option values, fixture file
  names, and what a trace or a store records.

`scripts/check_docs_internal.py` counts the shapes it can tell from ordinary names, under `docs/` and in the
docstrings of `src/simulatte`; `tests/test_docs_internal.py` holds the counts under the ceilings of
`tests/docs_internal_ceilings.json`. The check is a floor: it does not see a bare "the design" or a seed list.

## Documentation

`docs/` holds the sources of [simulatte.dev](https://simulatte.dev), built with Zensical; the configuration and the
navigation are in `zensical.toml`. The sections are Home, Get started, Production control, Intralogistics, Plant
warehouse, Observe and experiment, Studio, Reference and Project. Old paths (`docs/guides/plant.md` and others) are
redirect stubs: link the page that took over.

Before any work under `docs/`, on the docstring of a public name or on the README sections that mirror the site,
load the `simulatte-docs` skill (`.claude/skills/simulatte-docs/SKILL.md`) and follow it. It holds the reader, the
page types, what never goes on the site, the site map and the checks.

The pages are held by tests: `tests/test_docs_run_blocks.py`, `test_docs_production.py`, `test_docs_observe.py`,
`test_docs_links.py` and `test_docs_internal.py`, with `tests/layout/test_acceptance.py` and
`tests/intralogistics/plant/test_guide.py`. They run the `{ .run }` blocks, compare shown output with real output
and embedded scripts with their files in `examples/`. A script under `examples/` that a page shows is part of the
site.

The two skills under `skills/` are installed by users and follow the same rules as the site. When a feature they
describe changes, change them with it.
