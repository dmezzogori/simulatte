import { describe, expect, it } from "vitest";
import { Projector } from "../src/project";
import { detailAt, floorMarksAt, type MapNode, type VehicleItem } from "../src/map/model";
import { BAY_PX, DRAWN, facilityBox, outputBox } from "../src/draw/facility";
import { fitCamera } from "../src/draw/fit";
import { estimateWidth, lineHeight, overlaps, type Box } from "../src/draw/labels";
import {
  MapLabelCache,
  facilityObstacles,
  mapLabels,
  markObstacles,
  onCanvas,
  screenBox,
  vehicleLabels,
  type MapText,
  type VehicleText,
} from "../src/draw/map-labels";
import { vehicleFrame } from "../src/draw/vehicle";
import { OUTLINE_REACH_PX } from "../src/draw/overlay";
import type { MapCamera } from "../src/draw/pick";
import { loadFrame } from "./fixtures";

/** The canvas of the render harness (`studio/harness`). */
const W = 1200,
  H = 500;

interface View {
  scale?: number;
  x?: number;
  y?: number;
  /** Pixels added to the camera after it is set: a pan. */
  pan?: { x: number; y: number };
  selected?: string;
}

/**
 * The texts the scene draws on a fixture's map, built as `Scene` builds them: the fitted camera, or `scale` px/m
 * centred on (x, y) (the fit's centre when absent), then panned; the facilities drawn as sprites with their boxes, every
 * node at true-size level (else the selected one); the whole map placed, and the texts on the canvas kept.
 */
function labelsOf(name: string, view: View = {}) {
  const frame = loadFrame(name);
  const projection = new Projector(frame.initialState ?? frame.state).project(frame);
  const map = projection.map!;
  const fit = fitCamera(projection, W, H)!;
  let camera: MapCamera = fit;
  if (view.scale !== undefined) {
    const x = view.x ?? (W / 2 - fit.x) / fit.scale,
      y = view.y ?? (fit.y - H / 2) / fit.scale;
    camera = { x: W / 2 - x * view.scale, y: H / 2 + y * view.scale, scale: view.scale };
  }
  if (view.pan) camera = { ...camera, x: camera.x + view.pan.x, y: camera.y + view.pan.y };
  const detail = detailAt(map, camera.scale);
  const facilities = map.facilities.filter((f) => DRAWN.has(f.kind));
  const nodesById = new Map(map.nodes.map((n) => [n.id, n]));
  const boxes = facilities.map((f) => facilityBox(f, map, nodesById, camera.scale, detail));
  const selected = view.selected ?? null;
  const nodes = map.nodes.filter((n) => floorMarksAt(map, camera.scale) || n.id === selected);
  const input = {
    map,
    scale: camera.scale,
    detail,
    facilities,
    boxes,
    nodesById,
    selected,
    outlined: new Set(selected && (facilities.some((f) => f.id === selected) || map.vehicles.some((v) => v.id === selected)) ? [selected] : []),
    nodes,
    measure: estimateWidth,
  };
  const placed = mapLabels(input);
  const texts = placed.filter((t) => onCanvas(t, camera, W, H));
  /** The canvas rectangle of a text, as the estimator measures it. */
  const rect = (t: MapText): Box => {
    const w = estimateWidth(t.content, t.bold, 12),
      h = lineHeight(12),
      sx = camera.x + t.x * camera.scale,
      top = camera.y - t.y * camera.scale - t.anchorY * h;
    return { left: sx - w / 2, right: sx + w / 2, top, bottom: top + h };
  };
  const footprints = facilities.map((f, i) => ({ id: f.id, box: screenBox(boxes[i]!, camera) }));
  const nodeOnCanvas = (n: MapNode) => {
    const sx = camera.x + n.x * camera.scale,
      sy = camera.y - n.y * camera.scale;
    return sx >= 0 && sy >= 0 && sx <= W && sy <= H;
  };
  return { map, camera, detail, texts, rect, footprints, nodes: nodes.filter(nodeOnCanvas), facilities, boxes, nodesById, input };
}

const owner = (t: MapText): string => t.key.split("\u0000")[0]!;
const visibleOnCanvas = (b: Box) => b.right > 0 && b.left < W && b.bottom > 0 && b.top < H;
const inside = (b: Box) => b.left >= 0 && b.right <= W && b.top >= 0 && b.bottom <= H;

/** Pairs of texts of the given kinds whose rectangles overlap, both on the canvas. */
function overlapping(view: ReturnType<typeof labelsOf>, kinds: MapText["kind"][]): string[] {
  const shown = view.texts.filter((t) => kinds.includes(t.kind) && visibleOnCanvas(view.rect(t)));
  const found: string[] = [];
  shown.forEach((a, i) =>
    shown.slice(i + 1).forEach((b) => {
      if (overlaps(view.rect(a), view.rect(b))) found.push(`${a.key} / ${b.key}`);
    }),
  );
  return found;
}

/** Facility texts that overlap the footprint of another facility. */
function onOthers(view: ReturnType<typeof labelsOf>): string[] {
  return view.texts
    .filter((t) => t.kind !== "node")
    .flatMap((t) =>
      view.footprints
        .filter((f) => f.id !== owner(t) && overlaps(view.rect(t), f.box))
        .map((f) => `${t.key} on ${f.id}`),
    );
}

const shownKeys = (view: ReturnType<typeof labelsOf>) => view.texts.map((t) => t.key.replace("\u0000", ":"));

describe("map labels on the plant", () => {
  it("fitted, the facility labels do not overlap one another or another facility", () => {
    const view = labelsOf("plant");
    expect(view.detail).toBe("true");
    expect(overlapping(view, ["name", "count"])).toEqual([]);
    expect(onOthers(view)).toEqual([]);
    // every name shows. The vehicles are 2 m long, so the fitted plant (about 17.0 px/m, the fit keeping room for the
    // widest yard text, `yard · 99 trucks · 99 late`) is drawn at true size, without the id of every node (a metre is
    // shorter than a vehicle symbol). The counts of parking-A and parking-B find no place beside their names clear of
    // the boxes of their neighbours, drawn at true size, and are hidden; the others went beside their name.
    const names = view.texts.filter((t) => t.kind === "name").map(owner);
    expect(names).toEqual(view.map.facilities.map((f) => f.id));
    const keys = shownKeys(view);
    for (const id of ["area-0.0", "area-0.1", "parking-C", "station-A", "rack-W0", "dock-D0"])
      expect(keys).toContain(`${id}:count`);
    for (const id of ["parking-A", "parking-B"]) expect(keys).not.toContain(`${id}:count`);
    const count = view.texts.find((t) => t.key === "area-0.1\u0000count")!,
      name = view.texts.find((t) => t.key === "area-0.1\u0000name")!;
    expect(view.rect(count).left).toBeGreaterThan(view.rect(name).right);
    expect(count.y).toBeCloseTo(name.y);
  });

  it("at 30 px/m on the rack, no two node labels overlap, nor any label another", () => {
    const view = labelsOf("plant", { scale: 30, x: 7.95, y: 2.8 });
    expect(view.detail).toBe("true");
    expect(overlapping(view, ["node"])).toEqual([]);
    expect(overlapping(view, ["name", "count", "node"])).toEqual([]);
    expect(onOthers(view)).toEqual([]);
    const nodes = view.texts.filter((t) => t.kind === "node");
    // some ids give way, many stay
    expect(nodes.length).toBeGreaterThan(30);
    expect(nodes.length).toBeLessThan(view.nodes.length);
  });

  it("always shows the selected node's id, first", () => {
    const hidden = labelsOf("plant", { scale: 30, x: 7.95, y: 2.8 });
    const shown = new Set(hidden.texts.map((t) => t.key));
    const missing = hidden.nodes.find((n) => !shown.has(n.id))!;
    expect(missing).toBeTruthy();
    const selected = labelsOf("plant", { scale: 30, x: 7.95, y: 2.8, selected: missing.id });
    expect(selected.texts[0]).toMatchObject({ key: missing.id, kind: "node" });
    expect(overlapping(selected, ["name", "count", "node"])).toEqual([]);
  });

  it("puts the selected facility's texts first", () => {
    const view = labelsOf("plant", { selected: "area-0.0" });
    expect(view.texts.slice(0, 2).map((t) => t.key)).toEqual(["area-0.0\u0000name", "area-0.0\u0000count"]);
    expect(overlapping(view, ["name", "count"])).toEqual([]);
  });

  it("places the same labels for the same frame and camera", () => {
    expect(labelsOf("plant").texts).toEqual(labelsOf("plant").texts);
  });
});

describe("map labels on the other fixtures", () => {
  it("warehouse-sprites at 8 px/m: no facility labels overlap one another or another facility", () => {
    const view = labelsOf("warehouse-sprites", { scale: 8, x: 29, y: -2 });
    expect(overlapping(view, ["name", "count", "node"])).toEqual([]);
    expect(onOthers(view)).toEqual([]);
    expect(view.texts.filter((t) => t.kind === "name").length).toBeGreaterThan(8);
  });

  it("components fitted: no facility labels overlap one another or another facility", () => {
    const view = labelsOf("components");
    expect(overlapping(view, ["name", "count"])).toEqual([]);
    expect(onOthers(view)).toEqual([]);
    expect(view.texts.filter((t) => t.kind === "name").map(owner)).toEqual(view.map.facilities.map((f) => f.id));
  });

  it("components at 30 px/m on the rack: no labels overlap", () => {
    const view = labelsOf("components", { scale: 30, x: -4, y: 6.125 });
    expect(overlapping(view, ["name", "count", "node"])).toEqual([]);
    expect(onOthers(view)).toEqual([]);
  });
});

describe("map labels under a pan", () => {
  /**
   * Over a sweep of pans, every text drawn stands where the unpanned view puts it, and every text the unpanned view
   * places that lies wholly on the panned canvas is drawn: what shows does not depend on where the camera looks.
   */
  function sweep(name: string, base: View): number {
    const reference = labelsOf(name, base);
    const all = new Map(mapLabelsOf(name, base).map((t) => [t.key, t] as const));
    let checked = 0;
    for (let d = -500; d <= 500; d += 13)
      for (const pan of [
        { x: d, y: 0 },
        { x: 0, y: d / 2 },
      ]) {
        const view = labelsOf(name, { ...base, pan });
        const drawn = new Map(view.texts.map((t) => [t.key, t] as const));
        for (const [key, text] of drawn) {
          const placed = all.get(key);
          expect([key, text.x, text.y, text.anchorY]).toEqual([key, placed?.x, placed?.y, placed?.anchorY]);
        }
        for (const [key, text] of all)
          if (inside(view.rect(text))) expect(drawn.has(key), `${key} at pan ${pan.x}, ${pan.y}`).toBe(true);
        checked += drawn.size;
      }
    expect(reference.texts.length).toBeGreaterThan(0);
    return checked;
  }
  /** Every text the scene places for the view, on the canvas or not. */
  function mapLabelsOf(name: string, view: View) {
    const v = labelsOf(name, view);
    return mapLabels({
      map: v.map,
      scale: v.camera.scale,
      detail: v.detail,
      facilities: v.facilities,
      boxes: v.boxes,
      nodesById: v.nodesById,
      selected: null,
      outlined: new Set(),
      nodes: v.map.nodes.filter(() => floorMarksAt(v.map, v.camera.scale)),
      measure: estimateWidth,
    });
  }

  it("the plant at 40 px/m: node ids and facility texts stay put", () => {
    expect(sweep("plant", { scale: 40 })).toBeGreaterThan(1000);
  });
  it("the plant fitted", () => {
    expect(sweep("plant", {})).toBeGreaterThan(500);
  });
  it("the plant at 60 px/m and the components at 30 px/m, where a text took a later place", () => {
    expect(sweep("plant", { scale: 60 })).toBeGreaterThan(500);
    expect(sweep("components", { scale: 30, x: -4, y: 6.125 })).toBeGreaterThan(500);
  });
  it("warehouse-sprites at 8 px/m", () => {
    expect(sweep("warehouse-sprites", { scale: 8, x: 29, y: -2 })).toBeGreaterThan(200);
  });
});

describe("the obstacles of a facility", () => {
  it("are a buffer's box and the bay square on its node, in pixels from the world's origin", () => {
    const view = labelsOf("corridor-wait", { scale: 8 });
    const i = view.facilities.findIndex((f) => f.id === "East-In");
    const facility = view.facilities[i]!,
      box = view.boxes[i]!;
    const input = { scale: 8, detail: view.detail, nodesById: view.nodesById, outlined: new Set<string>() };
    const found = facilityObstacles(facility, box, input);
    const node = view.nodesById.get(facility.nodes[0]!)!;
    expect(found).toHaveLength(1 + facility.nodes.length);
    expect(found[0]).toEqual({ ...screenBox(box, { x: 0, y: 0, scale: 8 }), owner: "East-In" });
    const bay = found[1]!;
    expect(bay.owner).toBe("East-In");
    expect(bay.right - bay.left).toBeCloseTo(BAY_PX);
    expect(bay.bottom - bay.top).toBeCloseTo(BAY_PX);
    expect((bay.left + bay.right) / 2).toBeCloseTo(node.x * 8);
    expect((bay.top + bay.bottom) / 2).toBeCloseTo(-node.y * 8);
    // the selection outline grows the box on every side
    const grown = facilityObstacles(facility, box, { ...input, outlined: new Set(["East-In"]) })[0]!;
    expect(grown.left).toBeCloseTo(found[0]!.left - OUTLINE_REACH_PX);
    expect(grown.right).toBeCloseTo(found[0]!.right + OUTLINE_REACH_PX);
    expect(grown.top).toBeCloseTo(found[0]!.top - OUTLINE_REACH_PX);
    expect(grown.bottom).toBeCloseTo(found[0]!.bottom + OUTLINE_REACH_PX);
  });

  it("of a production line are its body, the bay squares of its other nodes and its output square", () => {
    const view = labelsOf("plant");
    const i = view.facilities.findIndex((f) => f.id === "line-L1");
    const facility = view.facilities[i]!,
      scale = view.camera.scale;
    const found = facilityObstacles(facility, view.boxes[i]!, {
      scale,
      detail: view.detail,
      nodesById: view.nodesById,
      outlined: new Set(),
    });
    // the first node carries the output square instead of a bay square
    expect(found).toHaveLength(1 + (facility.nodes.length - 1) + 1);
    expect(found.every((o) => o.owner === "line-L1")).toBe(true);
    const output = outputBox(facility, view.nodesById, scale, view.detail)!;
    expect(found.at(-1)).toEqual({ ...screenBox(output, { x: 0, y: 0, scale }), owner: "line-L1" });
  });
});

describe("the cache of map labels", () => {
  /** The input of `mapLabels` for a frame projected by `projector`, as `Scene` builds it. */
  function inputOf(projector: Projector, name: string, scale: number, selected: string | null) {
    const map = projector.project(loadFrame(name)).map!;
    const detail = detailAt(map, scale);
    const facilities = map.facilities.filter((f) => DRAWN.has(f.kind));
    const nodesById = new Map(map.nodes.map((n) => [n.id, n]));
    return {
      map,
      scale,
      detail,
      facilities,
      boxes: facilities.map((f) => facilityBox(f, map, nodesById, scale, detail)),
      nodesById,
      selected,
      outlined: new Set(selected && facilities.some((f) => f.id === selected) ? [selected] : []),
      nodes: map.nodes.filter((n) => floorMarksAt(map, scale) || n.id === selected),
      measure: estimateWidth,
    };
  }

  it("gives what a fresh placement gives across frames, selections, scales and layouts", () => {
    // corridor-wait and corridor-idle differ in counts and in the vehicles resting in a parking area; plant and
    // components are other layouts; the selections are a facility, a vehicle, a node, a part and nothing
    const frames = ["corridor-wait", "corridor-idle", "two-fleets", "plant", "components", "corridor-wait"];
    const selections = [null, "East", "AGV-1", "W0:2", "stand-L1", "truck-1", "Rack"];
    const projector = new Projector(loadFrame("corridor-wait").initialState ?? loadFrame("corridor-wait").state);
    const cache = new MapLabelCache();
    let steps = 0;
    for (const name of frames)
      for (const scale of [8, 30, 30, 60])
        for (const selected of selections) {
          const input = inputOf(projector, name, scale, selected);
          expect(cache.place(input)).toEqual(mapLabels(input));
          steps++;
        }
    expect(steps).toBe(frames.length * 4 * selections.length);
  });
});


describe("vehicle labels", () => {
  /**
   * The map's texts and the vehicle labels as the scene places them for a view: the map placed through a cache, then
   * the vehicles drawn (within the scene's margin of the canvas) placed against its field.
   */
  function vehiclesOf(name: string, view: View = {}) {
    const base = labelsOf(name, view);
    const { camera, map, detail } = base;
    const cache = new MapLabelCache();
    const mapTexts = cache.place(base.input);
    const vehicles = map.vehicles.filter((v) => {
      const frame = vehicleFrame(v, camera.scale, detail),
        sx = camera.x + frame.x * camera.scale,
        sy = camera.y - frame.y * camera.scale;
      return sx >= -200 && sy >= -100 && sx <= W + 200 && sy <= H + 100;
    });
    const input = {
      scale: camera.scale,
      detail,
      vehicles,
      selected: base.input.selected,
      outlined: base.input.outlined,
      measure: estimateWidth,
    };
    const labels = vehicleLabels(input, cache.field);
    /** The canvas rectangle of a vehicle label, as the estimator measures it. */
    const labelRect = (t: VehicleText): Box => {
      const w = estimateWidth(t.content, true, 12),
        h = lineHeight(12),
        sx = camera.x + t.x * camera.scale,
        top = camera.y - t.y * camera.scale - t.anchorY * h;
      return { left: sx - w / 2, right: sx + w / 2, top, bottom: top + h };
    };
    /** A vehicle's body on the canvas, as the map draws it. */
    const body = (id: string): Box => {
      const frame = vehicleFrame(map.vehicles.find((v) => v.id === id)!, camera.scale, detail);
      return screenBox({ x: frame.x, y: frame.y, hw: frame.length / 2, hh: frame.width / 2, rotation: frame.heading }, camera);
    };
    const label = (id: string) => labels.find((t) => t.vehicle === id)!;
    return { ...base, cache, mapTexts, vehicles, vehicleInput: input, labels, labelRect, body, label };
  }
  type Vehicles = ReturnType<typeof vehiclesOf>;
  /**
   * Vehicle labels that overlap a facility text, another vehicle label, another vehicle's body, or a footprint that does
   * not hold the vehicle.
   */
  function collisions(view: Vehicles): string[] {
    const found: string[] = [];
    view.labels.forEach((t, i) => {
      const box = view.labelRect(t),
        centre = view.body(t.vehicle),
        cx = (centre.left + centre.right) / 2,
        cy = (centre.top + centre.bottom) / 2;
      for (const text of view.texts) if (overlaps(box, view.rect(text))) found.push(`${t.vehicle} on ${text.key}`);
      for (const other of view.labels.slice(i + 1))
        if (overlaps(box, view.labelRect(other))) found.push(`${t.vehicle} on ${other.vehicle}'s label`);
      for (const other of view.vehicles)
        if (other.id !== t.vehicle && overlaps(box, view.body(other.id))) found.push(`${t.vehicle} on ${other.id}`);
      for (const f of view.footprints) {
        const holds = f.box.left < cx && cx < f.box.right && f.box.top < cy && cy < f.box.bottom;
        if (!holds && overlaps(box, f.box)) found.push(`${t.vehicle} on ${f.id}`);
      }
    });
    return found;
  }

  it("on the plant fitted, C-1 at the dock's mouth reads above it, and B-1 clear of station-B", () => {
    const view = vehiclesOf("plant");
    // C-1's body is 2 m long and stands on the dock's edge: no place of its label is clear of the dock, so it takes the
    // first place clear of texts, above its body, over the dock's frame; nothing else collides
    expect(collisions(view)).toEqual(["C-1 on dock-D0"]);
    const dock = view.footprints.find((f) => f.id === "dock-D0")!.box;
    const c1 = view.labelRect(view.label("C-1")),
      body = view.body("C-1");
    expect(view.label("C-1").candidate).toBe(0);
    expect(body.right).toBeGreaterThan(dock.left);
    expect(c1.bottom).toBeLessThanOrEqual(body.top);
    // B-1 rests in parking-B: its label stays in the area, clear of the "P" and of station-B's name below
    const b1 = view.labelRect(view.label("B-1"));
    const i = view.facilities.findIndex((f) => f.id === "parking-B");
    const mark = markObstacles(view.facilities[i]!, view.boxes[i]!, view.camera.scale)[0]!;
    const shift = (b: Box): Box => ({
      left: b.left + view.camera.x,
      right: b.right + view.camera.x,
      top: b.top + view.camera.y,
      bottom: b.bottom + view.camera.y,
    });
    expect(overlaps(b1, shift(mark))).toBe(false);
    expect(b1.left).toBeGreaterThanOrEqual(view.body("B-1").right);
  });

  it("on the components fitted, B-1 in the rack's aisle reads clear of the rack's name", () => {
    const view = vehiclesOf("components");
    const name = view.texts.find((t) => t.key === "Rack\u0000name")!;
    expect(overlaps(view.labelRect(view.label("B-1")), view.rect(name))).toBe(false);
    // with the tests' estimator, wider than Pixi's measure, A-1 and C-1 find no free place; their first places meet no
    // text, so they are drawn there, over a footprint and a body (in the harness's render C-1 takes the place above)
    expect(collisions(view)).toEqual(["A-1 on A-2", "A-1 on Parking A", "C-1 on Dock"]);
    expect(view.labels.filter((t) => ["A-1", "C-1"].includes(t.vehicle)).map((t) => t.candidate)).toEqual([0, 0]);
    // B-1 stands inside the rack's box, so its label may lie over it: above the vehicle, in the aisle
    const b1 = view.labelRect(view.label("B-1"));
    expect(b1.bottom).toBeLessThanOrEqual(view.body("B-1").top);
  });

  it("never hides a label: with no free place it takes the first place clear of texts, over a footprint or a body", () => {
    const view = vehiclesOf("warehouse-sprites", { scale: 8, x: 29, y: -2 });
    expect(view.labels.map((t) => t.vehicle).sort()).toEqual(view.vehicles.filter((v) => v.short).map((v) => v.id).sort());
    // A13 to A16 stand 10 px apart: A14's label is below its symbol over B1's box, A15's right of it over A16's body;
    // no vehicle label lies over a text or another label
    expect(collisions(view)).toEqual(["A10 on D1", "A14 on B1", "A15 on A16"]);
    expect([view.label("A14").candidate, view.label("A15").candidate]).toEqual([0, 2]);
  });

  it("places the selected vehicle first, and the others in natural id order", () => {
    const view = vehiclesOf("warehouse-sprites", { scale: 8, x: 29, y: -2, selected: "A15" });
    expect(view.labels[0]!.vehicle).toBe("A15");
    const rest = view.labels.slice(1).map((t) => t.vehicle);
    expect(rest).toEqual(view.vehicles.filter((v) => v.short && v.id !== "A15").map((v) => v.id));
    // first, the selected vehicle's label takes a free place, and A14's gives way
    const a15 = view.labelRect(view.label("A15"));
    expect(view.labels.slice(1).some((t) => overlaps(view.labelRect(t), a15))).toBe(false);
  });

  it("leaves the map's texts and its field as they were, and gives the same labels for the same input", () => {
    for (const name of ["plant", "components", "corridor-wait", "advanced-charging"]) {
      const view = vehiclesOf(name);
      expect(view.cache.place(view.input)).toBe(view.mapTexts);
      expect(view.mapTexts).toEqual(mapLabels(view.input));
      expect(vehicleLabels(view.vehicleInput, view.cache.field)).toEqual(view.labels);
      // the cache hands out a view that answers `blocks` only
      expect(Object.keys(view.cache.field)).toEqual(["blocks"]);
      expect(view.labels.length).toBeGreaterThan(0);
    }
  });

  it("at true size, a label goes above its vehicle unless that place is taken, and then not onto a text", () => {
    const view = vehiclesOf("components", { scale: 30, x: -4, y: 6.125 });
    expect(view.detail).toBe("true");
    // A-1's place above meets the name Parking A and no place is free: it takes the first clear of texts, below; A-2's
    // place above meets A-1's body; B-2 and C-1 stand where the places above meet texts
    expect(Object.fromEntries(view.labels.map((t) => [t.vehicle, t.candidate]))).toEqual({
      "A-1": 1,
      "A-2": 3,
      "B-1": 0,
      "B-2": 1,
      "C-1": 1,
      "C-2": 0,
    });
    for (const t of view.labels.filter((t) => t.candidate === 0)) {
      expect(t.anchorY).toBe(1);
      expect(view.labelRect(t).bottom).toBeLessThanOrEqual(view.body(t.vehicle).top + 1e-6);
    }
    expect(collisions(view).filter((c) => c.includes("\u0000"))).toEqual([]);
  });

  it("keeps a moving vehicle's label where it was while that place is free", () => {
    /** Moves one vehicle 900 px along x, one pixel a frame, and counts the changes of its label's place. */
    function sweep(name: string, id: string, memory: boolean, at: View = {}): { changes: number; short: number } {
      const view = vehiclesOf(name, at);
      const start = view.map.vehicles.find((v) => v.id === id)!,
        scale = view.camera.scale;
      let held = new Map<string, number>(),
        last = -1,
        run = 0,
        changes = 0,
        short = 0;
      for (let d = -300; d < 600; d++) {
        const moved: VehicleItem = {
          ...start,
          x: start.x + d / scale,
          drawn: { ...start.drawn, x: start.drawn.x + d / scale },
        };
        const vehicles = view.map.vehicles.map((v) => (v.id === id ? moved : v));
        const placed = vehicleLabels({ ...view.vehicleInput, vehicles, ...(memory ? { held } : {}) }, view.cache.field);
        held = new Map(placed.map((t) => [t.vehicle, t.candidate]));
        const now = placed.find((t) => t.vehicle === id)!.candidate;
        if (last >= 0 && now !== last) {
          changes++;
          if (run < 16) short++;
          run = 0;
        }
        run++;
        last = now;
      }
      return { changes, short };
    }
    const rack = { scale: 30, x: 7.95, y: 2.8 },
      dock = { scale: 30, x: 44, y: 2.8 };
    const runs = [
      ["plant-passing", "AB-3", { scale: 30, x: 2.5, y: 4.5 }],
      ["plant-passing", "AB-2", { scale: 30, x: 2.5, y: 4.5 }],
      ["plant-yard", "C-1", dock],
      ["plant", "A-1", rack],
      ["plant", "C-1", dock],
      ["components", "C-2", {}],
    ] as const;
    const without = runs.map(([name, id, at]) => sweep(name, id, false, at)),
      held = runs.map(([name, id, at]) => sweep(name, id, true, at));
    const total = (r: { changes: number }[]) => r.reduce((sum, x) => sum + x.changes, 0),
      shortStays = (r: { short: number }[]) => r.reduce((sum, x) => sum + x.short, 0);
    // measured over the six sweeps: 28 changes without memory and 18 with; 2 stays shorter than 16 px without and 1
    // with (the components sweep). The sweeps of the plant are at 30 px/m, where the label goes above or below the
    // vehicle and meets the ids of the nodes it passes. The bounds leave room around the measured values.
    expect(total(without)).toBeGreaterThanOrEqual(20);
    expect(total(held)).toBeLessThan(total(without));
    expect(total(held)).toBeLessThanOrEqual(22);
    expect(shortStays(held)).toBeLessThan(shortStays(without));
    expect(shortStays(held)).toBeLessThanOrEqual(2);
  });

  it("gives up a held place when it is blocked, and ignores one for a vehicle not held", () => {
    const view = vehiclesOf("plant");
    // C-1's rule place is above (0). Held on left (3), which no text meets, it stays; held on below (1), which a text
    // meets, it takes the rule's place (a place over the dock's frame is not blocked, only texts block)
    const place = (held: Map<string, number>) =>
      vehicleLabels({ ...view.vehicleInput, held }, view.cache.field).find((t) => t.vehicle === "C-1")!.candidate;
    expect(place(new Map())).toBe(0);
    expect(place(new Map([["C-1", 3]]))).toBe(3);
    expect(place(new Map([["C-1", 1]]))).toBe(0);
    // B-1's rule place is right (2); held on left (3), which is free too, it keeps left
    const b1 = (held: Map<string, number>) =>
      vehicleLabels({ ...view.vehicleInput, held }, view.cache.field).find((t) => t.vehicle === "B-1")!.candidate;
    expect(b1(new Map())).toBe(2);
    expect(b1(new Map([["B-1", 3]]))).toBe(3);
    expect(b1(new Map([["C-1", 3]]))).toBe(2);
  });
});
