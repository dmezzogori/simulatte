# Contributing to Simulatte

## Getting Started

1. Clone the repository directly (fork PRs are not accepted)
2. Create a branch from `main`:
   - `feature/<name>` for new functionality
   - `fix/<name>` for bug fixes
3. Install dependencies and pre-commit hooks:
   ```bash
   uv sync --dev --all-extras
   uv run --all-extras pre-commit install
   ```

The pre-commit hooks run Ruff, `ty` and, when a Python file is staged, the whole test suite under the
99% coverage floor. The hook runs the suite on every core with pytest-xdist
(`uv run --all-extras pytest -n auto`, about a minute and a half on a 12-core machine); plain
`uv run --all-extras pytest` runs it serially, as CI does, and takes several times longer.

## Pull Requests

- Open a PR against `main` with a clear description of what changed and why
- All CI checks must pass (tests across Python 3.12–3.15, linting, type checking, docs build)
- At least one approving review is required
- If your change adds or modifies functionality, update the documentation in `docs/` accordingly
- Documentation (pages under `docs/`, docstrings of public names, the README sections that mirror the site) follows
  `.claude/skills/simulatte-docs/SKILL.md`: read it first. `tests/test_docs_internal.py` checks part of it
- Design notes and plans under `specs/` and `plans/` belong to the feature branch: commit them there and remove them
  in a commit before the merge to `main`. They are not archived, and `main` tracks neither directory
- Since those files do not stay, nothing that stays points at them. Code, comments, docstrings, test names, messages
  and the site carry no id of a design note or a plan (a rule, decision, scenario or work-item id, a section sign), no
  path into `specs/` or `plans/` and no record of the work (what a review added, what an earlier version did, the
  date or commit of a measurement). Write the rule or the reason itself, in plain words, where it is needed. A
  measured figure a reader needs is a plain statement with the script under `benchmarks/` that reproduces it

## Merging

PRs are squash-merged into `main` by the maintainer ([@dmezzogori](https://github.com/dmezzogori)). Contributors should not merge their own PRs.

## Releases

New versions are published to PyPI by the maintainer via `v*` tags. Contributors should not create release tags.

## Trying a checkout from another project

To run a checkout of Simulatte from a separate project with managed execution (`simulatte run`,
`simulatte experiment run`, `simulatte.experiments.run`), install it without recording it in that project.
`uv add --editable <path>` writes `simulatte = { path = ..., editable = true }` to the project's `[tool.uv.sources]`,
and every managed run then fails with `Local path dependency escapes project root`
(`src/simulatte/execution/snapshot.py`): a local path dependency must lie inside the project, and a checkout elsewhere
does not. Install it into the project's environment instead:

```bash
uv venv                                # once, if the project has no .venv
uv pip install --editable <path>       # after `uv remove simulatte` if the project holds the path source
uv run --no-sync simulatte experiment run plant.experiment.json
```

Write `--no-sync` on every `uv run`. A project whose `pyproject.toml` lists `simulatte` in its dependencies, as the
one of [Run a plant experiment](docs/plant/how-to/run-an-experiment.md) does, is synced by a plain `uv run`, which
replaces the checkout with the release on PyPI without a word. A project that does not list it can use a plain
`uv run`. A release installed from PyPI does not meet any of this.

## Studio and distributable builds

Python editable installs do not require Node. To develop Studio or build a wheel
from a checkout, use Node.js 24 and the pinned pnpm version:

```bash
corepack enable
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio typecheck
pnpm --dir studio test
pnpm --dir studio build
uv run python studio/scripts/package_assets.py
uv build
```

The build hook rejects missing, tampered or stale assets. Rebuild after changing
frontend inputs. An sdist includes validated assets and builds offline without
Node when Python build dependencies are installed. `scripts/build_docs_wheel.sh`
also requires the assets above because the documentation embeds a complete wheel.
See [Studio development](docs/development/studio.md) for building the Studio workspace and its browser checks.

To look at a change to the Studio scene, render the fixture frames with the harness, writing the PNGs outside
`studio/`:

```bash
node studio/harness/render.mjs /tmp/studio-renders
```

`pnpm --dir studio test:browser` also compares fourteen canvases of the map with stored images on Linux Chromium; after a
deliberate change to the drawing, regenerate them as `studio/browser/README-baselines.md` describes.

For a change to managed execution or to the Studio server, run `uv run --all-extras pytest tests/execution --no-cov`
and the relevant `tests/core/test_studio*.py` tests, then the whole suite under its 99% branch-coverage floor.
Keep `src/simulatte` (including packaged assets) unchanged during full tests:
workers freeze that runtime, and reproduction correctly rejects changing bytes.
Run `node studio/scripts/studio-smoke.mjs /absolute/path/to/simulatte chromium required`
against a fresh installed wheel for parameter/editor/live/export integration.
Check Firefox natively on Linux. Playwright's WebKit does not stand for Safari: check Safari by hand before a
release.
