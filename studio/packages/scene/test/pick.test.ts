import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector, type Projection } from "../src/project";
import type { MapModel } from "../src/map/model";
import { onMap, pickMap } from "../src/draw/pick";
import { NODE_PX } from "../src/draw/node";
import { BAY_PX, boxExtent, bufferBar, facilityBox, facilityLabels } from "../src/draw/facility";
import { flowPath } from "../src/draw/overlay";
import { overlayFor } from "../src/map/overlay";
import { holderOf, type FacilityItem } from "../src/map/model";
import { PALETTE } from "../src/draw/palette";
import type { Glyph } from "../src/project";
import { loadFrame, withPassing } from "./fixtures";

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

describe("what a map draws and picks", () => {
  const glyph = (kind: string): Glyph => ({ ...projectionOf("corridor-wait").glyphs[0]!, id: `a ${kind}`, kind });
  it("leaves out orders, warehouses, fleets and the coordinator unless a renderer is registered for their kind", () => {
    expect(onMap(glyph("order"))).toBe(false);
    expect(onMap(glyph("warehouse"))).toBe(false);
    expect(onMap(glyph("conveyor"))).toBe(true);
    expect(onMap(glyph("fleet"))).toBe(false);
    expect(onMap(glyph("coordinator"))).toBe(false);
    expect(onMap(glyph("coordinator"), (kind) => kind === "coordinator")).toBe(true);
    expect(onMap(glyph("plant_coordinator"))).toBe(false);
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
  it("neither draws nor picks a truck: it is never placed, whatever kind of entity stands under the pointer", () => {
    expect(onMap(glyph("truck"))).toBe(false);
    expect(onMap(glyph("truck"), (kind) => kind === "truck")).toBe(true);
    expect(onMap(glyph("stand"))).toBe(true);
    expect(onMap(glyph("rack"))).toBe(true);
    const projection = projectionOf("corridor-wait"),
      map = mapOf(projection),
      camera = cameraAt(8);
    const truck = { ...glyph("truck"), id: "truck-x", x: 45, y: 30, width: 4, depth: 4 };
    const at = screen(camera, truck);
    expect(pickMap(map, [...projection.glyphs, truck], camera, at.x, at.y)).toBeNull();
    expect(pickMap(map, [...projection.glyphs, truck], camera, at.x, at.y, (kind) => kind === "truck")).toBe("truck-x");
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

describe("a buffer drawn as a small footprint", () => {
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

/** Pixels from a point to an axis-aligned box (0 inside it). */
const pxTo = (box: { x: number; y: number; hw: number; hh: number }, p: { x: number; y: number }, scale: number) =>
  Math.hypot(Math.max(0, Math.abs(p.x - box.x) - box.hw), Math.max(0, Math.abs(p.y - box.y) - box.hh)) * scale;
const inside = (box: { x: number; y: number; hw: number; hh: number }, p: { x: number; y: number }) =>
  Math.abs(p.x - box.x) < box.hw && Math.abs(p.y - box.y) < box.hh;

describe("the flow of a mission", () => {
  const map = mapOf(projectionOf("corridor-wait"));
  const nodes = new Map(map.nodes.map((n) => [n.id, n]));
  it.each([4, 8, 16])("ends its arrow on the box of the destination's buffer at %d px per metre, on no other", (scale) => {
    const boxes = new Map(map.facilities.map((f) => [f.id, facilityBox(f, map, nodes, scale, "symbol")]));
    for (const vehicle of map.vehicles) {
      const path = flowPath(overlayFor(map, vehicle.id)!, vehicle, { map, scale, detail: "symbol", boxes })!;
      const destination = holderOf(vehicle.mission!.destination);
      // within the 4 px gap of the destination's box (on it when the gap would reach the neighbour of the row)
      expect(pxTo(boxes.get(destination)!, path.tip, scale), `${vehicle.id} at ${scale}`).toBeLessThanOrEqual(4 + 1e-6);
      for (const [id, box] of boxes) if (id !== destination) expect(inside(box, path.tip), `${vehicle.id} on ${id}`).toBe(false);
      // and it starts outside its origin's box
      expect(pxTo(boxes.get(holderOf(vehicle.mission!.origin))!, path.curve[0]!, scale)).toBeGreaterThan(0);
    }
  });
});

describe("the flow of a mission on warehouse-sprites", () => {
  const frame = loadFrame("warehouse-sprites");
  const model = (edited: PreparedFrame = frame) => mapOf(new Projector(edited.initialState ?? edited.state).project(edited));
  const pathOf = (map: MapModel, id: string, scale: number) => {
    const nodes = new Map(map.nodes.map((n) => [n.id, n]));
    const boxes = new Map(map.facilities.map((f) => [f.id, facilityBox(f, map, nodes, scale, "symbol")]));
    const vehicle = map.vehicles.find((v) => v.id === id)!;
    return flowPath(overlayFor(map, id)!, vehicle, { map, scale, detail: "symbol", boxes });
  };
  it.each([4, 8, 16])("starts at the slot and ends at the cell the flow names, at %d px per metre", (scale) => {
    const path = pathOf(model(), "A10", scale)!;
    expect(path.curve[0]!.x).toBeCloseTo(1.25, 9);
    expect(path.curve[0]!.y).toBeCloseTo(-2.0, 9);
    expect(path.tip.x).toBeCloseTo(14.25, 9);
    expect(path.tip.y).toBeCloseTo(0.75, 9);
  });
  it("draws an arrow for a mission between two slots of one rack", () => {
    const mission = { ...(frame.state["A10"]!["mission"] as object), origin: "R1/9", destination: "R1/3" };
    const edited = { ...frame, state: { ...frame.state, A10: { ...frame.state["A10"]!, mission } } };
    const map = model(edited);
    const flow = overlayFor(map, "A10")!.flow!;
    const path = pathOf(map, "A10", 8)!;
    expect(path).not.toBeNull();
    expect(path.curve[0]).toEqual(flow[0]);
    expect(path.tip.x).toBeCloseTo(flow[1].x, 9);
    expect(path.tip.y).toBeCloseTo(flow[1].y, 9);
  });
});

describe("a row of buffers on one node", () => {
  const map = mapOf(projectionOf("corridor-wait"));
  const nodes = new Map(map.nodes.map((n) => [n.id, n]));
  const e = nodes.get("E")!;
  const base = map.facilities.find((f) => f.id === "East")!;
  /** `count` buffers bound to E at the given offsets from it, in metres. */
  const row = (offsets: readonly [number, number][]): FacilityItem[] =>
    offsets.map(([dx, dy], i) => ({ ...base, id: `B${i}`, label: `B${i}`, x: e.x + dx, y: e.y + dy }));
  const overlaps = (items: FacilityItem[], scale: number): string[] => {
    const model = { ...map, facilities: items };
    const centres = items.map((f) => facilityBox(f, model, nodes, scale, "symbol"));
    const found: string[] = [];
    for (let i = 0; i < centres.length; i++)
      for (let j = i + 1; j < centres.length; j++) {
        const a = centres[i]!,
          b = centres[j]!;
        if (Math.abs(a.x - b.x) * scale < 22 - 1e-6 && Math.abs(a.y - b.y) * scale < 22 - 1e-6) found.push(`${i}-${j}`);
      }
    return found;
  };
  it("never draws two of three or more on each other", () => {
    // the placement's rows (1 m apart, any direction) and random groups around the node, by a fixed generator
    let seed = 7;
    const next = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) / 2 ** 31);
    for (const scale of [4, 8, 12, 16])
      for (const count of [3, 4, 5])
        for (let degrees = 0; degrees < 360; degrees++) {
          const angle = (degrees * Math.PI) / 180;
          const line = Array.from({ length: count }, (_, i): [number, number] => [
            (1.5 + i) * Math.cos(angle),
            (1.5 + i) * Math.sin(angle),
          ]);
          expect(overlaps(row(line), scale), `row of ${count} at ${degrees}° and ${scale}`).toEqual([]);
          if (degrees % 4 === 0) {
            const random = Array.from({ length: count }, (): [number, number] => [6 * next() - 3, 6 * next() - 3]);
            expect(overlaps(row(random), scale), `random ${JSON.stringify(random)} at ${scale}`).toEqual([]);
          }
        }
  });
});

describe("the pallet colour", () => {
  it("is the load mark's and no other palette entry's", () => {
    expect(PALETTE.pallet).toBe(PALETTE.load);
    const others = Object.entries(PALETTE).filter(([name, value]) => name !== "pallet" && name !== "load" && value === PALETTE.pallet);
    expect(others).toEqual([]);
    expect((PALETTE.fleets as readonly number[]).includes(PALETTE.pallet)).toBe(false);
  });
});

describe("the holders drawn to scale (pick order)", () => {
  const projection = projectionOf("warehouse-sprites"),
    map = mapOf(projection);
  const at = (scale: number) => ({ x: 600 - 29 * scale, y: 250 + 3 * scale, scale });
  const pickAt = (scale: number, p: { x: number; y: number }) => {
    const camera = at(scale),
      s = screen(camera, p);
    return pickMap(map, projection.glyphs, camera, s.x, s.y);
  };
  for (const scale of [30, 8]) {
    it(`hits the truck at its dock's centre, and the dock outside the truck, at ${scale} px per metre`, () => {
      expect(pickAt(scale, { x: 28, y: -6.8 })).toBe("T1");
      // outside the truck (x 27.04 to 28.96), inside the dock (26.8 to 29.2)
      expect(pickAt(scale, { x: 29.1, y: -6.8 })).toBe("D2");
      expect(pickAt(scale, { x: 31, y: -6.8 })).toBeNull();
    });
    it(`hits the truck on its cab at the dock's closed end, and an empty dock inside its bracket, at ${scale} px per metre`, () => {
      // T1's cab is the lower 1.57 m of its 13.12 m (y -13.36 to -11.79); D1 has no truck
      expect(pickAt(scale, { x: 28, y: -12.8 })).toBe("T1");
      const d1 = map.facilities.find((f) => f.id === "D1")!;
      expect(d1.shape).toMatchObject({ kind: "dock", truck: null });
      expect(pickAt(scale, { x: d1.x, y: d1.y })).toBe("D1");
    });
    it(`hits a rack on its band, and a vehicle standing in its aisle before it, at ${scale} px per metre`, () => {
      expect(pickAt(scale, { x: 1.0, y: 2.0 })).toBe("R1");
      const a12 = map.vehicles.find((v) => v.id === "A12")!;
      expect(pickAt(scale, a12)).toBe("A12");
      // the aisle between two vehicles is the rack's box
      expect(pickAt(scale, { x: 0, y: 1.0 })).toBe("R1");
    });
  }
  it("hits a staging area inside its outline between cells", () => {
    expect(pickAt(30, { x: 14.25, y: 1.15 })).toBe("SA1");
    expect(pickAt(30, { x: 14.25, y: 0.375 })).toBe("SA1");
    expect(pickAt(30, { x: 14.25, y: 1.8 })).toBeNull();
  });
});

describe("stands and production lines (pick)", () => {
  const projection = projectionOf("warehouse-sprites"),
    map = mapOf(projection),
    nodes = new Map(map.nodes.map((n) => [n.id, n]));
  const pickAt = (scale: number, p: { x: number; y: number }) => {
    const c = cameraAt(scale),
      s = screen(c, p);
    return pickMap(map, projection.glyphs, c, s.x, s.y);
  };
  const centre = (id: string, scale: number, detail: "symbol" | "true") => {
    const box = facilityBox(map.facilities.find((f) => f.id === id)!, map, nodes, scale, detail);
    return { x: box.x, y: box.y };
  };
  for (const [scale, detail] of [[8, "symbol"], [30, "true"]] as const) {
    it(`picks S1 and L2 on their boxes, at ${scale} px per metre`, () => {
      expect(pickAt(scale, centre("S1", scale, detail))).toBe("S1");
      expect(pickAt(scale, centre("L2", scale, detail))).toBe("L2");
      expect(pickAt(scale, centre("S2", scale, detail))).toBe("S2");
      // beside S1, outside its box and clear of every other
      expect(pickAt(scale, { x: 34, y: -3.5 })).toBeNull();
    });
    it(`selects L2 from a point of its output square, at ${scale} px per metre`, () => {
      // the output square is on the node of L2 (52, 0), away from the body of the line
      const body = centre("L2", scale, detail);
      expect(Math.abs(body.y)).toBeGreaterThan(0.3);
      expect(pickAt(scale, { x: 52, y: 0 })).toBe("L2");
      expect(pickAt(scale, { x: 52.2, y: 0.2 })).toBe("L2");
    });
  }
  it("does not pick the stand of a line separately: its glyph is skipped", () => {
    expect(map.parts.map((p) => p.id)).toEqual(["L1s", "L2s", "L3s"]);
    expect(pickAt(30, { x: 46, y: -1.5 })).toBe("L1");
  });
});

describe("pickMap with vehicles in the lanes of a passing strip", () => {
  const frame = withPassing(loadFrame("corridor-wait"), [["C", "D"]]);
  const projection = new Projector(frame.initialState ?? frame.state).project(frame),
    map = mapOf(projection),
    camera = cameraAt(40);
  const agv = map.vehicles.find((v) => v.id === "AGV-1")!;

  it("hits a vehicle at true size where it is drawn, and not where the model has it", () => {
    const drawn = screen(camera, agv.drawn),
      recorded = screen(camera, agv);
    expect(drawn.y).toBeGreaterThan(recorded.y);
    expect(pickMap(map, projection.glyphs, camera, drawn.x + 5, drawn.y)).toBe("AGV-1");
    // the body is 0.6 m across: the line of nodes is outside it
    expect(pickMap(map, projection.glyphs, camera, recorded.x + 5, recorded.y)).not.toBe("AGV-1");
  });
  it("hits a vehicle at symbol level where its symbol is", () => {
    const symbols = cameraAt(8),
      centre = screen(symbols, agv);
    expect(pickMap(map, projection.glyphs, symbols, centre.x, centre.y)).toBe("AGV-1");
  });
});
