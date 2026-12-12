import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { openRecording, type Cursor, type TraceEvent } from "@simulatte/trace";
import { Projector } from "../src/project";
import { staticGeneration, type Fill, type MapModel } from "../src/map/model";
import { HolderFills } from "../src/map/fill";
import { loadFrame } from "./fixtures";

const frame = loadFrame("warehouse-sprites");
const initial = frame.initialState ?? frame.state;
const mapOf = (projector: Projector, from: PreparedFrame): MapModel => {
  const map = projector.project(from).map;
  if (!map) throw new Error("no map");
  return map;
};
/** What the frame holds that has a fill: B1, R1, R2, SA1, S1, S2, the truck T1 and the stands L1s to L3s. */
const FILLS = 10;
const fillOf = (map: MapModel, id: string): Fill => map.facilities.find((f) => f.id === id)!.fill!;
const edit = (from: PreparedFrame, id: string, fields: Record<string, unknown>): PreparedFrame => ({
  ...from,
  state: { ...from.state, [id]: { ...from.state[id]!, ...fields } },
});

describe("the fill cache of a Projector", () => {
  it("computes each fill once for a frame, however many times it is projected", () => {
    const projector = new Projector(initial);
    mapOf(projector, frame);
    expect(projector.computedFills).toBe(FILLS);
    mapOf(projector, frame);
    mapOf(projector, { ...frame, time: 60 });
    expect(projector.computedFills).toBe(FILLS);
  });

  it("computes a fill again when its maps are replaced by equal copies, and gives an equal fill", () => {
    const projector = new Projector(initial);
    const before = fillOf(mapOf(projector, frame), "R1");
    const rack = frame.state["R1"]!;
    const copy = edit(frame, "R1", { pallets: { ...(rack["pallets"] as object) } });
    const after = fillOf(mapOf(projector, copy), "R1");
    expect(projector.computedFills).toBe(FILLS + 1);
    expect(after).toEqual(before);
    expect(after).not.toBe(before);
  });

  it("keeps the fill while the maps are the same objects, whatever else of the entity changes", () => {
    const projector = new Projector(initial);
    const before = fillOf(mapOf(projector, frame), "R1");
    const other = fillOf(mapOf(projector, edit(frame, "R1", { serving: {}, label: "Rack one" })), "R1");
    expect(projector.computedFills).toBe(FILLS);
    expect(other).toBe(before);
  });

  it("drops the entry of an entity that is not in the frame", () => {
    const projector = new Projector(initial);
    mapOf(projector, frame);
    const { T1: _truck, ...rest } = frame.state;
    mapOf(projector, { ...frame, state: rest });
    expect(projector.computedFills).toBe(FILLS);
    mapOf(projector, frame);
    expect(projector.computedFills).toBe(FILLS + 1);
  });

  it("counts the occupied slots of each vertical once per fill", () => {
    const fills = new HolderFills();
    const rack = frame.state["R1"]!;
    expect([...fills.rack("R1", rack, 2, 3, 4)]).toEqual([3, 0, 1, 0]);
    expect(fills.rack("R1", rack, 2, 3, 4)).toBe(fills.rack("R1", rack, 2, 3, 4));
    expect(fills.computed).toBe(1);
    // the slots of another shape of the same rack
    expect([...fills.rack("R1", rack, 2, 1, 4)]).toEqual([2, 0, 1, 0]);
    expect([...fills.rack("R1", rack, 0, 3, 2)]).toEqual([0, 0]);
    expect([...fills.rack("R1", { ...rack, capacity: 0 }, 2, 3, 2)]).toEqual([0, 0]);
    expect(fills.fill("R1", { ...rack, capacity: 2.5 })).toBeNull();
    // a vertical of more than 65,535 slots would wrap a Uint16 count: not recorded, all zero
    const big = { ...rack, capacity: 70000, pallets: { "R1/0": "P-1", "R1/1": "P-2" }, reserved: {}, exits: {} };
    expect([...fills.rack("R1", big, 256, 256, 2)]).toEqual([0, 0]);
    expect([...fills.rack("R1", big, 255, 257, 2)]).toEqual([2, 0]);
  });
});

describe("the static generation of a Projector's models", () => {
  it("is outside the compared model: a fresh Projector and one that projected another layout first give equal models", () => {
    const fresh = new Projector(initial);
    const used = new Projector(initial);
    mapOf(used, loadFrame("sprites"));
    const a = mapOf(fresh, frame),
      b = mapOf(used, frame);
    expect(b).toEqual(a);
    expect(staticGeneration(b)).toBeGreaterThan(staticGeneration(a));
    expect(staticGeneration(a)).toBeGreaterThan(0);
  });

  it("stays while the layout object and the constants stay, and grows when either changes", () => {
    const projector = new Projector(initial);
    const first = staticGeneration(mapOf(projector, frame));
    expect(staticGeneration(mapOf(projector, { ...frame, time: 60 }))).toBe(first);
    // another frame of the same layout whose pallets differ builds no static geometry
    const moved = edit(frame, "R1", { pallets: {} });
    expect(staticGeneration(mapOf(projector, moved))).toBe(first);
    // a rack constant that differs rebuilds the rack's geometry
    const wider = staticGeneration(mapOf(projector, edit(frame, "R1", { aisle_width: 4 })));
    expect(wider).toBeGreaterThan(first);
    expect(staticGeneration(mapOf(projector, edit(frame, "R1", { aisle_width: 4 })))).toBe(wider);
    // a new layout object, equal or not
    const again = staticGeneration(mapOf(projector, { ...frame, layout: { ...frame.layout! } }));
    expect(again).toBeGreaterThan(wider);
    expect(staticGeneration(mapOf(projector, { ...frame, layout: frame.layout }))).toBeGreaterThan(again);
  });

  it("is 0 for a model that no projector made", () => {
    expect(staticGeneration({ ...mapOf(new Projector(initial), frame) })).toBe(0);
  });
});

/** The ids of the holders an event changes, as the fill cache sees them. */
const HOLDER_KINDS = new Set(["buffer", "stand", "rack", "staging_area", "dock", "truck"]);
const HOLDER_FIELDS = new Set(["pallets", "reserved", "exits", "skus", "capacity", "truck"]);
function touchedBy(events: readonly TraceEvent[], from: Cursor, to: Cursor, kinds: Record<string, string>): Set<string> {
  const touched = new Set<string>();
  for (const event of events) {
    if (event.seq <= from[1] || event.seq > to[1]) continue;
    for (const op of event.deltas) {
      const id = op[1] as string;
      const kind = op[0] === "create" ? String(op[2]) : kinds[id];
      if (kind !== undefined && HOLDER_KINDS.has(kind) && (op[0] === "create" || op[0] === "retire" || HOLDER_FIELDS.has(String(op[2]))))
        touched.add(id);
    }
  }
  return touched;
}

describe("the fill cache across a replay (Review Focus 1)", () => {
  it("shows at every cursor what a fresh Projector shows, and recomputes only what changed", async () => {
    const bytes = readFileSync(
      new URL("../../../../tests/fixtures/traces/generated/example_components.simtrace", import.meta.url),
    );
    const recording = await openRecording(new Uint8Array(bytes).buffer);
    const trace = recording.trace;
    const replay = trace.replay();
    const start = trace.initialState!;
    const kinds = Object.fromEntries(Object.entries(start).map(([id, fields]) => [id, String(fields["$kind"])]));
    // the trucks are created during the run
    const events = [...(await trace.chunkEvents(1)), ...(await trace.chunkEvents(2))];
    const inChunk = (await trace.chunkEvents(1)).filter((e) => e.deltas.length > 0);
    for (const event of events) for (const op of event.deltas) if (op[0] === "create") kinds[op[1] as string] = String(op[2]);

    const at = (i: number): Cursor => [inChunk[i]!.t, inChunk[i]!.seq];
    const frameAt = (cursor: Cursor, state: PreparedFrame["state"]): PreparedFrame => ({
      time: cursor[0],
      cursor,
      mode: "exact",
      state,
      initialState: start,
      layout: trace.layout as PreparedFrame["layout"],
      catalog: {},
      kpis: {},
      diagnostics: [],
      crossedEvents: [],
      crossingsComplete: true,
    });
    const rackOf = (projector: Projector, cursor: Cursor, state: PreparedFrame["state"]): Fill =>
      fillOf(mapOf(projector, frameAt(cursor, state)), "Rack");

    const projector = new Projector(start);
    const forward = Array.from({ length: 20 }, (_, i) => 20 + 12 * i);
    const sequence = [...forward, forward[2]!, ...Array.from({ length: 6 }, (_, i) => 100 + 15 * i)];
    expect(inChunk.length).toBeGreaterThan(Math.max(...sequence));
    let previous: Cursor | null = null,
      previousFill: Fill | null = null,
      seeks = 0,
      previousIndex = -1,
      full = 0,
      untouched = 0,
      touchedRack = 0;
    for (const index of sequence) {
      const cursor = at(index);
      const state = await replay.prepare(cursor);
      const before = projector.computedFills;
      const mine = rackOf(projector, cursor, state);
      const computed = projector.computedFills - before;
      expect(mine).toEqual(rackOf(new Projector(start), cursor, state));
      if (previous === null || index < previousIndex) {
        // the first frame, and a seek backward: the replay restarts from the chunk's snapshot, new objects everywhere
        expect(computed).toBeGreaterThanOrEqual(3);
        full = computed;
        if (previousFill !== null) {
          // the seek crosses a change of the rack: it shows the earlier fill, never the later one
          expect(mine).not.toEqual(previousFill);
          seeks++;
        }
      } else {
        const touched = touchedBy(events, previous, cursor, kinds);
        if (touched.size === 0) {
          expect(computed).toBe(0);
          untouched++;
        } else expect(computed).toBeGreaterThanOrEqual(1);
        expect(computed).toBeLessThanOrEqual(touched.size);
        if (touched.has("Rack")) touchedRack++;
      }
      previous = cursor;
      previousFill = mine;
      previousIndex = index;
    }
    // the sequence has steps that changed nothing and steps that changed the rack, and the seek recomputed them all
    expect(seeks).toBe(1);
    expect(untouched).toBeGreaterThan(0);
    expect(touchedRack).toBeGreaterThan(0);
    expect(full).toBeGreaterThanOrEqual(3);

    // a cursor in the next chunk: the replay restarts from that chunk's snapshot, so every fill is computed again
    const next = (await trace.chunkEvents(2)).filter((e) => e.deltas.length > 0)[5]!;
    const cursor: Cursor = [next.t, next.seq];
    const state = await replay.prepare(cursor);
    const before = projector.computedFills;
    expect(rackOf(projector, cursor, state)).toEqual(rackOf(new Projector(start), cursor, state));
    const fresh = new Projector(start);
    rackOf(fresh, cursor, state);
    expect(projector.computedFills - before).toBe(fresh.computedFills);
  });
});
