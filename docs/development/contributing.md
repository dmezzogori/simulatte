# Contributing

This page is the short form of the rules for contributing to Simulatte. The complete text is
[`CONTRIBUTING.md`](https://github.com/dmezzogori/simulatte/blob/main/CONTRIBUTING.md) in the repository, which
also covers building Studio and the wheel.

## Workflow

1. **Clone the repository.** Pull requests from forks are not accepted, so you need write access to the
   repository to open one. Without it, report the bug or propose the change in an
   [issue](https://github.com/dmezzogori/simulatte/issues).
2. **Create a branch from `main`**: `feature/<name>` for new functionality, `fix/<name>` for a bug fix.
3. **Install the dependencies and the pre-commit hooks:**

    ```bash
    uv sync --dev --all-extras
    uv run --all-extras pre-commit install
    ```

    The hooks run Ruff, `ty` and, when a Python file is staged, the whole test suite on every core
    (`uv run --all-extras pytest -n auto`). Plain `uv run --all-extras pytest` runs it serially, as CI does, and
    takes several times longer.

4. **Open a pull request** against `main` that says what changed and why.
5. **All CI checks must pass**: the tests on CPython 3.12 to 3.15 and on PyPy 3.12, linting, type checking and
   the documentation build.
6. **One approving review** is required before the merge.

## Documentation

- If your change adds or modifies functionality, update `docs/` in the same pull request.
- Pages under `docs/`, docstrings of public names and the README sections that mirror the site follow
  `.claude/skills/simulatte-docs/SKILL.md` in the repository. Read it first. `tests/test_docs_internal.py`
  checks part of it.
- Design notes and plans, in the directories `specs` and `plans`, belong to the feature branch: commit them there
  and remove them before the merge to `main`.

## Merging and releases

Pull requests are squash-merged into `main` by the maintainer,
[@dmezzogori](https://github.com/dmezzogori). Do not merge your own pull request and do not create release tags:
the maintainer publishes new versions to PyPI from `v*` tags.

To work on Studio, see [Studio development](studio.md). To run a checkout of Simulatte from another project, see
"Trying a checkout from another project" in `CONTRIBUTING.md`.
