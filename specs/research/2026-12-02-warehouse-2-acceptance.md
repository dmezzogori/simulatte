# Warehouse release, plan 2: acceptance record

Branch `feature/warehouse`, design `specs/2026-12-02-warehouse-design.md`, plans `plans/2026-12-02-warehouse-2*.md`.
Each task of plan 2 that changes or deletes a test of plan 1, or runs a gate, adds to this record.

## Result

In progress. Task 22 (layout kinds of 0.19.0: outlined placement, schema 1.2, `layered-v3`) is done; no pinned layout
hash, digest or trace fixture moved.

## Changed expectations

Every test of plan 1 whose expectation changes, and every test deleted, with its old and new value and its cause (a task
number and a design or companion item).

| Test id | Old | New | Cause |
|---|---|---|---|
| `tests/core/test_public_api.py::test_the_exports_of_0_19_0` | the pinned `EXPORTS` of plan 1 | plus `Stand` (Task 23), `Rack`, `RackSlot`, `RackSide` (Task 24) and `StagingArea`, `Lane`, `Side` (Task 25) | Tasks 23 to 25; design §5.2, §5.6 |

## Lane evidence

## Gates

## Decisions

Decisions that plan 2 takes (D1 to D8 of `plan-common.md`) are copied here by Task 32.
