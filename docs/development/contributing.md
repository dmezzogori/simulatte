# Contributing

Simulatte is developed on GitHub. The full workflow is in [`CONTRIBUTING.md`](https://github.com/dmezzogori/simulatte/blob/main/CONTRIBUTING.md) in the repository root; the summary below covers the key rules.

## Workflow

1. **Clone the repository directly** — fork PRs are not accepted.
2. **Create a branch from `main`:**
   - `feature/<name>` for new functionality
   - `fix/<name>` for bug fixes
3. **Install dependencies and pre-commit hooks:**
   ```bash
   uv sync --dev --all-extras
   uv run --all-extras pre-commit install
   ```
   The hooks run Ruff, `ty` and, when a Python file is staged, the whole test suite in parallel (`uv run --all-extras pytest -n auto`).
4. **Open a pull request** against `main` with a clear description of what changed and why.
5. **All CI checks must pass** — CI covers CPython 3.11–3.15, a PyPy 3.12 core/intralogistics lane, linting, type checking, and the documentation build.
6. **At least one approving review is required** before merging.
7. **If your change adds or modifies functionality, update `docs/`** accordingly.

## Merging and releases

PRs are **squash-merged into `main` by the maintainer** ([@dmezzogori](https://github.com/dmezzogori)). Contributors should not merge their own PRs or create release tags. New versions are published to PyPI by the maintainer via `v*` tags.

After publishing, re-lock the remote-execution fixture against the new version; until then preflight on the new coordinator reports `incompatible_simulatte` for it:

1. Bump the `simulatte==` pin in `examples/uv_project/pyproject.toml` to the released version.
2. Run `uv lock` in `examples/uv_project/`.
3. Run `simulatte workers check NAME` for a configured worker, then the fixture once on the workers its file names: `simulatte experiment run examples/uv_project/sweep.experiment.json`.
4. Commit the two files as `chore(examples): lock uv_project against simulatte X.Y.Z` (for 0.17.0: `chore(examples): lock uv_project against simulatte 0.17.0`).

For the complete guidelines see the [CONTRIBUTING.md](https://github.com/dmezzogori/simulatte/blob/main/CONTRIBUTING.md) file in the repository.
