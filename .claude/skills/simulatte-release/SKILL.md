---
name: simulatte:release
description: Use when preparing a new release of simulatte. Runs pre-flight checks (tests, lint, type check, docs build), bumps the version using semver, generates CHANGELOG entries from commits, updates all version references, and creates the git tag that triggers PyPI publishing. Use whenever the user mentions "release", "new version", "bump version", "publish to PyPI", or wants to cut a new release of the library.
disable-model-invocation: true
user-invocable: true
model: sonnet
effort: max
---

# Release workflow

A release is prepared on a release branch, squash-merged by pull request, tagged, published to PyPI by the tag,
and made a GitHub release so that Zenodo mints its DOI. Do every step, in this order, and report each result. The
"Releasing" section of `CLAUDE.md` states the same steps; if the two differ, stop and ask the maintainer.

## Pre-flight checks

Run these on the release branch, in order, and stop at the first failure: a half-bumped release is painful to
unwind.

1. **Clean working tree**: `git status` shows nothing to commit, on the release branch and not on `main`.
2. **Tests**: `uv run --all-extras pytest`
3. **Lint and format**: `uv run --all-extras ruff check src tests` and `uv run --all-extras ruff format --check`
4. **Types**: `uv run --all-extras ty check src`
5. **No development files in what will be merged**: `specs/` and `plans/` are removed in a commit before the merge,
   and nothing under `docs/` is a design note, a plan or a review (`docs/superpowers/` must not exist: Zensical
   publishes every `.md` under `docs/`). `test ! -d docs/superpowers && echo OK`.
6. **Docs**: `uv run --all-extras zensical build`, then `uv run --all-extras python scripts/check_docs_links.py`.

## Release

### Step 1: The version

Ask the maintainer whether this is a patch, minor or major release, unless he has said.

| Type | Example | When |
|------|---------|------|
| patch | 0.2.0 → 0.2.1 | bug fixes only |
| minor | 0.2.0 → 0.3.0 | new features |
| major | 0.2.0 → 1.0.0 | by the maintainer's decision |

Read the current version from `pyproject.toml` and compute the next one.

### Step 2: The changelog

Collect the commits since the last `v*` tag:

```bash
git log $(git describe --tags --abbrev=0)..HEAD --oneline --no-merges
```

Draft the section and show it to the maintainer, who decides the wording. Its heading carries the day of the tag,
so set the date last:

```markdown
## X.Y.Z — YYYY-MM-DD

- An entry that says what changed for a user
```

Prepend the approved section to `CHANGELOG.md`. If a user must change code, add it to the upgrading note
(`docs/development/upgrading.md`).

### Step 3: The version references

All change together, in commits of their own on the release branch.

| File | Field |
|------|-------|
| `pyproject.toml` | `version`; then `uv lock`, and check with `uv lock --check` |
| `CITATION.cff` | `version` and `date-released` (the day of the tag). It carries the concept DOI only |
| `README.md` and `docs/index.md` | the version in the citation blocks, which a test compares with `CITATION.cff` |

### Step 4: The publish job, by hand

```bash
gh workflow run publish.yml --ref <release-branch>
gh run watch
```

A manual run publishes nothing. Its `build-and-test` job is not a lane of `ci.yml`, and this is the only way to see
it fail before the tag. Check that it ends well inside its limit of 140 minutes.

### Step 5: Merge

Show the maintainer the diff of the release commits and wait for his confirmation. With every check green on the
release pull request, it is squash-merged; its title and body become the commit on `main`. The push to `main`
deploys the site (`docs.yml`): check that run.

### Step 6: Tag

**Ask for confirmation before pushing the tag**: it starts the publication to PyPI, which cannot be undone.

```bash
git tag -a vX.Y.Z -m "Release vX.Y.Z" <merge-commit>
git push origin vX.Y.Z
```

Wait for `publish.yml` and check the version on PyPI.

### Step 7: GitHub release

`gh release create vX.Y.Z` as a full release, not a draft and not a pre-release, with notes in the form of the
earlier releases: a sentence, then Highlights from the changelog. This step is not optional: the `release` event
makes Zenodo archive the tag and mint the version DOI.

### Step 8: After

- Check the new version under the concept record and report its DOI:
  `https://zenodo.org/api/records?q=conceptrecid:21027366&all_versions=true&sort=mostrecent`
- Re-lock `examples/uv_project` against the published version in a small pull request.

Do not print the repository's webhook configuration: the Zenodo hook's URL contains its access token. To check
that the hook exists, select the `name`, `active` and `events` fields only.
