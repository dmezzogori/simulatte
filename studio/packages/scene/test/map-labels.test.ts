import { describe, expect, it } from "vitest";
import { Projector } from "../src/project";
import { detailAt, type MapNode } from "../src/map/model";
import { DRAWN, facilityBox } from "../src/draw/facility";
import { fitCamera } from "../src/draw/fit";
import { estimateWidth, lineHeight, overlaps, type Box } from "../src/draw/labels";
import { mapLabels, screenBox, type MapText } from "../src/draw/map-labels";
import type { MapCamera } from "../src/draw/pick";
import { loadFrame } from "./fixtures";

/** The canvas of the render harness (`studio/harness`). */
const W = 1200,
  H = 500;

/**
 * The texts the scene places on a fixture's map, as `Scene` builds the input: the fitted camera, or `scale` px/m
 * centred on (x, y) (the fit's centre when absent), the facilities drawn as sprites with their boxes, and at true-size
 * level the nodes whose centre is within the scene's culling margin.
 */
function labelsOf(name: string, view: { scale?: number; x?: number; y?: number; selected?: string } = {}) {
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
  const detail = detailAt(map, camera.scale);
  const facilities = map.facilities.filter((f) => DRAWN.has(f.kind));
  const nodesById = new Map(map.nodes.map((n) => [n.id, n]));
  const boxes = facilities.map((f) => facilityBox(f, map, nodesById, camera.scale, detail));
  const onScreen = (n: MapNode) => {
    const sx = camera.x + n.x * camera.scale,
      sy = camera.y - n.y * camera.scale;
    return sx >= -200 && sy >= -100 && sx <= W + 200 && sy <= H + 100;
  };
  const selected = view.selected ?? null;
  const nodes = map.nodes.filter((n) => (detail === "true" || n.id === selected) && onScreen(n));
  const texts = mapLabels({
    map,
    camera,
    width: W,
    height: H,
    detail,
    facilities,
    boxes,
    nodesById,
    selected,
    outlined: new Set(selected && facilities.some((f) => f.id === selected) ? [selected] : []),
    nodes,
    measure: estimateWidth,
  });
  /** The screen rectangle of a text, as the estimator measures it. */
  const rect = (t: MapText): Box => {
    const w = estimateWidth(t.content, t.bold, 12),
      h = lineHeight(12),
      sx = camera.x + t.x * camera.scale,
      top = camera.y - t.y * camera.scale - t.anchorY * h;
    return { left: sx - w / 2, right: sx + w / 2, top, bottom: top + h };
  };
  const footprints = facilities.map((f, i) => ({ id: f.id, box: screenBox(boxes[i]!, camera) }));
  return { map, camera, detail, texts, rect, footprints, nodes };
}

const owner = (t: MapText): string => t.key.split("\u0000")[0]!;
const visibleOnCanvas = (b: Box) => b.right > 0 && b.left < W && b.bottom > 0 && b.top < H;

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
