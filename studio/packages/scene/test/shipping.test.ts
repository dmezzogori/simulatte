import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import { detailAt, type MapModel } from "../src/map/model";
import { describe as describeEntity, type DetailLine } from "../src/map/describe";
import { overview } from "../src/map/overview";
import { orderAtDock, orderOfArea, ordersOfDock, shippingOf } from "../src/map/shipping";
import { DRAWN, facilityBox } from "../src/draw/facility";
import { fitCamera } from "../src/draw/fit";
import { estimateWidth, lineHeight, overlaps, type Box } from "../src/draw/labels";
import { YARD_KEY, mapLabels, onCanvas, screenBox, yardCandidates, type MapText } from "../src/draw/map-labels";
import { footprintBox } from "../src/draw/holders";
import type { MapCamera } from "../src/draw/pick";
import { loadFrame, loadFrozen } from "./fixtures";

// The plant's yard and open orders (W100). `plant-yard` is SR-01's plant at 2480 s: orders 2 and 3 wait in the yard
// since 1401 and 1500, order 1's truck is at dock-D0 with 4 of its 5 pallets, orders 1 and 2 are past their deadlines
// (2400, 2401) and order 3 is not (3000), area-0.0 was freed by order 1 and holds order 3, area-0.1 holds order 2.

const mapOf = (frame: PreparedFrame): MapModel => new Projector(frame.initialState ?? frame.state).project(frame).map!;
const none = { filter: "", waitingOnly: false };
const texts = (lines: readonly DetailLine[] | null): string[] => (lines ?? []).map((l) => l.text);

/** The plant frame as a plant recorded before W100 records it: a `coordinator` with its open requests only. */
function beforeW100(): PreparedFrame {
  const frame = loadFrame("plant");
  const state = structuredClone(frame.state);
  state["coordinator"] = { $kind: "coordinator", label: "coordinator", requests: [] };
  return { ...frame, state };
}

describe("the model's yard and orders", () => {
  it("reads the yard in its order, with each truck's wait, and the open orders with their lateness", () => {
    const shipping = mapOf(loadFrame("plant-yard")).shipping!;
    expect(shipping.yard).toEqual([
      { order: "order-2", arrival: 1401, waited: 1079 },
      { order: "order-3", arrival: 1500, waited: 980 },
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

  it("reads a time that is not finite as 0, as the vehicles' waits do: no wait or lateness from NaN", () => {
    const state = {
      c: { $kind: "plant_coordinator", yard: [{ order: "order-2", arrival: 1401 }], orders: { "order-2": { deadline: 100 } } },
    };
    for (const time of [Number.NaN, Number.POSITIVE_INFINITY]) {
      const shipping = shippingOf(state, time)!;
      expect(shipping.yard).toEqual([{ order: "order-2", arrival: 1401, waited: 0 }]);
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

  it("is null for every recording made before W100, and for a model without a plant", () => {
    expect(mapOf(beforeW100()).shipping).toBeNull();
    expect(mapOf(loadFrame("corridor-wait")).shipping).toBeNull();
    expect(mapOf(loadFrozen()).shipping).toBeNull();
    expect(mapOf(loadFrame("components")).shipping).toBeNull();
    const map = mapOf(beforeW100());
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
      text: "2 trucks waiting",
      lines: [
        { id: "order-2", shown: null, text: "order-2 · waiting 1079 s" },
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
    expect(overview(mapOf(beforeW100()), none).shipping).toBeNull();
    expect(overview(mapOf(loadFrame("corridor-wait")), none).shipping).toBeNull();
    expect(overview(mapOf(loadFrozen()), none).shipping).toBeNull();
  });
});

describe("the order a truck at a dock serves", () => {
  it("is named in its dock's count with its progress, else the truck's label with the bed's fill", () => {
    const dock = (frame: PreparedFrame) => mapOf(frame).facilities.find((f) => f.id === "dock-D0")!;
    // order-1 has 4 of its 5 pallets loaded, as the Overview and the details say; the bed holds 4 of 33
    expect(dock(loadFrame("plant-yard")).count).toBe("order-1 · 4 / 5");
    expect(dock(beforeW100()).count).toBe("truck-order-1 · 2 / 33");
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
    const old = beforeW100();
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
    const old = beforeW100();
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
    const old = beforeW100();
    for (const id of ["dock-D0", "area-0.0", "area-0.1"])
      expect(texts(describeEntity(mapOf(old), old.state, id)).filter((t) => t.startsWith("Order"))).toEqual([]);
  });
});

/** The texts the scene places on a fixture's map, as `Scene` places them (see map-labels.test.ts). */
function placed(
  frame: PreparedFrame,
  view: { scale?: number; x?: number; y?: number; width?: number; height?: number } = {},
) {
  const projection = new Projector(frame.initialState ?? frame.state).project(frame);
  const map = projection.map!;
  const W = view.width ?? 1200,
    H = view.height ?? 500;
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
  const texts = mapLabels({
    map,
    scale: camera.scale,
    detail,
    facilities,
    boxes,
    nodesById,
    selected: null,
    outlined: new Set(),
    nodes: map.nodes.filter(() => detail === "true"),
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
  it("fitted, writes the count beyond the dock's closed end, clear of every text and footprint, without a mark", () => {
    const view = placed(loadFrame("plant-yard"));
    expect(view.detail).toBe("symbol");
    const yard = view.texts.find((t) => t.key === YARD_KEY)!;
    expect(yard).toMatchObject({ kind: "yard", content: "yard · 2 trucks", bold: false });
    expect(yard.mark).toBeUndefined();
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
    // the fit widens its margin on the yard's side: the count reaches about 160 px past the dock's end, the margin is 64
    for (const [width, height] of [
      [1200, 500],
      [900, 500],
      [1600, 400],
      [800, 800],
      [640, 360],
    ] as const) {
      const view = placed(loadFrame("plant-yard"), { width, height });
      const yard = view.texts.find((t) => t.key === YARD_KEY);
      expect(yard, `${width} x ${height}`).toBeDefined();
      const box = view.rect(yard!),
        dock = view.footprints.find((f) => f.id === "dock-D0")!.box;
      expect(box.left, `${width} x ${height}`).toBeGreaterThan(dock.right);
      expect(box.right, `${width} x ${height}`).toBeLessThanOrEqual(width - 8 + 1e-6);
      expect(box.left).toBeGreaterThanOrEqual(0);
    }
    // a narrow canvas: the widened margin is at most 0.3 of it, so the map keeps room inside (the text may be cut);
    // uncapped, the margins would pass the canvas's width and the floor would shrink to a pixel
    for (const width of [200, 234]) {
      const projection = new Projector(loadFrame("plant").state).project(loadFrame("plant"));
      const camera = fitCamera(projection, width, 500)!;
      const xs = projection.map!.strips.flatMap((s) => [s.a.x, s.b.x]);
      const left = camera.x + Math.min(...xs) * camera.scale,
        right = camera.x + Math.max(...xs) * camera.scale;
      expect(right - left, `${width}`).toBeGreaterThan(0.2 * width);
      expect(left, `${width}`).toBeGreaterThan(0);
      expect(right, `${width}`).toBeLessThan(width);
    }
    // the same plant recorded before W100 has no yard: its fit keeps the margin of 64 px and a larger scale
    const project = (f: PreparedFrame) => new Projector(f.initialState ?? f.state).project(f);
    expect(fitCamera(project(loadFrame("plant")), 1200, 500)!.scale).toBeLessThan(
      fitCamera(project(beforeW100()), 1200, 500)!.scale,
    );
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
    expect(placed(beforeW100()).texts.some((t) => t.kind === "yard")).toBe(false);
    expect(placed(loadFrame("components")).texts.some((t) => t.kind === "yard")).toBe(false);
  });
});
