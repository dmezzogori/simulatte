import { describe, expect, it } from "vitest";
import { Projector } from "../src/project";
import { detailAt, type MapNode } from "../src/map/model";
import { BAY_PX, DRAWN, facilityBox, outputBox } from "../src/draw/facility";
import { fitCamera } from "../src/draw/fit";
import { estimateWidth, lineHeight, overlaps, type Box } from "../src/draw/labels";
import { MapLabelCache, facilityObstacles, mapLabels, onCanvas, screenBox, type MapText } from "../src/draw/map-labels";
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
  const nodes = map.nodes.filter((n) => detail === "true" || n.id === selected);
  const placed = mapLabels({
    map,
    scale: camera.scale,
    detail,
    facilities,
    boxes,
    nodesById,
    selected,
    outlined: new Set(selected && facilities.some((f) => f.id === selected) ? [selected] : []),
    nodes,
    measure: estimateWidth,
  });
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
  return { map, camera, detail, texts, rect, footprints, nodes: nodes.filter(nodeOnCanvas), facilities, boxes, nodesById };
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
    expect(view.detail).toBe("symbol");
    expect(overlapping(view, ["name", "count"])).toEqual([]);
    expect(onOthers(view)).toEqual([]);
    // every name shows; the counts that met a name or a footprint went beside their name
    const names = view.texts.filter((t) => t.kind === "name").map(owner);
    expect(names).toEqual(view.map.facilities.map((f) => f.id));
    const keys = shownKeys(view);
    for (const id of ["area-0.0", "area-0.1", "parking-A", "parking-C", "station-A", "rack-W0", "dock-D0"])
      expect(keys).toContain(`${id}:count`);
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
      nodes: v.map.nodes.filter(() => v.detail === "true"),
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
      nodes: map.nodes.filter((n) => detail === "true" || n.id === selected),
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

