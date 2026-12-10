import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector, type Projection } from "../src/project";
import { onMap } from "../src/draw/pick";
import { overview } from "../src/map/overview";
import { loadFrame } from "./fixtures";

/**
 * The frame of examples/intralogistics_components.py at 1340 s: a stand, a rack, a staging area and a dock with its
 * truck, three fleets under a reservation controller. The map model holds them (plan 5, Task 63): a stand, a rack, a
 * staging area and a dock are items, and the truck is the shape of its dock. The map draws them as sprites (Tasks 64
 * and 65); the projection still lists a plain glyph for each, which the viewer uses only where no sprite is drawn
 * (a registered renderer, a trace without a map), and a truck, which is never placed, has none on the map.
 */
const NEW_KINDS = new Set(["stand", "rack", "staging_area", "dock", "truck"]);

const project = (frame: PreparedFrame): Projection => new Projector(frame.initialState ?? frame.state).project(frame);

/** The frame without the entities of the new kinds, in the state and in the initial state. */
const withoutNewKinds = (frame: PreparedFrame): PreparedFrame => {
  const drop = (state: PreparedFrame["state"]) =>
    Object.fromEntries(Object.entries(state).filter(([, fields]) => !NEW_KINDS.has(String(fields["$kind"]))));
  return { ...frame, state: drop(frame.state), initialState: frame.initialState ? drop(frame.initialState) : null };
};

describe("components", () => {
  const frame = loadFrame("components");
  const projection = project(frame);
  const map = projection.map;

  it("projects without error, with a map", () => {
    expect(map).toBeTruthy();
    expect(projection.fallback).toBe(false);
    expect(map!.time).toBe(1340);
  });

  it("holds an entity of every new kind", () => {
    const kinds = Object.values(frame.state).map((fields) => fields["$kind"]);
    for (const kind of NEW_KINDS) expect(kinds).toContain(kind);
  });

  it("lists a plain glyph, placed and on the map, for each new kind, and leaves the truck off it", () => {
    const glyph = (id: string) => projection.glyphs.find((g) => g.id === id)!;
    for (const id of ["Line output", "Rack", "Staging", "Dock"]) {
      expect(glyph(id).unplaced).toBe(false);
      expect(onMap(glyph(id))).toBe(true);
    }
    expect(glyph("Rack")).toMatchObject({ kind: "rack", x: -4, y: 6.125, width: 5, depth: 5.4 });
    expect(glyph("truck-1").kind).toBe("truck");
    expect(onMap(glyph("truck-1"))).toBe(false);
  });

  it("makes every placed entity of the new kinds a map item, the truck being the shape of its dock", () => {
    const item = (id: string) => map!.facilities.find((f) => f.id === id)!;
    expect(item("Line output")).toMatchObject({ kind: "stand", count: "", fill: { capacity: 1, occupied: 1 } });
    expect(item("Rack")).toMatchObject({ kind: "rack", count: "23 / 24" });
    expect(item("Staging")).toMatchObject({ kind: "staging_area", count: "1 / 12" });
    expect(item("Dock")).toMatchObject({ kind: "dock", count: "truck-1 · 4 / 6", fill: null });
    expect(item("Dock").shape).toMatchObject({ kind: "dock", truck: { id: "truck-1", capacity: 6 } });
    expect(map!.facilities.some((f) => f.kind === ("truck" as string))).toBe(false);
    expect(map!.parts).toEqual([]);
  });

  it("builds everything else as the same frame without the entities of the new kinds", () => {
    const bare = project(withoutNewKinds(frame));
    // the facilities of the other kinds, and the rest of the model: vehicles with their goals and labels, floor, traffic
    expect(map!.facilities.filter((f) => !NEW_KINDS.has(f.kind))).toEqual(bare.map!.facilities);
    expect({ ...map, facilities: [] }).toEqual({ ...bare.map, facilities: [] });
    const others = (p: Projection) => p.glyphs.filter((g) => !NEW_KINDS.has(g.kind));
    expect(others(bare)).toEqual(others(projection));
    expect(bare.links).toEqual(projection.links);
  });

  it("builds the Overview panel: every fleet, the missions under way, no untaken request, every facility", () => {
    const panel = overview(map!, { filter: "", waitingOnly: false }, frame.state);
    expect(panel.vehicles.map((g) => g.fleet)).toEqual(["A", "B", "C"]);
    expect(panel.vehicles.flatMap((g) => g.lines.map((l) => l.id))).toEqual(["A-1", "A-2", "B-1", "B-2", "C-1", "C-2"]);
    expect(panel.goods.requests).toEqual([]);
    expect(Object.values(panel.goods.counts).reduce((a, b) => a + b, 0)).toBeGreaterThan(0);
    expect(panel.facilities.map((l) => l.id)).toEqual([
      "Charger A",
      "Charger B",
      "Charger C",
      "Dock",
      "Line output",
      "Parking A",
      "Parking B",
      "Parking C",
      "Rack",
      "Staging",
    ]);
    const line = (id: string) => panel.facilities.find((l) => l.id === id)!.text;
    // the lines of the new kinds (Task 66); this frame holds the state of the stand of a line, whose own entity is `Line output`
    expect(line("Rack")).toBe("Rack · 23 / 24 occupied · 1 reserved · 1 leaving");
    expect(line("Staging")).toBe("Staging · 1 / 12 occupied · 2 reserved · 1 leaving");
    expect(line("Dock")).toBe("Dock · truck-1 4 / 6 loaded · C-1 inside");
    expect(line("Line output")).toBe("Line output · pallet-36 (case)");
  });
});
