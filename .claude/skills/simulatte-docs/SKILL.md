---
name: simulatte-docs
description: How Simulatte's documentation is written, edited and maintained. Load it before any work under docs/ (a new page, an edit, a figure, a move, the navigation in zensical.toml), before writing or changing the docstring of any public name under src/simulatte (docstrings are rendered into the API reference), before editing the README sections that mirror the site (what Simulatte is, installation, the first example, citation), and whenever a feature changes and the site must follow. It holds the reader, the page types, what never goes on the site, the prose, example, figure and docstring rules, the site map with the routing table, and the checks to run.
---

# Writing Simulatte's documentation

The site (`docs/`, built with Zensical, published at simulatte.dev) is user documentation: it is not a
specification and not a record of the work. Read this file whole before you write. Then read what your task needs:

- `references/site-map.md`: the sections, where each kind of content goes, and where content that does not belong on
  the site goes instead. Read it before adding, moving or splitting a page.
- `references/before-after.md`: passages written the wrong way, quoted, and each written as it should be. Read it
  before rewriting a page or a docstring.

Where this skill is silent or wrong, say so in your report. Do not improvise a rule.

## The reader

A researcher or engineer who knows Python and some discrete-event simulation and has never seen Simulatte's source.
They did not follow the development: they do not know what was decided, measured or changed, and do not need to.
They came to do something. Every choice below follows from that reader.

Each page opens by saying what it is for, what the reader will be able to do after it, and what they should have
read or installed first. A reader who lands from a search can then tell in ten seconds whether to stay.

## One type per page

A page does one job, because a reader in the middle of a task wants one thing from it.

| Type | The reader wants | It holds | It does not hold |
|------|------------------|----------|------------------|
| Overview | to know what a part is and whether it is for them | what it does, a small complete example, a figure, links onward | rules, options |
| Tutorial | to learn by building | steps from an empty file, each one run, each showing its output | every option, design reasons |
| How-to | to get one task done | the steps of that task, and a complete program at the end | the theory, other tasks |
| Explanation | to understand why | the model, its reasons, drawings | step lists, full tables |
| Reference | to look a fact up | every rule, field, default and name, stated once, in tables | narrative, tutorials |

A rule is stated once, in reference. Other pages say the part the reader needs now and link to it. When you find the
same rule in two places, keep the reference one and replace the other by a sentence and a link.

Three kinds of page sit beside the five types:

- **Home** is an overview of the whole library. It also holds the task map ("I want to...") and the citation.
- **Platform pages** (Windows, PyPy) are how-tos and may end with a table of what works there.
- **Project pages** (contributing, Studio development) are for contributors and may assume the repository.

A section's overview is its `index.md`. Troubleshooting pages are reference: a lookup table of symptom, cause
and remedy.

A command's options are tabled once, in the command-line reference (`docs/reference/cli.md`); a how-to names the
options its task uses and links there.

A tutorial starts from an empty file. A tour of slices of a script written beforehand is not a tutorial: the reader
cannot run a slice.

## What never goes on the site

The site says what the software does now. How it came to do it is for the people who built it, and it is kept
elsewhere (the routing table in `references/site-map.md` says where). None of the following goes on a page or in a
docstring, with no exception:

- **Codes of the development files**: scenario, rule, decision and work-item ids (`SR-04`, `G-36`, `AC-53`, `W96`,
  `D103`, `P3-D5`, `SP5`, `ruling R1`), section signs of a specification (`§6.2`), and paths into `specs/` or
  `plans/`. The reader cannot open what they point at. State the rule itself in plain words.
- **The record of the work**: seed lists, commit hashes, counts of acceptance runs, machine names and load,
  dates of measurements, "as first built", "the review added".
- **Comparisons with an earlier version**. A page describes the present. What changed is in the changelog and the
  upgrading note. Where the software itself treats old data differently and the user can meet it (a recording made
  by an older version), say "an older version" and what the user sees, with no version number.
- **The current version number**, except in the citation blocks of the home page and the README, which a test
  compares with `CITATION.cff`.

The plant's reference configurations have API names that look like codes: `sr01_config()` to `sr04_config()`. Those
stay, as code. In prose give each a plain name on first use ("the small reference plant, `sr01_config()`") and use
that name afterwards.

The site is the only public statement of the plant's rules. So removing a code never removes the rule behind it: the plant's reference pages state every rule, formula and default a user of
the benchmark needs.

A measured claim stays only when it changes what the reader does: a known limit, a recommendation. Write it as a
rule with at most one figure and name the script under `benchmarks/` that reproduces it. Drop the rest.

## Prose

- Lead with the main point. A paragraph says one thing, and no page has a paragraph over 120 words (the check
  counts them). A long paragraph is usually three points; split it or make a list or a table of it.
- A caveat in parentheses reads with the weight of the main clause, so a page full of them hides the one that
  matters. Keep a caveat only if the reader can act on it. A real warning goes in an admonition (`!!! warning`),
  and there are few of them.
- Say what something does before how it is implemented. Name the private helper never, the public name once.
- Use one word for one thing across the site, and the word of the API where there is one.
- Address the reader as "you". Present tense. No "simply", no "just", no history.
- Plain statements: no metaphor, no flourish. British or American spelling as the page already has.

## Code examples

- A block that claims to run is run before you commit. A complete program is a `{ .run }` block when it runs under
  Pyodide and stays under `tests/test_docs_run_blocks.py`; a script in `examples/` that a page shows is embedded
  whole and compared by that test.
- An example is the smallest program that shows its point, has a seed, and prints something. Show the output in
  a `text` block straight after the code, copied from a real run. Where the output is deterministic, a test in
  `tests/test_docs_run_blocks.py` compares the block with what the program prints (see the tests of the home page
  and the quickstart); a figure that can differ in its last digit across platforms is printed rounded.
- A block that cannot run in the browser (it writes a file, starts a thread) is a plain block, followed by one
  sentence that says it has no Run button and why. That sentence is the only caveat of its kind the page needs.
- A page shows a few examples, not a script library. A long script goes in `examples/` and gets a page of its own.
- An excerpt is marked as one and names the file it is cut from.
- When a tutorial step adds lines to the program of the step before, show the added lines in a plain block after
  the run block and say where they go; the page's test runs the two together.
- A script under `examples/` that a page shows whole is part of the site: its comments, docstrings and prints
  follow these rules.
- Some messages of the library carry a rule id in brackets (validation and preflight errors). Do not show such a
  message: print the fields you need, or the exception's type.
- Code blocks in pages are formatted by `ruff format`, which reads Markdown: run it before you compare a block
  with its output.

## Figures

A page about something spatial or visual has a figure, since a layout, a traffic rule or a screen is slower to
read than to see.

- **Map frames**: `node studio/harness/render.mjs <out-dir>` renders the fixtures of `studio/fixtures/map` to PNG
  (the output directory must be outside `studio/`). Use it for the map of a plant, a network or a traffic case.
- **Studio screenshots**: from a real recording, captured by `node scripts/docs/studio_screenshots.mjs [out-dir]`
  (Playwright; the script serves each recording with `simulatte view` and is where every capture of the site is
  defined, so add yours to it). In a tutorial or how-to the recording is made by the page's own program, which the
  script reads out of the page, so that the picture shows what the reader will get; elsewhere by a script in
  `examples/`. Capture scripts live under `scripts/docs/`, never under `studio/`, whose files are fingerprinted
  into the built assets. A page's content column is about 700 pixels wide, and an image is shrunk to it: capture at
  scale 1.5 in a window no wider than the picture needs, 1000 pixels for a whole window and a 720-pixel canvas
  for a map alone. Cut an image that would still be shrunk below about two thirds to the part the page talks
  about, and look at every image at 700 pixels before you commit it. Keep an image under about 450 kB. Write beside
  the image, in an HTML comment, the program, the seed and the time of the frame.
- **Annotations**: numbered marks drawn by the capture script, and a numbered list under the image that says what
  each mark is.
- **Mermaid** for flows and state machines (the fence is configured in `zensical.toml`).
- **Schematic drawings** (a network of more than a few nodes, a plant with its parts named, a deadlock shape):
  SVG drawn by a script under `scripts/docs/` (`intralogistics_figures.py` and the plant's are the models), so
  that the figure can be made again.

The harness and the capture script need the Studio workspace installed (`pnpm install` in `studio/`), and under
pnpm they need `CI=true` when there is no terminal.

Images go in `docs/assets/` (Studio's in `docs/assets/studio/`), with alt text that says what the figure shows.
A caption, when the reader must look at a particular thing, is a paragraph in italics under the image. Look at
every image before you commit it and check that it shows what its alt text says. When your rewrite leaves an image
unused, remove it from the repository.

## Docstrings

Docstrings of public names are rendered into the API reference, so they are part of the site and follow the same
rules: nothing internal, the present only. The first line says what the name does. A public function or method that
is documented has `Args:` and `Returns:` (and `Raises:` when the caller must handle it), in Google style;
`Attributes:` for the fields of a record, `Yields:` and `Warns:` where they apply. Refer to another name with a
Sphinx role (``:class:`Fleet` ``, ``:meth:`Fleet.assign` ``): `scripts/docs/griffe_roles.py` turns it into a link
on the API pages. A list in a docstring needs a blank line before it. The reason
for a design goes in a comment beside the code, in plain words, not in the docstring.

## When a feature changes

1. Find where the feature is stated: its reference page first (routing table), then the pages that link to it.
2. Change the reference page so that it states the new rule. Change tutorials and how-tos only where their steps or
   output change, and run them again.
3. Update the docstrings and, if the public agent skills under `skills/` mention it, those.
4. Add the changelog entry; if a user must change code, add it to the upgrading note. Nowhere else does the site
   say that something changed.
5. A new page takes one type, opens as described above, and is added to the navigation in `zensical.toml`.

## Tests of the pages

Each section's pages are held by tests: `tests/test_docs_run_blocks.py` (entry pages, intralogistics, plant),
`tests/test_docs_production.py`, `tests/test_docs_observe.py`, `tests/layout/test_acceptance.py` (the layout
examples), `tests/intralogistics/plant/test_guide.py` (the plant how-tos' projects). They run every `{ .run }`
block and compare it with the output shown, run the plain programs as scripts, and compare embedded scripts with
their files. A new page with a program is added to its section's table there; a page that moves takes its tests
with it. The event catalogue and the command-line page are compared with the code by `tests/test_docs_observe.py`.

## Moving and splitting pages

A page keeps its path while its subject stays the same. When its title or subject changes, or it is split, the new
pages get paths in their section's directory and the old path becomes a `template: redirect.html` stub to the
page that took over its main subject. A stub keeps the URL but not the anchors, so whoever moves a page also
repairs every link to it across the site, anchors included (`grep -rn 'old-name.md' docs/ README.md
CONTRIBUTING.md`); those link edits are allowed in pages you do not own. The build prints a warning for a dead
anchor: read its output. Link to a page another writer will move at its present path.

In `zensical.toml` edit the block of your own section; when a page of yours belongs in another section, add that
one entry there and say so in your report.

The README mirrors the site in four places, which change together with the home page: "What is Simulatte?", the
first example, the installation commands and the citation.

## Development files

`specs/` and `plans/` hold design notes and plans. They are committed on feature branches, so that reviewers and
workers can read them, and removed in a commit before the merge to `main`. They are not archived: what a reader of
the code needs is written in the code, in plain words. `main` tracks neither directory.

Code follows the same rule as the site, since what it would point at is gone. A comment, a test name, a message, a
benchmark's header or a CI file carries no code of a development file, no path into `specs/` or `plans/`, and no
record of the work ("as first built", "the review added", what an earlier version did, the date, host or commit of
a measurement). Write the rule or the reason itself where it stands, and take the reference out when the text
around it already says it. Do not replace a code by a vaguer pointer ("see the specification"). A measured figure
that a reader of the code needs stays as a plain statement, with the `benchmarks/` script that reproduces it.

Names that are part of behaviour stay, in code and where the site quotes them as code: a value a test or a user's
program compares (the rule ids of `PLANT_RULE_IDS`, the `rule` of a `Problem`, a message's text), a command-line
option value, the file name of a fixture, and anything a trace or a store records.

## The checks

Counts of internal references are held under ceilings in `tests/docs_internal_ceilings.json`: one per page under
`docs/`, and one per package (directory) for the docstrings under `src/simulatte`. A page or package that is not
listed has a ceiling of 0, so a new page starts clean. The ceilings only go down.

A new page is added to `"migrated"` in that file (redirect stubs too), keeping the list sorted: it then has no
ceiling and no paragraph over the limit. After removing references, lower the ceilings:

```bash
uv run python scripts/check_docs_internal.py --update
```

Before you report:

```bash
uv run --all-extras ruff format --check
uv run --all-extras zensical build
uv run --all-extras python scripts/check_docs_links.py
uv run --all-extras pytest tests/test_docs_links.py tests/test_docs_internal.py tests/test_docs_run_blocks.py --no-cov
```

Then open your pages in the built site (`uv run --all-extras zensical serve`) and look at them: admonitions,
tables, images, Run buttons and redirects. No check sees a block that renders as raw text.

The pattern catches the shapes it can tell from ordinary names. A bare `R1` or `W7` in running text passes it, and
so do seeds, hashes, "the design", "the review" and "as first built". The check is a floor; the rules above are the
standard.

The check reads pages and docstrings only. Comments, test names, messages, benchmarks and CI files follow the rule
for code under "Development files" and no test counts them, so read what you change:

```bash
grep -rnE '(specs|plans)/|§|\b(SR|AC)-[0-9]{2}|\b[A-Z]-[0-9]{2}\b|\bW[0-9]{2,3}\b' src tests benchmarks studio .github
```

A hit that is a name of behaviour (see "Development files") stays.
