# The warehouse release: how the plans are executed

This file applies to every plan `plans/2026-12-02-warehouse-*.md`. It was approved by Davide on 2026-12-02. Where
it and a plan disagree on a point below, this file holds.

**Specs:** `specs/2026-12-02-warehouse-design.md` (architecture, decisions `W1` onwards) and
`specs/2026-12-02-plant-warehouse-model.md` (the rules of the plant model). Read both before any task.

## Stages

One coordinator session assigns the stages. Each stage is carried out by a fresh implementer session, by
subagent-driven development, on branch `feature/warehouse` in the worktree `.worktrees/warehouse`, one stage after
another. Stage 7 alone runs beside the others, on its own branch and worktree from `feature/warehouse`, and is
rebased onto it before the final review.

| Stage | Plan file | Tasks | Review by a separate reviewer session after it |
|---|---|---|---|
| 1 | `1a-groundwork` | 1–7 | yes |
| 2 | `1b-fleet-layer` | 8–11 | no |
| 3 | `1c-migration` | 12–20 | yes |
| 4 | `2-components` | 21–32 | yes |
| 5 | `3a-configuration-and-builder`, `3b-rules-and-slots`, `3c-trace-kpis-failures` (one session each) | 33–50 | yes, after 3c |
| 6 | `4-demand-and-policies` | 51–60 | no |
| 7 | `5-studio` (from the end of stage 4) | 61–70 | no |
| 8 | the whole branch | | yes, before the release |

A stage starts only when the coordinator has checked the result note of the stage before it against the diff and
the gates. A review's findings are fixed by a session the coordinator assigns before the next stage starts.

## Models

- Inside an implementer session, subagents are chosen per task: Sonnet for routine implementation and for the
  migration of test groups; Opus for delicate code (the travel executor, the reservation controller, lanes, the
  coordinator's decision round, the sizer); Fable for the review of a task whose diff is risky.
- Reviewer sessions between stages run on Mythos.

## Commits and tests

- Conventional commits, signed by the host key, linear history. No merge, tag, version change or push unless the
  coordinator's assignment says so.
- A commit of a task is made with `SKIP=pytest` in the environment, so that the pre-commit hooks run ruff and the
  type checker and not the whole suite. The configuration of the hooks is not changed.
- Before a task is committed, the test files the task names, and the test files of every module the task
  touched, pass.
- At every gate a plan names, and at the end of every stage, the whole suite is run with coverage
  (`uv run --all-extras pytest -n auto`; amended 2026-12-08: with at most four workers, `-n 4`, under the "Processes and memory" rule) and must pass under the coverage floor. Its last lines of output, the
  commit it ran on and the machine are recorded in the stage's result note. A stage is not reported as done on a
  suite that was not run on its final commit.
- The reviewer of a stage runs the whole suite again on the stage's final commit.

## When the maintainer is needed

An implementer or reviewer that needs Davide's input (a ruling a plan marks as his, a gate that fails in a way
the plan does not cover, a measured result the plan sends to him, a permission) sends him a push notification
that states the question in one or two sentences, and waits. It does not guess, and it does not ask the
coordinator to decide in his place.
Amended 2026-12-08: since 2026-12-06 Davide has delegated every decision of the release to the coordinator session,
so a session that needs a ruling asks the coordinator in its final message and does not notify him.

## Result note

At the end of its stage a session writes `specs/research/2026-12-02-warehouse-stage-<n>-result.md` and commits it:
the tasks done with their commits; each gate with its command, its outcome and where the output is recorded; every
expectation of an existing test that changed, with its cause; every decision taken that the plans did not fix;
what is left open and for whom. The note states what was verified and what was not.

## Processes and memory

Added on 2026-12-05, after a trace of a world that never ends, left running by a session that had finished, grew to
124 GB on bigboss. These rules bind every session of the release and every subagent it starts.

- A session runs at most four worker processes in total (pytest-xdist workers, `--jobs` of a benchmark, probes), and
  never two batches at once.
- Every probe or stress run has a bound: an event or step cap, or a wall-clock timeout.
- No batch is started detached from its session (no `nohup`, `disown`, `setsid` or background job that outlives it).
- A session checks for its own leftover processes, and stops them, before and after each batch and at its end. It
  reports processes it did not start, without stopping them.
- A subagent is given the absolute path of the worktree it works in and works nowhere else.
