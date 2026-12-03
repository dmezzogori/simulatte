import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector, type Projection } from "../src/project";
import type { MapModel } from "../src/map/model";
import { onMap, pickMap } from "../src/draw/pick";
import { NODE_PX } from "../src/draw/node";
import { BAY_PX, boxExtent, bufferBar, facilityBox, facilityLabels } from "../src/draw/facility";
import type { Glyph } from "../src/project";
import { loadFrame } from "./fixtures";

const projectionOf = (name: string): Projection => {
  const frame: PreparedFrame = loadFrame(name);
  return new Projector(frame.initialState ?? frame.state).project(frame);
};
const mapOf = (projection: Projection): MapModel => {
  if (!projection.map) throw new Error("no map");
  return projection.map;
};
/** The camera of a 1200 x 500 canvas centred on (45, 0) at `scale` pixels per metre. */
const cameraAt = (scale: number) => ({ x: 600 - 45 * scale, y: 250, scale });
const screen = (camera: { x: number; y: number; scale: number }, p: { x: number; y: number }) => ({
  x: camera.x + p.x * camera.scale,
  y: camera.y - p.y * camera.scale,
});

describe("pickMap at symbol level", () => {
  const projection = projectionOf("corridor-wait"),
    map = mapOf(projection),
    camera = cameraAt(8);
  const pick = (x: number, y: number) => pickMap(map, projection.glyphs, camera, x, y);
  const agv = map.vehicles.find((v) => v.id === "AGV-1")!;
  const centre = screen(camera, agv);

  it("hits a vehicle inside its symbol, larger than its footprint", () => {
    // 5 px along the heading is beyond the 0.6 m half-length of the footprint at 8 px per metre
    const along = { x: centre.x + 5 * Math.cos(agv.heading), y: centre.y - 5 * Math.sin(agv.heading) };
    expect(pick(along.x, along.y)).toBe("AGV-1");
  });
  it("hits nothing 30 px away", () => {
    expect(pick(centre.x, centre.y - 30)).toBeNull();
    expect(pick(centre.x + 30 * Math.cos(agv.heading), centre.y - 30 * Math.sin(agv.heading))).toBeNull();
  });
  it("hits a buffer inside its symbol, moved clear of its bay and of the buffer before it on that node", () => {
    const east = map.facilities.find((f) => f.id === "East")!,
      eastIn = map.facilities.find((f) => f.id === "East-In")!;
    const bay = screen(camera, map.nodes.find((n) => n.id === "E")!);
    expect(screen(camera, east).x - bay.x).toBe(12);
    expect(screen(camera, eastIn).x - bay.x).toBe(20);
    // Without the moves East's 20 px symbol would span 2 to 22 px right of the bay and East-In's 10 to 30: East
    // spans 9 to 29 (19 px from the bay: clear of the 10 px bay square by 4 px), East-In 31 to 51 (2 px beyond East).
    expect(pick(bay.x + 3, bay.y)).toBeNull();
    expect(pick(bay.x + 10, bay.y)).toBe("East");
    expect(pick(bay.x + 28, bay.y)).toBe("East");
    expect(pick(bay.x + 30, bay.y)).toBeNull();
    expect(pick(bay.x + 32, bay.y)).toBe("East-In");
    expect(pick(bay.x + 50, bay.y)).toBe("East-In");
    expect(pick(bay.x + 53, bay.y)).toBeNull();
  });
  it("does not pick nodes", () => {
    const m1 = screen(camera, map.nodes.find((n) => n.id === "M1")!);
    expect(pick(m1.x, m1.y)).toBeNull();
  });
  it("picks the parking area around its node", () => {
    const s = screen(camera, map.nodes.find((n) => n.id === "S")!);
    expect(pick(s.x, s.y)).toBe("Siding");
  });
});

describe("pickMap order and levels", () => {
  it("tests vehicles before facilities", () => {
    const projection = projectionOf("corridor-idle"),
      map = mapOf(projection),
      camera = cameraAt(8);
    const s = screen(camera, map.nodes.find((n) => n.id === "S")!);
    expect(pickMap(map, projection.glyphs, camera, s.x, s.y)).toBe("AGV-2");
  });
  it("includes the fan-out offset of a vehicle", () => {
    const projection = projectionOf("advanced-charging"),
      map = mapOf(projection),
      camera = cameraAt(8);
    const park = screen(camera, map.nodes.find((n) => n.id === "PARK")!);
    expect(pickMap(map, projection.glyphs, camera, park.x - 24, park.y)).toBe("AGV-2");
    expect(pickMap(map, projection.glyphs, camera, park.x + 24, park.y)).toBe("AGV-5");
  });
  it("uses the footprint at true-size level, and nodes are picked there", () => {
    const projection = projectionOf("corridor-wait"),
      map = mapOf(projection),
      camera = cameraAt(30);
    const agv = screen(camera, map.vehicles.find((v) => v.id === "AGV-1")!);
    expect(pickMap(map, projection.glyphs, camera, agv.x + 15, agv.y)).toBe("AGV-1");
    expect(pickMap(map, projection.glyphs, camera, agv.x + 22, agv.y)).toBeNull();
    const m1 = screen(camera, map.nodes.find((n) => n.id === "M1")!);
    expect(pickMap(map, projection.glyphs, camera, m1.x, m1.y)).toBe("M1");
  });
  it("leaves a kind with a registered renderer to its glyph", () => {
    const projection = projectionOf("corridor-wait"),
      map = mapOf(projection),
      camera = cameraAt(8);
    const agv = map.vehicles.find((v) => v.id === "AGV-1")!;
    const centre = screen(camera, agv);
    // the glyph is the 1.2 m footprint: 5 px along the heading is outside it
    expect(pickMap(map, projection.glyphs, camera, centre.x + 5, centre.y, (kind) => kind === "agv")).toBeNull();
    expect(pickMap(map, projection.glyphs, camera, centre.x + 3, centre.y, (kind) => kind === "agv")).toBe("AGV-1");
  });
});

describe("nodes at true-size level", () => {
  const projection = projectionOf("corridor-wait"),
    map = mapOf(projection);
  const m1 = map.nodes.find((n) => n.id === "M1")!;
  it("are hit within their drawn radius, however far the scale zooms", () => {
    for (const scale of [20, 100]) {
      const camera = cameraAt(scale),
        at = screen(camera, m1);
      expect(pickMap(map, projection.glyphs, camera, at.x + NODE_PX - 1, at.y), `${scale} px/m inside`).toBe("M1");
      expect(pickMap(map, projection.glyphs, camera, at.x + NODE_PX + 2, at.y), `${scale} px/m outside`).toBeNull();
    }
  });
  it("keep a registered renderer's glyph test", () => {
    const camera = cameraAt(100),
      at = screen(camera, m1);
    // the glyph is 0.15 m wide: 7 px is inside its half-width of 7.5 px at 100 px per metre
    expect(pickMap(map, projection.glyphs, camera, at.x + 7, at.y, (kind) => kind === "node")).toBe("M1");
  });
});

describe("what a map draws and picks (M24)", () => {
  const glyph = (kind: string): Glyph => ({ ...projectionOf("corridor-wait").glyphs[0]!, id: `a ${kind}`, kind });
  it("leaves out orders, fleets and the coordinator unless a renderer is registered for their kind", () => {
    expect(onMap(glyph("order"))).toBe(false);
    expect(onMap(glyph("fleet"))).toBe(false);
    expect(onMap(glyph("coordinator"))).toBe(false);
    expect(onMap(glyph("coordinator"), (kind) => kind === "coordinator")).toBe(true);
    expect(onMap(glyph("agv"))).toBe(true);
    expect(onMap(glyph("server"))).toBe(true);
    expect(onMap(glyph("order"), (kind) => kind === "order")).toBe(true);
  });
  it("does not pick an order drawn under the pointer", () => {
    const projection = projectionOf("corridor-wait"),
      map = mapOf(projection),
      camera = cameraAt(8);
    const far = { ...glyph("order"), id: "order-x", x: 45, y: 30, width: 4, depth: 4 };
    const at = screen(camera, far);
    expect(pickMap(map, [...projection.glyphs, far], camera, at.x, at.y)).toBeNull();
    expect(pickMap(map, [...projection.glyphs, far], camera, at.x, at.y, (kind) => kind === "order")).toBe("order-x");
  });
  it("does not pick the coordinator: it has no placement, its glyph is in the unplaced row", () => {
    const projection = projectionOf("corridor-wait"),
      map = mapOf(projection),
      camera = cameraAt(8);
    const coordinator = projection.glyphs.find((g) => g.kind === "coordinator")!;
    expect(coordinator).toMatchObject({ id: "coordinator-0", unplaced: true });
    const at = screen(camera, coordinator);
    expect(pickMap(map, projection.glyphs, camera, at.x, at.y)).toBeNull();
    expect(pickMap(map, projection.glyphs, camera, at.x, at.y, (kind) => kind === "coordinator")).toBe("coordinator-0");
  });
});

describe("a buffer drawn as a small footprint (design §7)", () => {
  const map = mapOf(projectionOf("sprites"));
  const nodes = new Map(map.nodes.map((n) => [n.id, n]));
  const store = map.facilities.find((f) => f.id === "Store")!;
  const n9 = nodes.get("n9")!;
  it("is a 20 by 20 px symbol at 8 px per metre, 4 px clear of the bay square of its node", () => {
    const box = facilityBox(store, map, nodes, 8, "symbol");
    expect(box.hw * 8).toBeCloseTo(10, 9);
    expect(box.hh * 8).toBeCloseTo(10, 9);
    // Store is 1.5 m (12 px) north of n9: moved north until its lower edge is 4 px above the bay square
    expect(box.x).toBe(n9.x);
    expect((box.y - box.hh - n9.y) * 8 - BAY_PX / 2).toBeCloseTo(4, 9);
  });
  it("is its footprint at 30 px per metre", () => {
    expect(facilityBox(store, map, nodes, 30, "true")).toMatchObject({ x: 63, y: 1.5, hw: 0.5, hh: 0.5, rotation: 0 });
  });
  it("fills its bar from its lower edge to the share of its positions held: three of five", () => {
    for (const [scale, detail] of [[8, "symbol"], [30, "true"]] as const) {
      const box = facilityBox(store, map, nodes, scale, detail),
        bar = bufferBar(store, box)!;
      expect(bar.hh / box.hh).toBeCloseTo(3 / 5, 12);
      expect(bar.y - bar.hh).toBeCloseTo(box.y - box.hh, 12);
      expect(bar).toMatchObject({ x: box.x, hw: box.hw, rotation: box.rotation });
    }
  });
  it("has no bar when it holds nothing or its fill is not known", () => {
    const box = facilityBox(store, map, nodes, 8, "symbol");
    expect(bufferBar({ ...store, fill: { occupied: 0, capacity: 5 } }, box)).toBeNull();
    expect(bufferBar({ ...store, fill: null }, box)).toBeNull();
    expect(bufferBar({ ...store, fill: { occupied: 3, capacity: 0 } }, box)).toBeNull();
  });
});

describe("a parking symbol grows for the vehicles at rest on its node only", () => {
  const map = mapOf(projectionOf("corridor-wait"));
  const nodes = new Map(map.nodes.map((n) => [n.id, n]));
  const siding = map.facilities.find((f) => f.id === "Siding")!;
  const s = nodes.get("S")!;
  const base = map.vehicles.find((v) => v.id === "AGV-3")!;
  const on = (id: string, shown: "moving" | "idle", offset: number) => ({
    ...base,
    id,
    x: s.x,
    y: s.y,
    shown,
    offset: { x: offset, y: 0 },
  });
  const box = (vehicles: (typeof base)[]) => facilityBox(siding, { ...map, vehicles }, nodes, 8, "symbol");
  it("keeps its size for a vehicle passing through", () => {
    expect(box([on("V-1", "moving", -60)])).toMatchObject({ holds: false, hw: box([]).hw });
  });
  it("holds the idle one, sized by it alone beside a moving one", () => {
    const grown = box([on("V-1", "moving", -60), on("V-2", "idle", 12)]);
    expect(grown.holds).toBe(true);
    // the idle symbol reaches 12 + 11 px, with 4 px of padding: the moving one 60 px away does not widen it
    expect(grown.hw * 8).toBeCloseTo(27, 9);
    expect(box([on("V-2", "idle", 12)])).toEqual(grown);
  });
});

describe("the texts of the buffers of one node", () => {
  const map = mapOf(projectionOf("corridor-wait"));
  const nodes = new Map(map.nodes.map((n) => [n.id, n]));
  const labels = (model: MapModel, id: string) => {
    const facility = model.facilities.find((f) => f.id === id)!;
    return facilityLabels(facility, facilityBox(facility, model, nodes, 8, "symbol"), model, nodes, 8);
  };
  it("are above and below each box of a row beside the node, every second one a line further out", () => {
    const east = labels(map, "East"),
      eastIn = labels(map, "East-In");
    expect((eastIn.name.y - east.name.y) * 8).toBeCloseTo(14, 9);
    expect((east.count.y - eastIn.count.y) * 8).toBeCloseTo(14, 9);
  });
  it("are beyond the end of a row above the node, two lines for each buffer", () => {
    // East and East-In moved 1.5 m and 2.5 m north of E: a column above the node
    const facilities = map.facilities.map((f) =>
      f.id === "East" ? { ...f, x: 95, y: 1.5 } : f.id === "East-In" ? { ...f, x: 95, y: 2.5 } : f,
    );
    const column = { ...map, facilities };
    const top = boxExtent(facilityBox(facilities.find((f) => f.id === "East-In")!, column, nodes, 8, "symbol")).top;
    const east = labels(column, "East"),
      eastIn = labels(column, "East-In");
    expect((east.count.y - top) * 8).toBeCloseTo(2, 9);
    expect((east.name.y - top) * 8).toBeCloseTo(16, 9);
    expect((eastIn.count.y - top) * 8).toBeCloseTo(30, 9);
    expect((eastIn.name.y - top) * 8).toBeCloseTo(44, 9);
  });
});
