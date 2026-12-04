import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector, type Projection } from "../src/project";
import { onMap } from "../src/draw/pick";
import { overview } from "../src/map/overview";
import { loadFrame } from "./fixtures";

/**
 * The frame of examples/intralogistics_components.py at 1340 s: a stand, a rack, a staging area and a dock with its
 * truck, three fleets under a reservation controller. The map does not draw the kinds of 0.19.0 yet (plan 5): a
 * stand, a rack, a staging area and a dock keep the plain glyph of a kind the map does not know, and a truck, which
 * is never placed, is not drawn.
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

  it("gives the new kinds plain glyphs, placed and on the map, and leaves the truck off it", () => {
    const glyph = (id: string) => projection.glyphs.find((g) => g.id === id)!;
    for (const id of ["Line output", "Rack", "Staging", "Dock"]) {
      expect(glyph(id).unplaced).toBe(false);
      expect(onMap(glyph(id))).toBe(true);
    }
    expect(glyph("Rack")).toMatchObject({ kind: "rack", x: -4, y: 6.125, width: 5, depth: 5.4 });
    expect(glyph("truck-1").kind).toBe("truck");
    expect(onMap(glyph("truck-1"))).toBe(false);
    expect(map!.facilities.some((f) => NEW_KINDS.has(f.kind))).toBe(false);
  });

  it("builds every map item of another kind as the same frame without the entities of the new kinds", () => {
    const bare = project(withoutNewKinds(frame));
    expect(bare.map).toEqual(map);
    const others = (p: Projection) => p.glyphs.filter((g) => !NEW_KINDS.has(g.kind));
    expect(others(bare)).toEqual(others(projection));
    expect(bare.links).toEqual(projection.links);
  });

  it("builds the Overview panel: every fleet, the missions under way, no untaken request", () => {
    const panel = overview(map!, { filter: "", waitingOnly: false });
    expect(panel.vehicles.map((g) => g.fleet)).toEqual(["A", "B", "C"]);
    expect(panel.vehicles.flatMap((g) => g.lines.map((l) => l.id))).toEqual(["A-1", "A-2", "B-1", "B-2", "C-1", "C-2"]);
    expect(panel.goods.requests).toEqual([]);
    expect(Object.values(panel.goods.counts).reduce((a, b) => a + b, 0)).toBeGreaterThan(0);
    expect(panel.facilities.map((l) => l.id)).toEqual([
      "Charger A",
      "Charger B",
      "Charger C",
      "Parking A",
      "Parking B",
      "Parking C",
    ]);
  });
});
