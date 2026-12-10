import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { Session, type PreparedFrame } from "@simulatte/playback";
import { openRecording } from "@simulatte/trace";
import { Projector } from "../src/project";
import type { DockShape, FacilityKind, LineShape, MapModel } from "../src/map/model";
import { overview } from "../src/map/overview";
import { describe as describeEntity } from "../src/map/describe";
import { cellsAlong, mergeFactor } from "../src/draw/holders";
import { loadFrame } from "./fixtures";

/**
 * The frame of examples/plant_warehouse.py (SR-01) with seed 19 at 1912 s, the first whole second at which the line is
 * not free, a truck at the dock holds at least two pallets with a vehicle inside it, the rack holds at least four
 * pallets and both staging areas hold pallets (plan 5, Task 69). Every kind of the plant comes from the recording:
 * nothing is added by hand.
 */
const FACILITY_KINDS = new Set<string>([
  "buffer",
  "stand",
  "production_line",
  "rack",
  "staging_area",
  "dock",
  "parking_area",
  "charging_station",
] satisfies FacilityKind[]);

const mapOf = (frame: PreparedFrame, projector = new Projector(frame.initialState ?? frame.state)): MapModel =>
  projector.project(frame).map!;

/** The placements of the frame's layout, by entity id. */
const placements = (frame: PreparedFrame): Record<string, unknown> =>
  (frame.layout!["resolved"] as { placements: Record<string, unknown> }).placements;

describe("plant", () => {
  const frame = loadFrame("plant");
  const map = mapOf(frame);
  const item = (id: string) => map.facilities.find((f) => f.id === id)!;
  const facilityIds = Object.entries(frame.state)
    .filter(([id, fields]) => FACILITY_KINDS.has(String(fields["$kind"])) && id in placements(frame))
    .map(([id]) => id)
    .sort();

  it("projects the recorded instant with a map", () => {
    expect(map).toBeTruthy();
    expect(map.time).toBe(1912);
    expect(facilityIds).toEqual([
      "area-0.0",
      "area-0.1",
      "dock-D0",
      "line-L1",
      "parking-A",
      "parking-B",
      "parking-C",
      "rack-W0",
      "stand-L1",
      "station-A",
      "station-B",
      "station-C",
    ]);
  });

  it("makes every placed facility an item, apart from the line's stand, which is part of the line", () => {
    expect(map.facilities.map((f) => f.id).sort()).toEqual(facilityIds.filter((id) => id !== "stand-L1"));
    for (const f of map.facilities) expect(f.kind).toBe(frame.state[f.id]!["$kind"]);
    expect(map.parts).toEqual([{ id: "stand-L1", of: "line-L1" }]);
    const line = item("line-L1").shape as LineShape;
    expect(line).toMatchObject({ kind: "production_line", state: "awaiting_pickup", stand: "stand-L1" });
    expect(line.output).toMatchObject({ capacity: 1, occupied: 1 });
  });

  it("shows each holder's fill", () => {
    expect(item("rack-W0")).toMatchObject({ kind: "rack", count: "4 / 24" });
    expect(item("area-0.0")).toMatchObject({ kind: "staging_area", count: "3 / 33" });
    expect(item("area-0.1")).toMatchObject({ kind: "staging_area", count: "6 / 33" });
    expect(item("dock-D0")).toMatchObject({ kind: "dock", count: "order-1 · 2 / 33", fill: null });
  });

  it("gives the dock the truck at it, with the vehicle inside", () => {
    const dock = item("dock-D0").shape as DockShape;
    expect(frame.state["dock-D0"]!["truck"]).toBe("truck-order-1");
    expect(dock.truck).toMatchObject({ id: "truck-order-1", capacity: 33, inside: "C-1" });
    expect(dock.truck!.fill).toMatchObject({ occupied: 2 });
    expect(map.facilities.some((f) => f.kind === ("truck" as string))).toBe(false);
  });

  it("makes every vehicle a vehicle item", () => {
    const vehicles = Object.keys(frame.state).filter((id) => frame.state[id]!["$kind"] === "agv").sort();
    expect(vehicles).toEqual(["A-1", "B-1", "C-1"]);
    expect(map.vehicles.map((v) => v.id).sort()).toEqual(vehicles);
  });

  it("builds an Overview line for each facility", () => {
    const panel = overview(map, { filter: "", waitingOnly: false }, frame.state);
    expect(panel.facilities.map((l) => l.id).sort()).toEqual(map.facilities.map((f) => f.id).sort());
    expect(panel.facilities).toHaveLength(11);
  });

  it("projects the same model from a fresh projector and from one that projected the components frame first", () => {
    const components = loadFrame("components");
    const used = new Projector(frame.initialState ?? frame.state);
    used.project(components);
    expect(mapOf(frame, used)).toEqual(mapOf(frame));
  });

  it("places each facility within its footprint's reach of each node it is bound to", () => {
    const nodes = new Map(map.nodes.map((n) => [n.id, n]));
    for (const f of map.facilities) {
      expect(f.nodes.length, f.id).toBeGreaterThan(0);
      // half the footprint's diagonal, and the metre the beside rule keeps between a line and its node
      const reach = Math.hypot(f.width, f.depth) / 2 + 1;
      for (const id of f.nodes) {
        const node = nodes.get(id)!;
        expect(node, `${f.id} ${id}`).toBeDefined();
        expect(Math.hypot(f.x - node.x, f.y - node.y), `${f.id} ${id}`).toBeLessThanOrEqual(reach);
      }
    }
  });

  it("draws the rack's cells without overlap although its verticals are closer than its bay", () => {
    // rack-W0: bay_width 1.2 pads the outline (5.0 to 10.9) by 0.6 at each end, while the verticals of a span are
    // 0.9 m apart and the two spans 1.1 m (aisle nodes at x = 5.6, 6.5, 7.4, 8.5, 9.4, 10.3; centre 7.95)
    const rack = item("rack-W0"),
      shape = rack.shape!;
    if (shape.kind !== "rack") throw new Error("rack-W0 is not a rack");
    const cells = cellsAlong(rack, shape).map((c) => [c!.a0, c!.a1]);
    const expected = [
      [-2.95, -1.9],
      [-1.9, -1.0],
      [-1.0, 0.0],
      [0.0, 1.0],
      [1.0, 1.9],
      [1.9, 2.95],
    ];
    cells.forEach(([a0, a1], v) => {
      expect(a0).toBeCloseTo(expected[v]![0]!, 9);
      expect(a1).toBeCloseTo(expected[v]![1]!, 9);
    });
    // the narrowest cell, 0.9 m, sets the merge factor: 3 px needs 4 verticals at 1 px per metre (not 3, as 1.2 m gives)
    expect(mergeFactor(shape, 1)).toBe(4);
  });
});

describe("a parking area with a vehicle on its way (I6)", () => {
  // examples/plant_warehouse.py's recording at 772 s: parking-A records parked [] and reserved ["A-1"], capacity 1,
  // while A-1 drives to it empty
  it("counts the reserved place on the map, in the Overview line and in the click detail", async () => {
    const bytes = readFileSync(new URL("../../../../tests/fixtures/traces/generated/example_plant.simtrace", import.meta.url));
    const recording = await openRecording(new Uint8Array(bytes).buffer);
    const session = new Session(recording);
    const frame = await session.prepare({ mode: "continuous", time: 772, cursor: null });
    session.dispose();
    expect(frame.state["parking-A"]).toMatchObject({ parked: [], reserved: ["A-1"], capacity: 1 });
    const map = mapOf(frame);
    expect(map.facilities.find((f) => f.id === "parking-A")!.count).toBe("1 / 1");
    const panel = overview(map, { filter: "", waitingOnly: false }, frame.state);
    expect(panel.facilities.find((l) => l.id === "parking-A")!.text).toBe("parking-A · 1 / 1 · 1 reserved");
    expect(panel.vehicles.flatMap((g) => g.lines).find((l) => l.id === "A-1")!.text).toMatch(/^A-1 · empty → parking-A · /);
    const lines = describeEntity(map, frame.state, "parking-A")!;
    expect(lines.slice(0, 3).map((l) => l.text)).toEqual(["parking-A · parking area", "Parked 0 of 1", "Reserved 1: A-1"]);
    expect(lines[2]!.refs).toEqual(["A-1"]);
  });
});
