import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import { OUTLINED, positionPoint, type FacilityItem, type MapModel, type RackShape, type StagingShape } from "../src/map/model";
import { positionIndex } from "../src/map/fill";
import { pickMap } from "../src/draw/pick";
import { DRAWN } from "../src/draw/facility";
import { loadFrame, loadFrozen } from "./fixtures";

const projectFrame = (frame: PreparedFrame) => new Projector(frame.initialState ?? frame.state).project(frame);
const mapOf = (frame: PreparedFrame): MapModel => {
  const map = projectFrame(frame).map;
  if (!map) throw new Error("no map");
  return map;
};
const item = (map: MapModel, id: string): FacilityItem => {
  const found = map.facilities.find((f) => f.id === id);
  if (!found) throw new Error(`no facility ${id}`);
  return found;
};
const close = (p: { x: number; y: number } | null, x: number, y: number) => {
  expect(p).not.toBeNull();
  expect(p!.x).toBeCloseTo(x, 9);
  expect(p!.y).toBeCloseTo(y, 9);
};
/** The frame with fields of one entity changed, or `undefined` to delete a field. */
const edit = (frame: PreparedFrame, id: string, fields: Record<string, unknown>): PreparedFrame => {
  const next = { ...frame.state[id]!, ...fields };
  for (const [key, value] of Object.entries(fields)) if (value === undefined) delete next[key];
  return { ...frame, state: { ...frame.state, [id]: next } };
};
const without = (frame: PreparedFrame, id: string): PreparedFrame => {
  const { [id]: _gone, ...rest } = frame.state;
  return { ...frame, state: rest };
};

const frame = loadFrame("warehouse-sprites");
const initial = frame.initialState ?? frame.state;
const map = mapOf(frame);

describe("warehouse-sprites: the items", () => {
  it("has an item of every kind with a placement, none for a truck or for the stand of a line", () => {
    expect(map.facilities.map((f) => [f.id, f.kind])).toEqual([
      ["B1", "buffer"],
      ["D1", "dock"],
      ["D2", "dock"],
      ["L1", "production_line"],
      ["L2", "production_line"],
      ["L3", "production_line"],
      ["R1", "rack"],
      ["R2", "rack"],
      ["S1", "stand"],
      ["S2", "stand"],
      ["SA1", "staging_area"],
    ]);
    expect(OUTLINED).toEqual(new Set(["rack", "staging_area", "dock"]));
  });

  it("gives R1 its fill, its slots, its verticals and the vehicle serving one", () => {
    const rack = item(map, "R1");
    expect(rack.fill).toMatchObject({ capacity: 24, occupied: 4, reserved: 1, leaving: 1 });
    expect(rack.fill!.skus).toEqual({ A: 3, B: 1 });
    expect(rack.stock).toBe(rack.fill!.skus);
    expect([...rack.fill!.slots].map((v, i) => (v ? [i, v] : null)).filter(Boolean)).toEqual([
      [0, 1],
      [1, 1],
      [5, 1],
      [7, 2],
      [12, 3],
    ]);
    expect(rack.count).toBe("4 / 24");
    const shape = rack.shape;
    if (shape?.kind !== "rack") throw new Error("not a rack");
    expect(shape).toMatchObject({
      verticals: 4,
      placesPerSpan: 2,
      sides: ["left", "right"],
      levels: [0, 1.5, 3],
      bayWidth: 1.25,
      depth: 1,
      aisleWidth: 3,
      serving: [{ vertical: 2, agv: "A12" }],
    });
    expect([...shape.perVertical]).toEqual([3, 0, 1, 0]);
    expect(shape.aisle).toEqual([
      { x: 0, y: 0 },
      { x: 1.25, y: 0 },
      { x: 2.5, y: 0 },
      { x: 3.75, y: 0 },
    ]);
    expect(rack.nodes).toEqual(["R1a0", "R1a1", "R1a2", "R1a3"]);
  });

  it("gives R2 one side, a rotation of a quarter turn, its count and its label as recorded", () => {
    const rack = item(map, "R2");
    expect(rack.shape).toMatchObject({ kind: "rack", sides: ["left"], levels: [0], verticals: 3 });
    expect(rack.rotation).toBeCloseTo(Math.PI / 2, 12);
    expect(rack.count).toBe("0 / 3");
    expect(rack.label).toBe("</script><img src=x onerror=alert(1)>");
  });

  it("gives SA1 its fill, its cells and the size of a cell", () => {
    const area = item(map, "SA1");
    expect(area.fill).toMatchObject({ capacity: 6, occupied: 2, reserved: 1, leaving: 0 });
    expect(area.count).toBe("2 / 6");
    const shape = area.shape;
    if (shape?.kind !== "staging_area") throw new Error("not a staging area");
    expect(shape).toMatchObject({ rows: 2, columns: 3, dropOff: "start", pickUp: "end" });
    expect(shape.cells).toHaveLength(6);
    expect(shape.cells[4]).toEqual({ x: 14.25, y: 0.75 });
    expect(shape.cell.along).toBeCloseTo(1.0, 9);
    expect(shape.cell.across).toBeCloseTo(0.6, 9);
    expect(area.nodes).toEqual([
      "SA1p00",
      "SA1p01",
      "SA1p02",
      "SA1p10",
      "SA1p11",
      "SA1p12",
      "SA1s0",
      "SA1e0",
      "SA1s1",
      "SA1e1",
    ]);
  });

  it("gives a dock its truck, and none when it has none", () => {
    expect(item(map, "D1")).toMatchObject({ count: "", fill: null, stock: null, shape: { kind: "dock", truck: null } });
    const dock = item(map, "D2");
    // no order is recorded: the count names the truck
    expect(dock).toMatchObject({ count: "T1 · 4 / 6", fill: null });
    const shape = dock.shape;
    if (shape?.kind !== "dock") throw new Error("not a dock");
    expect(shape).toMatchObject({ length: 13.6, width: 2.4 });
    expect(shape.truck).toMatchObject({ id: "T1", label: "T1", capacity: 6, inside: "A9" });
    expect(shape.truck!.fill).toMatchObject({ capacity: 6, occupied: 4, reserved: 0, leaving: 0 });
    expect(shape.truck!.fill!.skus).toEqual({ A: 3, B: 1 });
  });

  it("gives the stands and the buffer their fill", () => {
    expect(item(map, "S1").fill).toMatchObject({ capacity: 1, occupied: 1, reserved: 0 });
    expect(item(map, "S1").stock).toEqual({ A: 1 });
    expect(item(map, "S2").fill).toMatchObject({ occupied: 0, reserved: 1 });
    expect(item(map, "S1").count).toBe("");
    expect(item(map, "B1")).toMatchObject({ count: "3 / 5", stock: { A: 2, B: 1 } });
  });

  it("gives the lines their recorded state, batch and the fill of their stands", () => {
    const line = (id: string) => item(map, id).shape as import("../src/map/model").LineShape;
    expect(line("L1")).toMatchObject({
      kind: "production_line",
      state: "producing",
      batch: { id: "b-1", order: "o-1", sku: "A", quantity: 3, produced: 1 },
      since: 45,
      until: 55,
      stand: "L1s",
    });
    expect(line("L1").output).toMatchObject({ occupied: 0, reserved: 0, capacity: 1 });
    expect(line("L2")).toMatchObject({ state: "awaiting_pickup", batch: { id: "b-2", sku: "B" }, until: null });
    expect(line("L2").output).toMatchObject({ occupied: 1 });
    expect(line("L2").output!.skus).toEqual({ B: 1 });
    expect(line("L3")).toMatchObject({ state: "free", batch: null, since: 0, until: null, stand: "L3s" });
    expect(item(map, "L1")).toMatchObject({ count: "", fill: null, stock: null });
  });

  it("lists the stand of each line as part of it, and no stand of a line as an item", () => {
    expect(map.parts).toEqual([
      { id: "L1s", of: "L1" },
      { id: "L2s", of: "L2" },
      { id: "L3s", of: "L3" },
    ]);
    for (const id of ["L1s", "L2s", "L3s"]) expect(map.facilities.some((f) => f.id === id)).toBe(false);
  });

  it("keeps a stand that no line names as a stand", () => {
    const orphan = mapOf(edit(frame, "L2", { stand: undefined }));
    expect(orphan.parts.map((p) => p.id)).toEqual(["L1s", "L3s"]);
    expect(item(orphan, "L2s")).toMatchObject({ kind: "stand", fill: { occupied: 1 } });
    expect(item(orphan, "L2").shape).toMatchObject({ stand: null, output: null });
  });

  it("skips the glyph of a part: the line is picked where its stand is", () => {
    const glyphs = projectFrame(frame).glyphs.map((g) => g.id);
    expect(glyphs).toContain("L1s");
    const camera = { x: 0, y: 0, scale: 8 };
    // the stand L1s sits at (46, -1.5), under L1's box: nothing but the line is there, and the stand has no glyph to pick
    expect(pickMap(map, projectFrame(frame).glyphs, camera, 46 * 8, 1.5 * 8)).toBe("L1");
  });
});

describe("kinds of the map", () => {
  it("all have their sprites: the plain glyph is left to the kinds the map does not know", () => {
    expect(DRAWN).toEqual(
      new Set(["buffer", "parking_area", "charging_station", "rack", "staging_area", "dock", "stand", "production_line"]),
    );
    const glyphs = projectFrame(frame).glyphs;
    // the top of R1's 5 by 5 m footprint, away from every vehicle, and SA1's (both are sprites now)
    expect(pickMap(map, glyphs, { x: 0, y: 0, scale: 8 }, 1.875 * 8, -2.2 * 8)).toBe("R1");
    expect(pickMap(map, glyphs, { x: 0, y: 0, scale: 8 }, 14.25 * 8, -1.1 * 8)).toBe("SA1");
    // a stand has its drawing too: its footprint is picked
    const stand = item(map, "S1");
    expect(DRAWN.has(stand.kind)).toBe(true);
    expect(pickMap(map, glyphs, { x: 0, y: 0, scale: 30 }, stand.x * 30, -stand.y * 30)).toBe("S1");
  });
});

describe("warehouse-sprites: positionPoint", () => {
  it("puts a rack slot at the centre of its vertical's cell on its side", () => {
    // R1/9: vertical 1, right side, level 0; the right side is below the aisle line (y = 0)
    close(positionPoint(map, "R1/9"), 1.25, -2.0);
    // R1/0: vertical 0, left side
    close(positionPoint(map, "R1/0"), 0, 2.0);
    // R2 turned a quarter turn, one side (left, which is toward -x): vertical 1 at (8, 1.25)
    close(positionPoint(map, "R2/1"), 6.0, 1.25);
    expect(positionPoint(map, "R1/24")).toBeNull();
    expect(positionPoint(map, "R1/99")).toBeNull();
  });
  it("puts a staging position at its node, a truck position at its dock's centre, a stand and a buffer at theirs", () => {
    expect(positionPoint(map, "SA1/4")).toEqual({ x: 14.25, y: 0.75 });
    const dock = item(map, "D2");
    expect(positionPoint(map, "T1/2")).toEqual({ x: dock.x, y: dock.y });
    expect(positionPoint(map, "T1/6")).toBeNull();
    expect(positionPoint(map, "S1/0")).toEqual({ x: item(map, "S1").x, y: item(map, "S1").y });
    expect(positionPoint(map, "B1/4")).toEqual({ x: item(map, "B1").x, y: item(map, "B1").y });
    expect(positionPoint(map, "B1/5")).toBeNull();
    // a line's stand is its output square, on the line's node
    expect(positionPoint(map, "L2s/0")).toEqual({ x: 52, y: 0 });
    expect(positionPoint(map, "L2s/1")).toBeNull();
  });
  it("knows no other id, nor an index that is not a decimal integer", () => {
    for (const position of ["R1", "R3/0", "R1/-1", "R1/01", "R1/1.5", "R1/", "R1/x", "D2/0", "L2/0", "ghost/0"])
      expect(positionPoint(map, position)).toBeNull();
  });
});

describe("positionIndex", () => {
  it("accepts exactly <holder>/<n>, n a decimal integer below the capacity", () => {
    expect(positionIndex("R1", "R1/0", 24)).toBe(0);
    expect(positionIndex("R1", "R1/23", 24)).toBe(23);
    for (const text of ["R1/24", "R1/-1", "R1/+1", "R1/01", "R1/1e1", "R1/1.0", "R1/ 1", "R1/", "R1", "R2/1", "R1x/1", "R1//1", "__proto__"])
      expect(positionIndex("R1", text, 24)).toBeNull();
    expect(positionIndex("a/b", "a/b/3", 4)).toBe(3);
  });
});

describe("recordings that are not as expected (Review Focus 2 to 4)", () => {
  it("draws a dock whose truck left the frame, or that names one that is not there, as without a truck", () => {
    const gone = mapOf(without(frame, "T1"));
    expect(item(gone, "D2")).toMatchObject({ count: "", shape: { truck: null } });
    expect(item(mapOf(edit(frame, "D1", { truck: "ghost" })), "D1")).toMatchObject({ count: "", shape: { truck: null } });
    // an entity of another kind is no truck
    expect(item(mapOf(edit(frame, "D1", { truck: "R1" })), "D1").shape).toMatchObject({ truck: null });
    expect(item(mapOf(edit(frame, "D1", { truck: "__proto__" })), "D1").shape).toMatchObject({ truck: null });
    expect(positionPoint(gone, "T1/0")).toBeNull();
  });

  it("ignores the keys of a position map that are not the holder's positions", () => {
    const rack = frame.state["R1"]!;
    const pallets = { ...(rack["pallets"] as object) } as Record<string, unknown>;
    for (const key of ["R1/x", "R2/0", "R1/24", "R1/-1", "R1/00", "R1", "R1/", "x/R1/3"]) pallets[key] = "P-x";
    Object.defineProperty(pallets, "__proto__", { value: "P-y", enumerable: true });
    const reserved = { ...(rack["reserved"] as object), "R1/24": "m-1", "R2/1": "m-1" };
    const exits = { ...(rack["exits"] as object), "R1/99": "m-1", "R1/3": "m-1" };
    const crowded = item(mapOf(edit(frame, "R1", { pallets, reserved, exits })), "R1");
    const plain = item(map, "R1");
    expect(crowded.fill).toEqual(plain.fill);
    expect(crowded.count).toBe("4 / 24");
  });

  it("draws a rack that does not record its geometry as an outline, and keeps its fill", () => {
    const bare = item(mapOf(edit(frame, "R1", { bay_width: undefined, depth: undefined, aisle_width: undefined })), "R1");
    expect(bare.shape).toMatchObject({ kind: "rack", bayWidth: null, depth: null, aisleWidth: null });
    expect(bare.fill).toEqual(item(map, "R1").fill);
    expect(bare.count).toBe("4 / 24");
    // a slot is then at the rack's centre
    const model = mapOf(edit(frame, "R1", { depth: undefined }));
    expect(positionPoint(model, "R1/9")).toEqual({ x: item(model, "R1").x, y: item(model, "R1").y });
    for (const bad of [0, -1, "1", Infinity, null])
      expect(item(mapOf(edit(frame, "R1", { depth: bad })), "R1").shape).toMatchObject({ depth: null });
  });

  it("has no fill, and no count, for a capacity that is not a positive integer", () => {
    for (const capacity of [0, -3, 2.5, "5", null, undefined, Infinity, 1e12]) {
      const model = mapOf(edit(frame, "B1", { capacity }));
      expect(item(model, "B1")).toMatchObject({ fill: null, stock: null, count: "" });
    }
  });

  it("projects the 0.18.0 frame and the sprites frame without the new kinds", () => {
    const frozen = mapOf(loadFrozen());
    expect(frozen.facilities.every((f) => ["buffer", "parking_area", "charging_station"].includes(f.kind))).toBe(true);
    expect(frozen.parts).toEqual([]);
    const sprites = mapOf(loadFrame("sprites"));
    expect(sprites.facilities.every((f) => f.shape === null)).toBe(true);
    expect(sprites.parts).toEqual([]);
  });

  it("reads a production line that is not as recorded as unknown", () => {
    const shape = (fields: Record<string, unknown>) => item(mapOf(edit(frame, "L1", fields)), "L1").shape as import("../src/map/model").LineShape;
    expect(shape({ state: undefined }).state).toBe("");
    expect(shape({ state: "burning" }).state).toBe("burning");
    expect(shape({ batch: { id: "b-1", sku: "A" } }).batch).toBeNull();
    expect(shape({ batch: "b-1" }).batch).toBeNull();
    expect(shape({ since: "now", until: NaN })).toMatchObject({ since: null, until: null });
    // a stand that is not in the frame, or of another kind
    expect(shape({ stand: "ghost" })).toMatchObject({ stand: null, output: null });
    expect(shape({ stand: "R1" })).toMatchObject({ stand: null, output: null });
    const model = mapOf(edit(frame, "L1", { stand: "ghost" }));
    expect(model.parts.map((p) => p.id)).toEqual(["L2s", "L3s"]);
  });

  it("lets the first of two lines that name one stand have it", () => {
    const model = mapOf(edit(frame, "L3", { stand: "L1s" }));
    expect(model.parts).toEqual([
      { id: "L1s", of: "L1" },
      { id: "L2s", of: "L2" },
    ]);
  });
});

describe("the geometry kept per layout", () => {
  it("is built again when the placed nodes change under one layout object", () => {
    const projector = new Projector(initial);
    const { R1a2: _a, SA1p11: _b, ...rest } = frame.state;
    const partial = projector.project({ ...frame, state: rest }).map!;
    expect((item(partial, "R1").shape as RackShape).aisle[2]).toBeNull();
    expect((item(partial, "SA1").shape as StagingShape).cells[4]).toBeNull();
    const again = projector.project(frame).map!;
    const fresh = mapOf(frame);
    expect(again.facilities).toEqual(fresh.facilities);
    expect((item(again, "R1").shape as RackShape).aisle[2]).toEqual({ x: 2.5, y: 0 });
    expect(positionPoint(again, "R1/12")).toEqual(positionPoint(fresh, "R1/12"));
    expect(positionPoint(again, "SA1/4")).toEqual({ x: 14.25, y: 0.75 });
  });

  it("builds the aisle points and the cells from the layout, not from a frame", () => {
    const later = mapOf({ ...frame, time: 60 });
    const shape = item(later, "R1").shape;
    expect(shape).toMatchObject({ aisle: [{ x: 0, y: 0 }, { x: 1.25, y: 0 }, { x: 2.5, y: 0 }, { x: 3.75, y: 0 }] });
  });
});

describe("the nodes a facility is bound to", () => {
  it("lists its node, aisle, positions, access and bay nodes, in that order, each by index and each once", () => {
    const layout = frame.layout!;
    const binding = (endpoint: string) => ({ endpoint });
    const bindings = {
      ...(layout["bindings"] as object),
      "B1:output_bays/1": binding("Q2"),
      "B1:input_bays/1": binding("Q4"),
      "B1:input_bays/0": binding("Q1"),
      "B1:positions/0": binding("Q3"),
      "B1:access/0": binding("Q1"),
      "B1:aisle": binding("Q2"),
      "B1:other": binding("Q4"),
      "B1:input_bays/x": binding("Q4"),
      "B1:node/01": binding("Q4"),
    };
    const model = mapOf({ ...frame, layout: { ...layout, bindings } as PreparedFrame["layout"] });
    expect(item(model, "B1").nodes).toEqual(["B1n", "Q2", "Q3", "Q1", "Q4"]);
  });
});
