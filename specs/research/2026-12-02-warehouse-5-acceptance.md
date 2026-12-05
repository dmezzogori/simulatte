# Warehouse plan 5 (Studio draws the warehouse): acceptance record

The record of plan 5 ([`plans/2026-12-02-warehouse-5-studio.md`](../../plans/2026-12-02-warehouse-5-studio.md)). Task
62 created it with its headings; each task adds to the headings below, and Task 70 completes it. Every changed
expectation, re-pinned digest, regenerated fixture and regenerated image is listed with its cause (task number and
design item).

## Result

Not yet complete. Task 62 is in: the `warehouse-sprites` fixture, the components frame check and the six shots that
Tasks 63 to 67 draw from.

## Recorded state

The recorded state that Studio draws is the one the components record as built (`snapshot()` of `buffer.py`,
`stand.py`, `rack.py`, `staging.py` and `dock.py`), and, for `production_line`, the one plan 3, Task 40 fixes (kind
`production_line`; `state`, `batch`, `since`, `until`, and the constants `stand` and `index`). Nothing is added to a
recording by this plan. Task 62's fixture follows these schemas; a truck is in `state` only, and every map of a
holder is empty in `initialState`.

## Fixtures and baselines

| Fixture or image | Task | What changed and why |
|------------------|------|----------------------|
| `studio/fixtures/map/warehouse-sprites.json` | 62 (P10) | New. Hand-built by `warehouse_sprites_frame()` in `tests/fixtures/traces/generate_map_frames.py`: two racks, a staging area, two docks with one truck, two stands, a buffer, three production lines with their stands, eight vehicles, at 50 s. Layout schema 1.2 (resolved placements 1.0). The `sprites` fixture and its stored image are untouched. |
| `studio/fixtures/map/components.json` | 62 | Not regenerated and unchanged: `check_components` gained the fact that at least two rack verticals hold a pallet, and the frame at 1340 s already satisfies it (the rack holds 23 pallets in all four verticals). |
| Stored images (`studio/browser/map.spec.ts-snapshots/`) | 62 | None added or changed: Task 62 adds shots to the render harness only (browser specs and images are Task 67). The seven images pass unchanged. |

## Bench

Not measured yet (Task 68).

## Gates

Task 62: see the task report for the output of each gate.

## Decisions

Plan 5's decisions P1 to P11 are copied here by Task 70. Task 62's own choices:

- The outlines of the rack, staging area and dock targets in `warehouse_sprites_frame()` are computed with
  `outline_box`, the function the components' outline rules end in; the generator asserts the three that the plan
  states (`R1`, `R2`, `SA1`) against the plan's numbers.
- The stand of a production line (`L1s` to `L3s`) is placed at its line's position, as the layout's rule places two
  facilities of one node.
