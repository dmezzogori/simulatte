# Warehouse plan 5 (Studio draws the warehouse): acceptance record

The record of plan 5 ([`plans/2026-12-02-warehouse-5-studio.md`](../../plans/2026-12-02-warehouse-5-studio.md)). Task
62 created it with its headings; each task adds to the headings below, and Task 70 completes it. Every changed
expectation, re-pinned digest, regenerated fixture and regenerated image is listed with its cause (task number and
design item).

## Result

Not yet complete. Task 62 is in: the `warehouse-sprites` fixture, the components frame check and the six shots that
Tasks 63 to 67 draw from. Task 63 is in: the map model of the new kinds and the fill cache (no drawing yet).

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
| `studio/packages/scene/test/components.test.ts`, "gives the new kinds plain glyphs..." (was line 50: `expect(map!.facilities.some((f) => NEW_KINDS.has(f.kind))).toBe(false)`) | 63 (P8, P11, design §7) | The assertion that no facility is of a new kind is gone: the stand, rack, staging area and dock of the components frame are now map items (the model holds the kinds that have a placement). It is replaced by a test that each is an item with its kind, count and fill and that the dock's `shape.truck` is `truck-1`, and that no item is a truck. The glyph assertions of the same test (plain glyph, placed, on the map; the truck off the map) are unchanged. |
| `components.test.ts`, "builds every map item of another kind as the same frame without the entities of the new kinds" (was lines 53 to 59: `expect(bare.map).toEqual(map)`) | 63 (design §7) | The whole model can no longer equal the frame without the new kinds: its `facilities` now also hold them. The test now compares the facilities of the other kinds with those of the bare frame, and the rest of the model (strips, nodes, zones, vehicles with their goals and labels, wait lines, traffic, requests) with `facilities` set aside; the glyphs and links of the other kinds still equal. Renamed "builds everything else as the same frame without the entities of the new kinds". |
| `components.test.ts`, "builds the Overview panel..." (was lines 67 to 74: the facility lines were chargers and parking only) | 63 (design §7) | The Overview lists every facility item, so it now also lists `Dock`, `Line output`, `Rack` and `Staging` (in natural id order), each in the generic form `<label> · <count> · <skus>` (`Rack · 23 / 24 · case 23`, `Dock · 4 / 6`, `Line output · case 1`) until Task 66 gives each kind its line. |
| `components.test.ts` header (lines 8 to 13) | 63 | The comment said the model does not hold the new kinds; it now says the model holds them and the map draws them as plain glyphs until Tasks 64 and 65. |
| `map-items.test.ts`, `describe.test.ts` (existing cases), `pick.test.ts`, `overview.test.ts` | 63 | No existing assertion changed. A buffer of capacity 0 or of a capacity that is not an integer now has no fill (it had `{occupied: 0, capacity: 0}` for 0), as the brief fixes; no existing test pinned that. |
| Stored images (`studio/browser/map.spec.ts-snapshots/`) | 63 | Unchanged: the seven shots compare equal in the Linux arm64 Playwright container (`14 passed`); the sprites fixture holds no new kind, and the new kinds still draw as plain glyphs. |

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

Task 63's own choices (the brief and the plan were silent):

- The fill cache key also includes the identity of `skus`, since the fill reads it (the plan names `pallets`,
  `reserved`, `exits` and `capacity`). A holder's maps change together, so this costs no recomputation in a recording.
- `StaticMap.generation` also counts a rebuild of the floor geometry for the same layout object (nodes that moved), not
  only a new layout object and rack or staging constants that differ: the static layer must repaint on all of them
  once its signature stands on the generation (Task 64).
- A capacity beyond 4,194,304 positions, a count of verticals, rows or columns beyond 65,536 and a staging area of more
  than 4,194,304 cells are taken as not recorded (a malformed recording must not allocate without bound).
- `positionPoint` of a rack that records no `depth` or `aisle_width`, or whose vertical has no placed aisle node, is the
  rack's centre; of the stand of a production line, the line's centre until Task 65 draws the output square.
- `describe` and `selectableOf` hold the truck of a dock (a ref to `T1` in a mission line selects it) besides the ids of
  `MapModel.parts`.
