import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import { detailAt, floorMarksAt, type MapModel } from "../src/map/model";
import { PALETTE } from "../src/draw/palette";
import { describe as describeEntity, type DetailLine } from "../src/map/describe";
import { overview } from "../src/map/overview";
import { orderAtDock, orderOfArea, ordersOfDock, shippingOf } from "../src/map/shipping";
import { DRAWN, facilityBox } from "../src/draw/facility";
import { FIT_MARGIN_PX, YARD_MARGIN_SHARE, fitCamera } from "../src/draw/fit";
import { estimateWidth, lineHeight, overlaps, type Box, type Measure } from "../src/draw/labels";
import {
  MapLabelCache,
  YARD_KEY,
  mapLabels,
  onCanvas,
  screenBox,
  textColour,
  yardCandidates,
  type MapLabelInput,
  type MapText,
} from "../src/draw/map-labels";
import { footprintBox } from "../src/draw/holders";
import type { MapCamera } from "../src/draw/pick";
import { loadFrame, loadFrozen } from "./fixtures";

// The plant's yard and open orders. `plant-yard` is the small reference plant at 2480 s: orders 2 and 3 wait in the yard
// since 1401 and 1500, order 1's truck is at dock-D0 with 4 of its 5 pallets, orders 1 and 2 are past their deadlines
// (2400, 2401) and order 3 is not (3000), area-0.0 was freed by order 1 and holds order 3, area-0.1 holds order 2.

const mapOf = (frame: PreparedFrame): MapModel => new Projector(frame.initialState ?? frame.state).project(frame).map!;
const none = { filter: "", waitingOnly: false };
const texts = (lines: readonly DetailLine[] | null): string[] => (lines ?? []).map((l) => l.text);

/** The plant frame as an older version, which records no yard and no orders, records it: a `coordinator` with its open requests only. */
function withoutShipping(): PreparedFrame {
  const frame = loadFrame("plant");
  const state = structuredClone(frame.state);
  state["coordinator"] = { $kind: "coordinator", label: "coordinator", requests: [] };
  return { ...frame, state };
}

describe("the model's yard and orders", () => {
  it("reads the yard in its order, with each truck's wait, and the open orders with their lateness", () => {
    const shipping = mapOf(loadFrame("plant-yard")).shipping!;
    // both trucks are past their order's appointment (1801 and 2400), which is no lateness: only order-2's truck is late,
    // its deadline (2401) being past; order-3's deadline is 3000
    expect(shipping.yard).toEqual([
      { order: "order-2", arrival: 1401, waited: 1079, late: true },
      { order: "order-3", arrival: 1500, waited: 980, late: false },
    ]);
    expect(shipping.orders.map((o) => [o.id, o.state, o.late])).toEqual([
      ["order-1", "at_dock", true],
      ["order-2", "in_yard", true],
      ["order-3", "in_yard", false],
    ]);
    expect(shipping.orders[0]).toEqual({
      id: "order-1",
      state: "at_dock",
      appointment: 1800,
      deadline: 2400,
      release: 600,
      quantity: 5,
      staged: 5,
      loaded: 4,
      area: "area-0.0",
      dock: "dock-D0",
      areaFreed: true,
      truckArrival: 2300,
      truck: "truck-order-1",
      late: true,
    });
    expect([shipping.completed, shipping.completedLate]).toEqual([0, 0]);
  });

  it("is late only past the deadline, and reads what is recorded of a partial record", () => {
    const state = {
      c: { $kind: "plant_coordinator", orders: { "order-10": { deadline: 100 }, "order-9": { deadline: 100, area: "" } } },
    };
    expect(shippingOf(state, 100)!.orders.map((o) => [o.id, o.late, o.area, o.quantity, o.staged])).toEqual([
      ["order-9", false, null, null, 0],
      ["order-10", false, null, null, 0],
    ]);
    expect(shippingOf(state, 100.5)!.orders.every((o) => o.late)).toBe(true);
    expect(shippingOf(state, 100)).toMatchObject({ yard: [], completed: null, completedLate: null });
  });

  it("calls a waiting truck late only for an order recorded past its deadline, whatever its appointment", () => {
    const state = {
      c: {
        $kind: "plant_coordinator",
        yard: [{ order: "order-1", arrival: 10 }, { order: "order-2", arrival: 10 }, { order: "order-3", arrival: 10 }, { order: "order-9", arrival: 10 }],
        orders: {
          "order-1": { appointment: 10, deadline: 500 },
          "order-2": { appointment: 10, deadline: 50 },
          "order-3": { appointment: 10 },
        },
      },
    };
    // at 100 s every truck is past its appointment; only order-2's deadline has passed (order-3 records none, order-9 is
    // not an open order)
    expect(shippingOf(state, 100)!.yard.map((t) => [t.order, t.late])).toEqual([
      ["order-1", false],
      ["order-2", true],
      ["order-3", false],
      ["order-9", false],
    ]);
  });

  it("reads a time that is not finite as 0, as the vehicles' waits do: no wait or lateness from NaN", () => {
    const state = {
      c: { $kind: "plant_coordinator", yard: [{ order: "order-2", arrival: 1401 }], orders: { "order-2": { deadline: 100 } } },
    };
    for (const time of [Number.NaN, Number.POSITIVE_INFINITY]) {
      const shipping = shippingOf(state, time)!;
      expect(shipping.yard).toEqual([{ order: "order-2", arrival: 1401, waited: 0, late: false }]);
      expect(shipping.orders[0]!.late).toBe(false);
    }
    const frame = loadFrame("plant-yard");
    const panel = overview(mapOf({ ...frame, time: Number.NaN }), none);
    expect(panel.shipping!.yard.lines.map((l) => l.text).join(" ")).not.toContain("NaN");
  });

  it("names the order at a dock, the orders of its areas and the order an area holds", () => {
    const map = mapOf(loadFrame("plant-yard"));
    expect(orderAtDock(map, "dock-D0")!.id).toBe("order-1");
    expect(ordersOfDock(map, "dock-D0").map((o) => o.id)).toEqual(["order-1", "order-2", "order-3"]);
    expect(orderOfArea(map, "area-0.0")!.id).toBe("order-3");
    expect(orderOfArea(map, "area-0.1")!.id).toBe("order-2");
    expect(orderAtDock(map, "area-0.0")).toBeNull();
  });

  it("is null for a recording without a yard and orders, and for a model without a plant", () => {
    expect(mapOf(withoutShipping()).shipping).toBeNull();
    expect(mapOf(loadFrame("corridor-wait")).shipping).toBeNull();
    expect(mapOf(loadFrozen()).shipping).toBeNull();
    expect(mapOf(loadFrame("components")).shipping).toBeNull();
    const map = mapOf(withoutShipping());
    expect([orderAtDock(map, "dock-D0"), orderOfArea(map, "area-0.0"), ordersOfDock(map, "dock-D0")]).toEqual([null, null, []]);
  });

  it("gives the plant at 1912 s an empty yard and three orders on time", () => {
    const shipping = mapOf(loadFrame("plant")).shipping!;
    expect(shipping.yard).toEqual([]);
    expect(shipping.orders.map((o) => [o.id, o.state, o.late])).toEqual([
      ["order-1", "at_dock", false],
      ["order-2", "assigned", false],
      ["order-3", "released", false],
    ]);
  });
});

describe("the Overview's Yard and Orders", () => {
  it("lists the waiting trucks and the open orders of plant-yard", () => {
    const panel = overview(mapOf(loadFrame("plant-yard")), none);
    expect(panel.shipping!.yard).toEqual({
      text: "2 trucks waiting (1 late)",
      lines: [
        { id: "order-2", shown: null, text: "order-2 · waiting 1079 s · late" },
        { id: "order-3", shown: null, text: "order-3 · waiting 980 s" },
      ],
      hidden: 0,
    });
    expect(panel.shipping!.orders.text).toBe("3 open (2 late) · 0 completed");
    expect(panel.shipping!.orders.lines.map((l) => l.text)).toEqual([
      "order-1 · at the dock · appointment 1800 s · area-0.0 (freed), dock-D0 · staged 5 / 5 · loaded 4 / 5 · late",
      "order-2 · in the yard · appointment 1801 s · area-0.1, dock-D0 · staged 1 / 1 · loaded 0 / 1 · late",
      "order-3 · in the yard · appointment 2400 s · area-0.0, dock-D0 · staged 0 / 2 · loaded 0 / 2 · on time",
    ]);
  });

  it("gives a dock whose truck serves an order the order's progress, as the map's count and the dock's detail do", () => {
    const frame = loadFrame("plant-yard");
    const map = mapOf(frame);
    const line = overview(map, none, frame.state).facilities.find((l) => l.id === "dock-D0")!;
    // the map's count is `order-1 · 4 / 5`; the truck's bed (its capacity) is not the measure of a truck that serves an order
    expect(map.facilities.find((f) => f.id === "dock-D0")!.count).toBe("order-1 · 4 / 5");
    expect(line.text).toBe("dock-D0 · truck-order-1 · order-1 · loaded 4 / 5");
    expect(texts(describeEntity(map, frame.state, "dock-D0"))).toContain("Order at it: order-1 · staged 5 / 5 · loaded 4 / 5 · late");
    expect(line.text).not.toMatch(/\/ \d+ loaded/);
    // the quantity not recorded: the loaded count alone; no order for the truck: the bed's capacity, as before
    const state = structuredClone(frame.state);
    delete (state["coordinator"]!["orders"] as Record<string, Record<string, unknown>>)["order-1"]!["quantity"];
    expect(overview(mapOf({ ...frame, state }), none, state).facilities.find((l) => l.id === "dock-D0")!.text).toBe(
      "dock-D0 · truck-order-1 · order-1 · loaded 4",
    );
  });

  it("says that no truck waits, leaves out an unassigned order's area and counts completed orders", () => {
    const frame = loadFrame("plant");
    const state = structuredClone(frame.state);
    Object.assign(state["coordinator"]!, { completed: 4, completed_late: 1 });
    const panel = overview(mapOf({ ...frame, state }), none);
    expect(panel.shipping!.yard).toEqual({ text: "No truck waiting", lines: [], hidden: 0 });
    expect(panel.shipping!.orders.text).toBe("3 open · 4 completed (1 late)");
    expect(panel.shipping!.orders.lines[2]!.text).toBe("order-3 · released · appointment 3000 s · staged 0 / 6 · loaded 0 / 6 · on time");
  });

  it("caps both lists as the vehicle groups are capped", () => {
    const panel = overview(mapOf(loadFrame("plant-yard")), { ...none, cap: 1 });
    expect([panel.shipping!.yard.lines.length, panel.shipping!.yard.hidden]).toEqual([1, 1]);
    expect([panel.shipping!.orders.lines.map((l) => l.id), panel.shipping!.orders.hidden]).toEqual([["order-1"], 2]);
  });

  it("has no Yard and no Orders for a recording without them", () => {
    expect(overview(mapOf(withoutShipping()), none).shipping).toBeNull();
    expect(overview(mapOf(loadFrame("corridor-wait")), none).shipping).toBeNull();
    expect(overview(mapOf(loadFrozen()), none).shipping).toBeNull();
  });
});

describe("the order a truck at a dock serves", () => {
  it("is named in its dock's count with its progress, else the truck's label with the bed's fill", () => {
    const dock = (frame: PreparedFrame) => mapOf(frame).facilities.find((f) => f.id === "dock-D0")!;
    // order-1 has 4 of its 5 pallets loaded, as the Overview and the details say; the bed holds 4 of 33
    expect(dock(loadFrame("plant-yard")).count).toBe("order-1 · 4 / 5");
    expect(dock(withoutShipping()).count).toBe("truck-order-1 · 2 / 33");
    // without a recorded quantity, the loaded count alone
    const frame = loadFrame("plant-yard");
    const state = structuredClone(frame.state);
    delete (state["coordinator"]!["orders"] as Record<string, Record<string, unknown>>)["order-1"]!["quantity"];
    expect(dock({ ...frame, state }).count).toBe("order-1 · 4");
  });

  it("clips a long order or truck name in the dock's count as a label, keeping the numbers", () => {
    const frame = loadFrame("plant-yard");
    const state = structuredClone(frame.state);
    const orders = state["coordinator"]!["orders"] as Record<string, Record<string, unknown>>;
    const long = "order-" + "x".repeat(40);
    orders[long] = orders["order-1"]!;
    delete orders["order-1"];
    const count = mapOf({ ...frame, state }).facilities.find((f) => f.id === "dock-D0")!.count;
    expect(count).toBe(`${long.slice(0, 31)}… · 4 / 5`);
    const old = withoutShipping();
    const truck = structuredClone(old.state);
    truck["truck-order-1"]!["label"] = "T".repeat(40);
    expect(mapOf({ ...old, state: truck }).facilities.find((f) => f.id === "dock-D0")!.count).toBe(`${"T".repeat(31)}… · 2 / 33`);
  });

  it("is named in the truck's detail, with its progress; none when no order names the truck", () => {
    const frame = loadFrame("plant-yard");
    expect(texts(describeEntity(mapOf(frame), frame.state, "truck-order-1")).slice(0, 3)).toEqual([
      "truck-order-1 · truck at dock-D0",
      "Order: order-1 · staged 5 / 5 · loaded 4 / 5 · late",
      expect.stringMatching(/^Loaded 4 of 33: /),
    ]);
    const state = structuredClone(frame.state);
    (state["coordinator"]!["orders"] as Record<string, unknown>) = {};
    expect(texts(describeEntity(mapOf({ ...frame, state }), state, "truck-order-1"))[1]).toBe("Order: none");
    const old = withoutShipping();
    expect(texts(describeEntity(mapOf(old), old.state, "truck-order-1")).filter((t) => t.startsWith("Order"))).toEqual([]);
  });
});

describe("the click detail of a dock and a staging area", () => {
  const frame = loadFrame("plant-yard");
  const map = mapOf(frame);
  it("names the order at a dock and the orders of its areas, with refs to the areas", () => {
    const lines = describeEntity(map, frame.state, "dock-D0")!;
    expect(texts(lines)).toEqual([
      "dock-D0 · dock",
      expect.stringMatching(/^Bed /),
      "Truck truck-order-1: 4 of 33 loaded",
      expect.stringMatching(/^Inside: /),
      "Order at it: order-1 · staged 5 / 5 · loaded 4 / 5 · late",
      "Orders of its areas: order-1 (area-0.0, freed), order-2 (area-0.1), order-3 (area-0.0)",
      expect.stringMatching(/^Node /),
      expect.stringMatching(/^Vehicles at it: /),
    ]);
    expect(lines[5]!.refs).toEqual(["area-0.0", "area-0.1"]);
  });

  it("names the order a staging area holds, assigned to it and not freed", () => {
    expect(texts(describeEntity(map, frame.state, "area-0.0")).slice(0, 3)).toEqual([
      "area-0.0 · staging area",
      expect.stringMatching(/^Occupied /),
      "Order: order-3 · staged 0 / 2 · loaded 0 / 2 · on time",
    ]);
    expect(texts(describeEntity(map, frame.state, "area-0.1"))[2]).toBe("Order: order-2 · staged 1 / 1 · loaded 0 / 1 · late");
  });

  it("says none without an order, and adds no order line for a recording without orders", () => {
    const plant = loadFrame("plant");
    const state = structuredClone(plant.state);
    (state["coordinator"]!["orders"] as Record<string, unknown>) = {};
    const empty = { ...plant, state };
    expect(texts(describeEntity(mapOf(empty), state, "dock-D0"))).toContain("Order at it: none");
    expect(texts(describeEntity(mapOf(empty), state, "dock-D0"))).toContain("Orders of its areas: none");
    expect(texts(describeEntity(mapOf(empty), state, "area-0.0"))).toContain("Order: none");
    const old = withoutShipping();
    for (const id of ["dock-D0", "area-0.0", "area-0.1"])
      expect(texts(describeEntity(mapOf(old), old.state, id)).filter((t) => t.startsWith("Order"))).toEqual([]);
  });
});

/** The canvases the fitted yard is checked on, the narrowest at which its text must be whole last. */
const CANVASES = [
  [1200, 500],
  [900, 500],
  [1600, 400],
  [800, 800],
  [640, 360],
  [480, 360],
] as const;

/** The texts the scene places on a fixture's map, as `Scene` places them (see map-labels.test.ts). */
function placed(
  frame: PreparedFrame,
  view: { scale?: number; x?: number; y?: number; width?: number; height?: number; fittedAt?: PreparedFrame } = {},
) {
  const project = (f: PreparedFrame) => new Projector(f.initialState ?? f.state).project(f);
  const projection = project(frame);
  const map = projection.map!;
  const W = view.width ?? 1200,
    H = view.height ?? 500;
  // the camera of the fit, made at `fittedAt` when the view was fitted at another frame and then sought to this one
  const fit = fitCamera(view.fittedAt ? project(view.fittedAt) : projection, W, H)!;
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
  const texts = mapLabels({
    map,
    scale: camera.scale,
    detail,
    facilities,
    boxes,
    nodesById,
    selected: null,
    outlined: new Set(),
    nodes: map.nodes.filter(() => floorMarksAt(map, camera.scale)),
    measure: estimateWidth,
  });
  /** The canvas rectangle of a text and of its mark, as the estimator measures it. */
  const rect = (t: MapText): Box => {
    const w = estimateWidth(t.content, t.bold, 12),
      h = lineHeight(12),
      sx = camera.x + t.x * camera.scale,
      top = camera.y - t.y * camera.scale - t.anchorY * h;
    const left = t.mark ? camera.x + t.mark.x * camera.scale - 9 : sx - w / 2;
    return { left, right: sx + w / 2, top, bottom: top + h };
  };
  const footprints = facilities.map((f, i) => ({ id: f.id, box: screenBox(boxes[i]!, camera) }));
  return { map, camera, detail, texts: texts.filter((t) => onCanvas(t, camera, W, H)), rect, footprints };
}

describe("the yard on the map", () => {
  it("fitted, writes the count beyond the dock's closed end, clear of every text and footprint, with its mark", () => {
    const view = placed(loadFrame("plant-yard"));
    // the vehicles are 2 m long, so the fitted plant is drawn at true size, and the yard's text has its mark
    expect(view.detail).toBe("true");
    const yard = view.texts.find((t) => t.key === YARD_KEY)!;
    expect(yard).toMatchObject({ kind: "yard", content: "yard · 2 trucks · 1 late", bold: false });
    expect(yard.mark).toBeDefined();
    const dock = view.footprints.find((f) => f.id === "dock-D0")!.box;
    const box = view.rect(yard);
    // the dock's closed end is its right side: the text stands right of it, level with it
    expect(box.left).toBeGreaterThan(dock.right);
    expect(box.top).toBeLessThan(dock.bottom);
    expect(box.bottom).toBeGreaterThan(dock.top);
    for (const other of view.texts) if (other !== yard) expect(overlaps(box, view.rect(other)), other.key).toBe(false);
    for (const f of view.footprints) expect(overlaps(box, f.box), f.id).toBe(false);
  });

  it("fitted on canvases of any shape, keeps the whole count on the canvas, beyond the dock", () => {
    // the fit widens its margin on the yard's side: the count, `yard · 2 trucks · 1 late`, is kept room for by
    // the widest text, `yard · 99 trucks · 99 late`, which reaches about 235 px past the dock's end, where the margin
    // otherwise is 64
    for (const [width, height] of CANVASES) {
      const view = placed(loadFrame("plant-yard"), { width, height });
      const yard = view.texts.find((t) => t.key === YARD_KEY);
      expect(yard, `${width} x ${height}`).toBeDefined();
      const box = view.rect(yard!),
        dock = view.footprints.find((f) => f.id === "dock-D0")!.box;
      expect(box.left, `${width} x ${height}`).toBeGreaterThan(dock.right);
      expect(box.right, `${width} x ${height}`).toBeLessThanOrEqual(width - 8 + 1e-6);
      expect(box.left).toBeGreaterThanOrEqual(0);
    }
    // What is checked: the margin widened for the yard is capped at YARD_MARGIN_SHARE of the canvas, so on a narrow
    // canvas the map keeps its room. With the other margin at FIT_MARGIN_PX, the strips' span is more than 60 % of
    // the width left (the strips are about two thirds of the fitted bounds, which also hold the docks), for the short
    // text of `plant` (`yard · 0 trucks`) and the long one of `plant-yard` (`yard · 2 trucks · 1 late`).
    // Without the cap the margins would pass the canvas's width and the span would shrink to a pixel. At 640 px the
    // long text fits whole under the cap; at 200 and 234 px the cap binds and the text may be cut.
    for (const name of ["plant", "plant-yard"])
      for (const width of [200, 234, 640]) {
        const frame = loadFrame(name);
        const projection = new Projector(frame.initialState ?? frame.state).project(frame);
        const camera = fitCamera(projection, width, 500)!;
        const xs = projection.map!.strips.flatMap((s) => [s.a.x, s.b.x]);
        const left = camera.x + Math.min(...xs) * camera.scale,
          right = camera.x + Math.max(...xs) * camera.scale;
        const room = width - FIT_MARGIN_PX - YARD_MARGIN_SHARE * width;
        expect(right - left, `${name} ${width}`).toBeGreaterThan(0.6 * room);
        expect(left, `${name} ${width}`).toBeGreaterThan(0);
        expect(right, `${name} ${width}`).toBeLessThan(width);
      }
    // the same plant recorded without a yard has none: its fit keeps the margin of 64 px and a larger scale
    const project = (f: PreparedFrame) => new Projector(f.initialState ?? f.state).project(f);
    expect(fitCamera(project(loadFrame("plant")), 1200, 500)!.scale).toBeLessThan(
      fitCamera(project(withoutShipping()), 1200, 500)!.scale,
    );
  });

  it("fits by the estimate of the text, not by the host's fonts: the same camera whatever measures it", () => {
    // The scene measures its texts with the host's fonts; the fit must not, or the fitted scale and every fitted
    // image change with the fonts installed (a CI host against the container of the stored images). Two hosts whose
    // fonts are narrower and wider than the estimate get the camera of the estimate. A fit given a measure ignores it.
    const fit = fitCamera as (...args: unknown[]) => MapCamera | null;
    const narrow: Measure = (content, bold, size) => 0.8 * estimateWidth(content, bold, size),
      wide: Measure = (content, bold, size) => 1.25 * estimateWidth(content, bold, size);
    for (const name of ["plant", "plant-yard"]) {
      const frame = loadFrame(name);
      const projection = new Projector(frame.initialState ?? frame.state).project(frame);
      for (const [width, height] of CANVASES) {
        const estimated = fitCamera(projection, width, height);
        expect(fit(projection, width, height, () => false, narrow), `${name} ${width} x ${height}`).toEqual(estimated);
        expect(fit(projection, width, height, () => false, wide), `${name} ${width} x ${height}`).toEqual(estimated);
      }
    }
  });

  it("fitted at an empty yard, keeps a longer yard text whole after a seek", () => {
    // The automatic fit is made at the first frame, `yard · 0 trucks`; a seek then shows a longer text at the same
    // camera. The fit keeps room for the widest text (`yardReserve`), so the text is whole on every canvas of the
    // check above, and the widest one, `yard · 99 trucks · 99 late`, on those at least 487 px wide (half the canvas holds its 235 px of reach and the edge's 8).
    const at = (yard: readonly { arrival: number; order: string }[]): PreparedFrame => {
      const frame = loadFrame("plant-yard");
      const state = structuredClone(frame.state);
      state["coordinator"] = { ...state["coordinator"], yard };
      return { ...frame, state };
    };
    const empty = at([]),
      widest = at(Array.from({ length: 99 }, () => ({ arrival: 1401, order: "order-2" })));
    expect(placed(empty).texts.find((t) => t.key === YARD_KEY)!.content).toBe("yard · 0 trucks");
    for (const [frame, content, canvases] of [
      [loadFrame("plant-yard"), "yard · 2 trucks · 1 late", CANVASES],
      [widest, "yard · 99 trucks · 99 late", CANVASES.filter(([width]) => width >= 487)],
    ] as const)
      for (const [width, height] of canvases) {
        const view = placed(frame, { width, height, fittedAt: empty });
        const yard = view.texts.find((t) => t.key === YARD_KEY);
        expect(yard?.content, `${content} ${width} x ${height}`).toBe(content);
        const box = view.rect(yard!),
          dock = view.footprints.find((f) => f.id === "dock-D0")!.box;
        expect(box.left, `${content} ${width} x ${height}`).toBeGreaterThan(dock.right);
        expect(box.right, `${content} ${width} x ${height}`).toBeLessThanOrEqual(width - 8 + 1e-6);
      }
  });

  it("at true size, draws the truck mark left of the count", () => {
    const view = placed(loadFrame("plant-yard"), { scale: 30, x: 30, y: 0 });
    expect(view.detail).toBe("true");
    const yard = view.texts.find((t) => t.key === YARD_KEY)!;
    expect(yard.mark).toBeDefined();
    expect(yard.mark!.x).toBeLessThan(yard.x);
    expect(yard.mark!.y).toBeCloseTo(yard.y - (yard.anchorY === 0 ? 1 : -1) * (lineHeight(12) / 2) / 30, 9);
    const box = view.rect(yard);
    for (const other of view.texts) if (other !== yard) expect(overlaps(box, view.rect(other)), other.key).toBe(false);
    for (const f of view.footprints) expect(overlaps(box, f.box), f.id).toBe(false);
  });

  it("goes beyond the closed end of a dock that faces another way: above a dock turned upright", () => {
    const dock = mapOf(loadFrame("plant-yard")).facilities.find((f) => f.id === "dock-D0")!;
    const upright = { ...dock, rotation: Math.PI / 2 };
    // without its node the bracket is open at the start of its length: the closed end is at the top
    const [first] = yardCandidates([{ item: upright, box: footprintBox(upright, 10) }], new Map(), 10, 80, 14);
    const top = dock.y + dock.width / 2;
    expect(first).toMatchObject({ anchorY: 0 });
    expect((first as { x: number }).x).toBeCloseTo(dock.x * 10, 9);
    // the text's bottom is 6 px above the end
    expect((first as { y: number }).y + 14).toBeCloseTo(-top * 10 - 6, 9);
  });

  it("writes a zero for an empty yard, and nothing for a recording without a yard", () => {
    expect(placed(loadFrame("plant")).texts.find((t) => t.key === YARD_KEY)!.content).toBe("yard · 0 trucks");
    expect(placed(withoutShipping()).texts.some((t) => t.kind === "yard")).toBe(false);
    expect(placed(loadFrame("components")).texts.some((t) => t.kind === "yard")).toBe(false);
  });
});

describe("a late order on the map", () => {
  // plant-yard at 2480 s: order-1 (at dock-D0, deadline 2400) and order-2 (held by area-0.1, deadline 2401) are late,
  // order-3 (held by area-0.0, deadline 3000) is not; the trucks of order-2 and order-3 wait in the yard, with
  // appointments 1801 and 2400, which they are past at 2480 s whether or not their orders are late
  const COUNT = "\u0000count";
  /** The map's texts of a frame at `time`, placed at true size over the whole map (every count is placed). */
  function inputAt(projector: Projector, frame: PreparedFrame, time: number): MapLabelInput {
    const map = projector.project({ ...frame, time }).map!;
    const scale = 12,
      detail = detailAt(map, scale);
    const facilities = map.facilities.filter((f) => DRAWN.has(f.kind));
    const nodesById = new Map(map.nodes.map((n) => [n.id, n]));
    return {
      map,
      scale,
      detail,
      facilities,
      boxes: facilities.map((f) => facilityBox(f, map, nodesById, scale, detail)),
      nodesById,
      selected: null,
      outlined: new Set(),
      nodes: [],
      measure: estimateWidth,
    };
  }
  const textsAt = (frame: PreparedFrame, time: number = frame.time): MapText[] =>
    mapLabels(inputAt(new Projector(frame.initialState ?? frame.state), frame, time));
  const yardOf = (texts: readonly MapText[]): string[] => texts.filter((t) => t.key === YARD_KEY).map((t) => t.content);
  const colourOf = (texts: readonly MapText[], key: string): number | undefined => {
    const text = texts.find((t) => t.key === key);
    return text && textColour(text);
  };

  it("colours the count of a dock whose order is late and of a staging area holding a late order amber", () => {
    const texts = textsAt(loadFrame("plant-yard"));
    expect(colourOf(texts, "dock-D0" + COUNT)).toBe(PALETTE.waitingText);
    expect(colourOf(texts, "area-0.1" + COUNT)).toBe(PALETTE.waitingText);
    // area-0.0 holds order-3, on time (the late order-1 freed it); every other text keeps its colour
    expect(colourOf(texts, "area-0.0" + COUNT)).toBe(PALETTE.text);
    const amber = texts.filter((t) => textColour(t) === PALETTE.waitingText).map((t) => t.key);
    expect(amber.sort()).toEqual(["area-0.1" + COUNT, "dock-D0" + COUNT, YARD_KEY].sort());
    for (const t of texts) if (t.kind === "name") expect(textColour(t), t.key).toBe(PALETTE.text);
  });

  it("says how many trucks in the yard serve a late order, in amber, and nothing in amber before", () => {
    const frame = loadFrame("plant-yard");
    // order-2's deadline (2401) has passed and order-3's (3000) has not
    expect(yardOf(textsAt(frame))).toEqual(["yard · 2 trucks · 1 late"]);
    expect(colourOf(textsAt(frame), YARD_KEY)).toBe(PALETTE.waitingText);
    expect(yardOf(textsAt(frame, 3000.5))).toEqual(["yard · 2 trucks · 2 late"]);
    // at 2400.5 s both trucks are past their appointments (1801, 2400) and order-1 is late, but no truck in the yard
    // serves a late order: the yard's text is plain and in the text colour. So at 2000 s, when no deadline has passed
    for (const time of [2000, 2400.5]) {
      const early = textsAt(frame, time);
      expect(yardOf(early), String(time)).toEqual(["yard · 2 trucks"]);
      expect(colourOf(early, YARD_KEY)).toBe(PALETTE.text);
      expect(early.filter((t) => t.key !== YARD_KEY && t.kind !== "node" && t.kind !== "count" && textColour(t) !== PALETTE.text)).toEqual([]);
    }
    expect(textsAt(frame, 2000).filter((t) => textColour(t) !== PALETTE.text && t.kind !== "node")).toEqual([]);
  });

  it("colours nothing for orders on time, a frame without orders, or a model without a plant", () => {
    for (const frame of [loadFrame("plant"), withoutShipping(), loadFrame("components"), loadFrame("warehouse-sprites")])
      expect(textsAt(frame).filter((t) => textColour(t) === PALETTE.waitingText)).toEqual([]);
    expect(yardOf(textsAt(loadFrame("plant")))).toEqual(["yard · 0 trucks"]);
  });

  it("is picked up by the cached placement when an order turns late, at the same places", () => {
    const frame = loadFrame("plant-yard");
    const projector = new Projector(frame.initialState ?? frame.state),
      cache = new MapLabelCache();
    // between 2400.5 and 2401.5 s only order-2 (held by area-0.1, deadline 2401, its truck in the yard) turns late: its
    // count turns amber and the yard's text gains `· 1 late`, amber; every other text is the same
    const key = "area-0.1" + COUNT;
    const before = cache.place(inputAt(projector, frame, 2400.5));
    expect(colourOf(before, key)).toBe(PALETTE.text);
    expect(yardOf(before)).toEqual(["yard · 2 trucks"]);
    expect(colourOf(before, YARD_KEY)).toBe(PALETTE.text);
    const after = cache.place(inputAt(projector, frame, 2401.5));
    expect(colourOf(after, key)).toBe(PALETTE.waitingText);
    expect(yardOf(after)).toEqual(["yard · 2 trucks · 1 late"]);
    expect(colourOf(after, YARD_KEY)).toBe(PALETTE.waitingText);
    const strip = (list: readonly MapText[]) =>
      list.filter((t) => t.key !== YARD_KEY).map(({ late: _late, ...rest }) => rest);
    expect(strip(after)).toEqual(strip(before));
    expect(after).toEqual(mapLabels(inputAt(projector, frame, 2401.5)));
  });

  it("writes a node's id in its own colour", () => {
    const text = { key: "n", kind: "node", content: "n", x: 0, y: 0, anchorY: 0, bold: false, width: 1, height: 1, late: false } as const;
    expect(textColour(text)).toBe(PALETTE.nodeText);
    expect(textColour({ ...text, kind: "count" })).toBe(PALETTE.text);
    expect(textColour({ ...text, kind: "count", late: true })).toBe(PALETTE.waitingText);
  });
});
