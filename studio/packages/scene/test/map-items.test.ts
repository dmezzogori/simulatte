import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import { motionSpeed } from "../src/motion";
import { expandHolds, focusPoint, overlayFor, strongHolds } from "../src/map/overlay";
import { describe as describeEntity } from "../src/map/describe";
import { holderOf, nameOf, positionPoint, routeIndex, type MapModel, type Shown, type VehicleItem } from "../src/map/model";
import { onMap, pickMap } from "../src/draw/pick";
import { drawWaitLine } from "../src/draw/traffic";
import { vehicleFrame } from "../src/draw/vehicle";
import type { Graphics } from "pixi.js";
import { loadFrame, loadFrozen, withPassing } from "./fixtures";

const projectFrame = (frame: PreparedFrame) => new Projector(frame.initialState ?? frame.state).project(frame);
const mapOf = (name: string, frame: PreparedFrame = loadFrame(name)): MapModel => {
  const map = projectFrame(frame).map;
  if (!map) throw new Error(`${name} has no map`);
  return map;
};
const vehicle = (map: MapModel, id: string): VehicleItem => {
  const found = map.vehicles.find((v) => v.id === id);
  if (!found) throw new Error(`no vehicle ${id}`);
  return found;
};
const facility = (map: MapModel, id: string) => map.facilities.find((f) => f.id === id)!;
/** The frame without one entity, in the state and in the initial state. */
const without = (frame: PreparedFrame, id: string): PreparedFrame => {
  const drop = (state: PreparedFrame["state"]) => Object.fromEntries(Object.entries(state).filter(([key]) => key !== id));
  return { ...frame, state: drop(frame.state), initialState: frame.initialState ? drop(frame.initialState) : null };
};
const edit = (frame: PreparedFrame, id: string, fields: Record<string, unknown>): PreparedFrame => ({
  ...frame,
  state: { ...frame.state, [id]: { ...frame.state[id]!, ...fields } },
});

const HOLDS_AGV1 = ["C", "C~M1", "corridor:M1"];
const HOLDS_IDLE_AGV1 = ["E_N", "E~E_N"];

describe("corridor-wait", () => {
  it("carries the time of the frame", () => {
    expect(mapOf("corridor-wait").time).toBe(loadFrame("corridor-wait").time);
  });
  it("has buffers, missions on its vehicles and no order", () => {
    const map = mapOf("corridor-wait");
    expect(map).not.toHaveProperty("orders");
    expect(map.facilities.map((f) => [f.id, f.kind])).toEqual([
      ["East", "buffer"],
      ["East-In", "buffer"],
      ["Siding", "parking_area"],
      ["West", "buffer"],
      ["West-In", "buffer"],
    ]);
    expect(map.vehicles.map((v) => v.mission?.id)).toEqual(["mission-0", "mission-1", "mission-2"]);
  });
  const map = mapOf("corridor-wait");
  it("shows AGV-1 waiting for AGV-2", () => {
    const agv = vehicle(map, "AGV-1");
    expect(agv.shown).toBe("waiting");
    expect(agv.loaded).toBe(true);
    expect(agv.pallet).toBe("pallet-0");
    expect(agv.load).toEqual({});
    expect(agv.mission).toEqual({
      id: "mission-0",
      pallet: "pallet-0",
      origin: "West/0",
      destination: "East-In/0",
      state: "loaded_travel",
    });
    expect(agv.doing).toBe("waiting 6 s for AGV-2");
    expect(agv.line).toBe("AGV-1 · waiting 6 s for AGV-2");
    expect(agv.short).toBe("1");
    // loaded: the holder of the mission's destination
    expect(agv.goal).toBe("East-In");
    expect(agv.holds).toEqual(HOLDS_AGV1);
    expect(agv).toMatchObject({ x: 35, y: 0, heading: 0, fleet: "tuggers", fleetIndex: null });
    expect(agv.wait).toMatchObject({ node: "D", blockers: ["AGV-2"], resources: ["corridor:M2", "C~D", "D"] });
    expect(agv.route).toMatchObject({ destination: "E", reason: "travel" });
    expect(agv.battery).toBeCloseTo(900.05, 2);
    expect(agv.batteryCapacity).toBe(1000);
    expect(agv.speed).toBeNull();
  });
  it("shows AGV-2 moving along its arc", () => {
    const agv = vehicle(map, "AGV-2");
    expect(agv.shown).toBe("moving");
    expect(Math.abs(agv.x - 57.53)).toBeLessThan(0.01);
    expect(agv.y).toBe(0);
    expect(agv.speed).toBeCloseTo(1.5, 9);
    expect(agv.heading).toBeCloseTo(Math.PI, 9);
    expect(agv.doing).toBe("moving");
    expect(agv.line).toBe("AGV-2 · to West-In");
  });
  it("shows AGV-3 picking up at its origin", () => {
    const agv = vehicle(map, "AGV-3");
    expect(agv.shown).toBe("working");
    expect(agv.doing).toBe("picking up");
    expect(agv.route).toBeNull();
    expect(agv.heading).toBeCloseTo(-2.356194490192345, 12);
    // before the pick-up: the holder of the mission's origin
    expect(agv.goal).toBe("West");
    expect(agv).toMatchObject({ pallet: null, loaded: false });
    expect(agv.line).toBe("AGV-3 · picking up");
  });
  it("sizes vehicles from the footprint of their placement", () => {
    expect(vehicle(map, "AGV-1")).toMatchObject({ length: 1.2, width: 0.6 });
  });
  it("draws one wait line, from AGV-1 to AGV-2", () => {
    const agv2 = vehicle(map, "AGV-2");
    expect(map.waitLines).toEqual([{ agv: "AGV-1", blocker: "AGV-2", from: { x: 35, y: 0 }, to: { x: agv2.x, y: agv2.y } }]);
  });
  it("summarizes the traffic", () => {
    expect(map.traffic).toMatchObject({ waiting: 1, waits: 2, stuckWaits: 0, deadlocks: 0 });
    // whole seconds, the vehicles' own `waited` (6.457 s so far)
    expect(map.traffic.longestWait).toBe(6);
  });
  it("counts pallets and parking at the facilities", () => {
    expect(facility(map, "East")).toMatchObject({
      count: "50 / 50",
      fill: { occupied: 50, capacity: 50 },
      stock: { crate: 50 },
      kind: "buffer",
      nodes: ["E"],
    });
    expect(facility(map, "East-In")).toMatchObject({ count: "0 / 50", fill: { occupied: 0, capacity: 50 }, stock: {} });
    expect(facility(map, "Siding")).toMatchObject({ count: "0 / 3", fill: null, stock: null, kind: "parking_area", nodes: ["S"] });
    expect(facility(map, "East")).toMatchObject({ x: 96.5, y: 0, width: 1, depth: 1, rotation: 0 });
    expect(facility(map, "West-In")).toMatchObject({ x: -7.5, y: 0, nodes: ["W"] });
  });
  it("gives a lone vehicle no fan-out", () => {
    for (const agv of map.vehicles) expect(agv.offset).toEqual({ x: 0, y: 0 });
  });
});

describe("the eight vehicle states and the names of older recordings", () => {
  const frame = loadFrame("bare-layout");
  it.each<[string, Shown, string]>([
    ["SERVICE", "working", "in service"],
    ["OPERATIONAL_WAIT", "resting", "waiting for service"],
    ["CHARGING_WAIT", "resting", "waiting to charge"],
    ["TRAFFIC_WAIT", "resting", "stopped"],
    ["UNLOADED_TRAVEL", "resting", "stopped"],
    ["LOADED_TRAVEL", "resting", "stopped"],
    ["CHARGING", "charging", "charging"],
    ["WAITING_LOAD", "working", "loading"],
    ["WAITING_UNLOAD", "working", "unloading"],
    ["TRAVELING_EMPTY", "resting", "stopped"],
  ])("shows AGV-3 at rest in %s as %s, doing %s", (state, shown, doing) => {
    const map = mapOf("bare-layout", edit(frame, "AGV-3", { state, route: null, mission: null }));
    expect(vehicle(map, "AGV-3")).toMatchObject({ shown, doing, state });
  });
});

describe("sprites", () => {
  const map = mapOf("sprites");
  it.each<[string, Shown, string]>([
    ["A1", "stranded", "stranded"],
    ["A2", "waiting", "waiting 5 s for A3"],
    ["A3", "moving", "moving"],
    ["A4", "working", "in service"],
    ["H3", "working", "in service"],
    ["A5", "idle", "idle"],
    ["A6", "charging", "charging"],
    ["A7", "resting", "stopped"],
    ["A8", "unknown", "rebooting"],
  ])("shows %s as %s, doing %s", (id, shown, doing) => {
    expect(vehicle(map, id)).toMatchObject({ shown, doing });
  });
  it("takes the heading from the arc, else the record, else 0", () => {
    expect(vehicle(map, "A3").heading).toBe(0);
    expect(vehicle(map, "A5").heading).toBe(0);
    expect(vehicle(map, "A6").heading).toBeCloseTo(Math.PI / 2, 12);
    expect(vehicle(map, "H3").heading).toBeCloseTo(Math.PI, 12);
  });
  it("does not count a stranded vehicle as waiting", () => {
    expect(map.traffic.waiting).toBe(1);
    expect(map.waitLines.map((l) => l.agv)).toEqual(["A2"]);
  });
  it("draws no wait line for a vehicle that is not shown as waiting", () => {
    expect(vehicle(map, "A1").wait).not.toBeNull();
    expect(map.waitLines.some((l) => l.agv === "A1")).toBe(false);
    expect(overlayFor(map, "A1")!.waitLine).toBeNull();
  });
  it("shows a resting vehicle with a route as heading for its goal", () => {
    expect(vehicle(map, "A7")).toMatchObject({ shown: "resting", goal: "n7", line: "A7 · to n7" });
  });
  it("keeps a stranded vehicle stranded in its line", () => {
    expect(vehicle(map, "A1").line).toBe("A1 · stranded");
  });
  it("gives a short label as it is, else the trailing digits of the id, else nothing", () => {
    expect(vehicle(map, "A1").short).toBe("A1");
    const frame = loadFrame("corridor-wait");
    const renamed = edit(edit(frame, "AGV-1", { label: "Forklift" }), "AGV-2", { label: "Forklift" });
    const named = { ...renamed, state: { ...renamed.state } };
    named.state["Tug"] = { ...frame.state["AGV-3"]!, label: "Forklift" };
    const items = mapOf("corridor-wait", { ...named, initialState: { ...(frame.initialState ?? frame.state), Tug: named.state["Tug"]! } });
    expect(vehicle(items, "AGV-1").short).toBe("1");
    expect(vehicle(items, "Tug").short).toBe("");
  });
  it("falls back to the id for an empty label and to unknown for a missing state", () => {
    const frame = edit(edit(loadFrame("corridor-wait"), "AGV-3", { label: "" }), "AGV-2", { state: undefined, motion: null });
    const map = mapOf("corridor-wait", frame);
    expect(vehicle(map, "AGV-3").label).toBe("AGV-3");
    expect(vehicle(map, "AGV-2")).toMatchObject({ shown: "unknown", doing: "unknown", state: "" });
  });
  it("keeps the recorded state of an unknown one", () => {
    expect(vehicle(map, "A8").state).toBe("REBOOTING");
  });
  it("spreads the vehicles on one node", () => {
    const offsets = ["P1", "P2", "P3"].map((id) => vehicle(map, id).offset);
    expect(offsets.map((o) => o.x)).toEqual([-24, 0, 24]);
    expect(new Set(offsets.map((o) => o.x)).size).toBe(3);
  });
  it("spreads the charging stations on one node", () => {
    expect(facility(map, "Charger-A").offset).toEqual({ x: -19, y: 0 });
    expect(facility(map, "Charger-B").offset).toEqual({ x: 19, y: 0 });
    expect(facility(map, "Charger-A")).toMatchObject({ count: "1 / 2", nodes: ["n8"] });
    expect(facility(map, "Charger-B").count).toBe("0 / 1");
  });
  it("counts the pallets of a buffer and their SKUs", () => {
    expect(facility(map, "Store")).toMatchObject({
      kind: "buffer",
      count: "3 / 5",
      fill: { occupied: 3, capacity: 5 },
      stock: { bolts: 1, nuts: 1, washers: 1 },
      nodes: ["n9"],
    });
    expect(facility(map, "Dock")).toMatchObject({ count: "1 / 4", stock: { bolts: 1 } });
    expect(facility(map, "Lot")).toMatchObject({ count: "3 / 4" });
  });
  it("shows the vehicle carrying a pallet as loaded and heading for its destination's holder", () => {
    expect(vehicle(map, "A3")).toMatchObject({ loaded: true, pallet: "pallet-9", goal: "Dock", line: "A3 · to Dock" });
  });
  it("leaves the conveyor to the glyphs", () => {
    const projection = projectFrame(loadFrame("sprites"));
    expect(projection.glyphs.some((g) => g.id === "Belt")).toBe(true);
    const m = projection.map!;
    const listed = [...m.vehicles, ...m.facilities].map((item) => item.id);
    expect(listed).not.toContain("Belt");
    expect(JSON.stringify(m)).not.toContain("Belt");
  });
  it("keeps hostile labels unchanged", () => {
    const state = loadFrame("sprites").state;
    for (const id of ["H1", "H2", "H3"]) expect(vehicle(map, id).label).toBe(state[id]!["label"]);
    expect(vehicle(map, "H2").label.length).toBeGreaterThan(400);
    expect(vehicle(map, "H1").short).toBe("1");
  });
  it("gives each vehicle a fleet index only with two fleets", () => {
    expect(vehicle(map, "A1").fleetIndex).toBeNull();
    const two = mapOf("two-fleets");
    expect(vehicle(two, "AGV-1").fleetIndex).toBe(1);
    expect(vehicle(two, "AGV-3").fleetIndex).toBe(0);
  });
});

describe("rules the fixtures do not exercise", () => {
  const frame = loadFrame("corridor-wait");
  it("shows a vehicle with a wait and a motion as waiting", () => {
    const moving = frame.state["AGV-2"]!["motion"];
    const map = mapOf("corridor-wait", edit(frame, "AGV-1", { motion: moving }));
    expect(vehicle(map, "AGV-1").shown).toBe("waiting");
  });
  it("draws the wait line to the first blocker that is in the frame", () => {
    const wait = { ...(frame.state["AGV-1"]!["wait"] as object), blockers: ["ghost", "AGV-2"] };
    const map = mapOf("corridor-wait", edit(frame, "AGV-1", { wait }));
    expect(map.waitLines.map((l) => [l.agv, l.blocker])).toEqual([["AGV-1", "AGV-2"]]);
    expect(vehicle(map, "AGV-1").doing).toBe("waiting 6 s for ghost");
  });
  it("takes the heading of a moving vehicle from its arc, not from the record", () => {
    const map = mapOf("corridor-wait", edit(frame, "AGV-2", { heading: 1 }));
    expect(vehicle(map, "AGV-2").heading).toBeCloseTo(Math.PI, 9);
  });
  it("has an empty load for a null record", () => {
    expect(vehicle(mapOf("sprites"), "A5")).toMatchObject({ load: {}, loaded: false });
  });
  it("names the goal by the label of the facility, not its id", () => {
    const facilityLabelled: PreparedFrame = {
      ...frame,
      state: {
        ...frame.state,
        East: { ...frame.state["East"]!, label: "East source" },
        "East-In": { ...frame.state["East-In"]!, label: "East dock" },
      },
    };
    // by its mission: the holder of its destination; without one, by its route: the first facility bound to its node
    expect(vehicle(mapOf("corridor-wait", facilityLabelled), "AGV-1").goal).toBe("East dock");
    expect(vehicle(mapOf("corridor-wait", edit(facilityLabelled, "AGV-1", { mission: null })), "AGV-1").goal).toBe(
      "East source",
    );
  });
  it("holds what is reserved through the forward list of a segment, each id once", () => {
    const idle = mapOf("corridor-idle");
    expect(vehicle(idle, "AGV-1").holds).toEqual(HOLDS_IDLE_AGV1);
    const twice = edit(loadFrame("corridor-wait"), "C", { reserved_by: ["AGV-1", "AGV-1"] });
    expect(vehicle(mapOf("corridor-wait", twice), "AGV-1").holds).toEqual(HOLDS_AGV1);
  });
  it("treats a non-finite time as 0 and never shows negative seconds", () => {
    const nan = mapOf("corridor-wait", { ...frame, time: Number.NaN });
    expect(nan.traffic.longestWait).toBe(0);
    expect(vehicle(nan, "AGV-1").doing).toBe("waiting 0 s for AGV-2");
    const early = mapOf("corridor-wait", { ...frame, time: 100 });
    expect(early.traffic.longestWait).toBe(0);
    expect(vehicle(early, "AGV-1").doing).toBe("waiting 0 s for AGV-2");
  });
});

describe("missions that are over", () => {
  const frame = loadFrame("corridor-wait");
  it.each(["concluded", "revoked"])("draw no flow when %s", (state) => {
    const mission = { ...(frame.state["AGV-1"]!["mission"] as object), state };
    const map = mapOf("corridor-wait", edit(frame, "AGV-1", { mission }));
    expect(overlayFor(map, "AGV-1")!.flow).toBeNull();
    // a mission that is over gives no goal: the route rule applies
    expect(vehicle(map, "AGV-1").goal).toBe("East");
  });
});

describe("bare-layout", () => {
  const map = mapOf("bare-layout");
  it("shows the state and motion of every vehicle", () => {
    expect(map.vehicles.map((v) => [v.id, v.shown, v.wait, v.route])).toEqual([
      ["AGV-1", "resting", null, null],
      ["AGV-2", "moving", null, null],
      ["AGV-3", "working", null, null],
    ]);
    expect(vehicle(map, "AGV-1")).toMatchObject({ goal: "East-In", line: "AGV-1 · to East-In", length: 1, width: 1 });
  });
  it("leaves the capacity and the totals unknown", () => {
    expect(facility(map, "Siding").count).toBe("");
    expect(map.traffic).toEqual({ waiting: 0, longestWait: 0, waits: null, stuckWaits: null, deadlocks: null });
    expect(vehicle(map, "AGV-1").batteryCapacity).toBeNull();
  });
});

describe("items that are not in the frame", () => {
  it("draws no wait line for a blocker that is gone, and still names it", () => {
    const map = mapOf("corridor-wait", without(loadFrame("corridor-wait"), "AGV-2"));
    expect(map.waitLines).toEqual([]);
    expect(vehicle(map, "AGV-1").doing).toBe("waiting 6 s for AGV-2");
    expect(map.traffic.waiting).toBe(1);
  });
  it("skips a route node the layout does not know", () => {
    const frame = loadFrame("corridor-wait");
    const route = { ...(frame.state["AGV-1"]!["route"] as object), nodes: ["W", "nowhere", "J1", "M1", "C", "D", "E"] };
    const map = mapOf("corridor-wait", edit(frame, "AGV-1", { route }));
    const overlay = overlayFor(map, "AGV-1")!;
    const nodeAt = (id: string) => map.nodes.find((n) => n.id === id)!;
    expect(overlay.route[0]).toEqual({ x: 35, y: 0 });
    expect(overlay.route.at(-1)).toEqual({ x: nodeAt("E").x, y: nodeAt("E").y });
    expect(overlay.route.every((p) => Number.isFinite(p.x) && Number.isFinite(p.y))).toBe(true);
  });
  it("shows the node id as the goal when no facility is bound to it", () => {
    const frame = loadFrame("corridor-wait");
    const route = { ...(frame.state["AGV-1"]!["route"] as object), destination: "M1" };
    expect(vehicle(mapOf("corridor-wait", edit(frame, "AGV-1", { route, mission: null })), "AGV-1").goal).toBe("M1");
  });
  it("names the holder of a mission's position by its id when it is not in the frame", () => {
    const frame = without(loadFrame("corridor-wait"), "East-In");
    const map = mapOf("corridor-wait", frame);
    expect(vehicle(map, "AGV-1").goal).toBe("East-In");
    // an end on neither a position nor a holder of the map: no flow
    expect(overlayFor(map, "AGV-1")!.flow).toBeNull();
  });
});

describe("overlayFor on corridor-wait", () => {
  const map = mapOf("corridor-wait");
  const at = (id: string) => map.facilities.find((f) => f.id === id)!;
  it("describes the selected vehicle", () => {
    const overlay = overlayFor(map, "AGV-1")!;
    expect(overlay.route[0]).toEqual({ x: 35, y: 0 });
    const e = map.nodes.find((n) => n.id === "E")!;
    expect(overlay.route.at(-1)).toEqual({ x: e.x, y: e.y });
    expect(overlay.route.length).toBeGreaterThan(2);
    expect(overlay.holds).toEqual(vehicle(map, "AGV-1").holds);
    expect(overlay.holds).toEqual(HOLDS_AGV1);
    expect(overlay.waitLine).toEqual(map.waitLines[0]);
    // from its origin West/0 to its destination East-In/0: the centres of the two buffers
    expect(overlay.flow).toEqual([{ x: at("West").x, y: at("West").y }, { x: at("East-In").x, y: at("East-In").y }]);
  });
  it("starts the route of a moving vehicle at the vehicle, on the arc under way", () => {
    const agv2 = vehicle(map, "AGV-2");
    const overlay = overlayFor(map, "AGV-2")!;
    const d = map.nodes.find((n) => n.id === "D")!;
    expect(overlay.route[0]).toEqual({ x: agv2.x, y: agv2.y });
    expect(overlay.route[1]).toEqual({ x: d.x, y: d.y });
    expect(overlay.waitLine).toBeNull();
  });
  it("draws the flow of every vehicle with a mission under way, picked up or not", () => {
    expect(overlayFor(map, "AGV-2")!.flow).toEqual([{ x: at("East").x, y: at("East").y }, { x: at("West-In").x, y: at("West-In").y }]);
    expect(overlayFor(map, "AGV-3")!.flow).toEqual([{ x: at("West").x, y: at("West").y }, { x: at("East-In").x, y: at("East-In").y }]);
  });
  it("falls back to the holder's centre for a position that is not one of a buffer of the map", () => {
    const frame = loadFrame("corridor-wait");
    const mission = { ...(frame.state["AGV-1"]!["mission"] as object), origin: "West/x", destination: "Siding/0" };
    const flow = overlayFor(mapOf("corridor-wait", edit(frame, "AGV-1", { mission })), "AGV-1")!.flow;
    expect(flow).toEqual([{ x: at("West").x, y: at("West").y }, { x: at("Siding").x, y: at("Siding").y }]);
  });
  it("relates a facility to the vehicles bound for it", () => {
    // the vehicles bound for its node, and those whose mission starts or ends at one of its positions
    expect(overlayFor(map, "East")!.related).toEqual(["AGV-1", "AGV-2"]);
    expect(overlayFor(map, "West")!.related).toEqual(["AGV-1", "AGV-2", "AGV-3"]);
    expect(overlayFor(map, "Siding")!.related).toEqual([]);
  });
  it("selects nothing for null, an unknown id or a server", () => {
    expect(overlayFor(map, null)).toBeNull();
    expect(overlayFor(map, "nobody")).toBeNull();
    expect(overlayFor(map, "mission-0")).toBeNull();
    expect(overlayFor(map, "coordinator-0")).toBeNull();
    expect(overlayFor(mapOf("sprites"), "Belt")).toBeNull();
    expect(overlayFor(mapOf("corridor-wait"), "C")).toBeNull();
  });
});

describe("expandHolds", () => {
  const map = mapOf("corridor-wait");
  it("replaces a zone by its members and keeps nodes and segments", () => {
    expect([...expandHolds(map, HOLDS_AGV1)].sort()).toEqual(["C", "C~M1", "J1~M1", "M1"]);
  });
  it("keeps an id that is neither a zone nor on the floor, and expands nothing for none", () => {
    expect([...expandHolds(map, ["nowhere"])]).toEqual(["nowhere"]);
    expect(expandHolds(map, []).size).toBe(0);
  });
  it("reads no inherited property as a zone, and keeps a zone named __proto__", () => {
    expect([...expandHolds(map, ["constructor", "toString"])]).toEqual(["constructor", "toString"]);
    const frame = loadFrame("corridor-wait");
    const odd = {
      ...frame,
      state: { ...frame.state, ["__proto__"]: { $kind: "zone", members: ["M1"], reserved_by: [] } },
    };
    const model = mapOf("corridor-wait", odd);
    expect(Object.hasOwn(model.zones, "__proto__")).toBe(true);
    expect([...expandHolds(model, ["__proto__"])]).toEqual(["M1"]);
  });
});

describe("focusPoint", () => {
  const map = mapOf("corridor-wait");
  const at = (id: string) => {
    const item = map.vehicles.find((v) => v.id === id) ?? map.facilities.find((f) => f.id === id)!;
    return { x: item.x, y: item.y };
  };
  it("centres a vehicle or a facility on its position", () => {
    expect(focusPoint(map, "AGV-2")).toEqual(at("AGV-2"));
    expect(focusPoint(map, "East")).toEqual(at("East"));
  });
  it("has no point for another id", () => {
    expect(focusPoint(map, "mission-0")).toBeNull();
    expect(focusPoint(map, "coordinator-0")).toBeNull();
    expect(focusPoint(map, "C")).toBeNull();
    expect(focusPoint(map, "nobody")).toBeNull();
  });
});

describe("the route ahead", () => {
  const frame = loadFrame("corridor-wait");
  it("starts at the node the vehicle stands on, found by id", () => {
    const route = overlayFor(mapOf("corridor-wait"), "AGV-1")!.route;
    const map = mapOf("corridor-wait");
    const ids = ["D", "M2", "J2", "E_S", "E"];
    expect(route).toEqual([{ x: 35, y: 0 }, ...ids.map((id) => ({ x: map.nodes.find((n) => n.id === id)!.x, y: map.nodes.find((n) => n.id === id)!.y }))]);
  });
  it("is empty for a vehicle on a node that is not in its route", () => {
    const map = mapOf("corridor-wait", edit(frame, "AGV-1", { node: "S" }));
    expect(overlayFor(map, "AGV-1")!.route).toEqual([]);
  });
  it("is empty for a vehicle at the end of its route", () => {
    const map = mapOf("corridor-wait", edit(frame, "AGV-1", { node: "E" }));
    expect(overlayFor(map, "AGV-1")!.route).toEqual([]);
  });
});

describe("a crowd", () => {
  it("gives 100 vehicles on one node 100 distinct offsets, in natural order", () => {
    const frame = loadFrame("corridor-idle");
    const state = { ...frame.state };
    const initial = { ...(frame.initialState ?? frame.state) };
    for (const id of Object.keys(state)) if (state[id]!["$kind"] === "agv") delete state[id];
    for (const id of Object.keys(initial)) if (initial[id]!["$kind"] === "agv") delete initial[id];
    for (let i = 1; i <= 100; i++) {
      const agv = { $kind: "agv", node: "C", state: "IDLE", label: `V${i}`, fleet: "f", load: null, motion: null };
      state[`AGV-${i}`] = agv;
      initial[`AGV-${i}`] = agv;
    }
    const map = mapOf("corridor-idle", { ...frame, state, initialState: initial });
    expect(map.vehicles).toHaveLength(100);
    expect(map.vehicles.slice(0, 3).map((v) => v.id)).toEqual(["AGV-1", "AGV-2", "AGV-3"]);
    expect(new Set(map.vehicles.map((v) => v.offset.x)).size).toBe(100);
    const xs = map.vehicles.map((v) => v.offset.x);
    expect(xs[0]).toBe(-49.5 * 24);
    expect(xs[99]).toBe(49.5 * 24);
  });
});

describe("motionSpeed", () => {
  const piecewise = {
    t_start: 10,
    t_end: 20,
    description: { curve: "piecewise", distance: 14, v0: 2, phases: [[4, 0], [6, -1 / 3]] },
  };
  it("integrates the phases up to the time", () => {
    expect(motionSpeed(piecewise, 10)).toBe(2);
    expect(motionSpeed(piecewise, 13)).toBe(2);
    expect(motionSpeed(piecewise, 16)).toBeCloseTo(4 / 3, 12);
    expect(motionSpeed(piecewise, 20)).toBeCloseTo(0, 12);
    expect(motionSpeed(piecewise, 25)).toBeCloseTo(0, 12);
  });
  it("divides the distance by the duration for a constant or linear curve", () => {
    for (const curve of ["constant", "linear"])
      expect(motionSpeed({ t_start: 0, t_end: 4, description: { curve, distance: 10 } }, 1)).toBe(2.5);
    expect(motionSpeed({ t_start: 0, t_end: 4, description: { curve: "linear" } }, 1)).toBeNull();
  });
  it("follows a trapezoidal profile: zero at the start and the end, the peak in cruise", () => {
    // 2 m/s peak at 1 m/s^2 up and down over 10 m: 2 s up, 3 s cruise, 2 s down.
    const motion = { t_start: 0, t_end: 7, description: { curve: "trapezoidal", distance: 10, v_max: 2, accel: 1, decel: 1 } };
    expect(motionSpeed(motion, 0)).toBe(0);
    expect(motionSpeed(motion, 1)).toBeCloseTo(1, 12);
    expect(motionSpeed(motion, 3.5)).toBe(2);
    expect(motionSpeed(motion, 6)).toBeCloseTo(1, 12);
    expect(motionSpeed(motion, 7)).toBeCloseTo(0, 12);
    expect(motionSpeed({ ...motion, t_end: 8 }, 3)).toBeNull();
  });
  it("is null for keyframes", () => {
    const keyframes = { t_start: 0, t_end: 2, description: { curve: "keyframes", accuracy: 0, keyframes: [[0, 0], [2, 1]] } };
    expect(motionSpeed(keyframes, 1)).toBeNull();
  });
  it("is null wherever the progress is approximate or cannot be evaluated", () => {
    const bad = { ...piecewise, description: { ...piecewise.description, phases: [[4, 0]] } };
    expect(motionSpeed(bad, 12)).toBeNull();
    expect(motionSpeed({ t_start: 5, t_end: 1, description: { curve: "linear", distance: 3 } }, 2)).toBeNull();
    expect(motionSpeed({ t_start: 0, t_end: 4, description: { curve: "linear", distance: 3, approximate: true } }, 2)).toBeNull();
    expect(motionSpeed({ t_start: 0, t_end: 4, description: { curve: "wavy" } }, 2)).toBeNull();
    expect(motionSpeed({ t_start: 0, t_end: 4, description: { curve: "linear", distance: 3 } }, NaN)).toBeNull();
    expect(motionSpeed(null, 1)).toBeNull();
  });
});

describe("one source for names, waits, route positions and stock", () => {
  const frame = loadFrame("corridor-wait");
  const relabelled = edit(edit(frame, "East", { label: "East dock" }), "AGV-2", { label: "Tugger two" });
  it("names a vehicle or a facility by its label, anything else by its id", () => {
    const map = mapOf("corridor-wait", relabelled);
    expect(nameOf(map, "AGV-2")).toBe("Tugger two");
    expect(nameOf(map, "East")).toBe("East dock");
    expect(nameOf(map, "AGV-1")).toBe("AGV-1");
    expect(nameOf(map, "mission-0")).toBe("mission-0");
    expect(nameOf(map, "constructor")).toBe("constructor");
  });
  it("names the blocker of a wait by its label", () => {
    const agv = vehicle(mapOf("corridor-wait", relabelled), "AGV-1");
    expect(agv.doing).toBe("waiting 6 s for Tugger two");
    expect(agv.line).toBe("AGV-1 · waiting 6 s for Tugger two");
    expect(agv.wait!.blockers).toEqual(["AGV-2"]);
  });
  it("computes the whole seconds of a wait once, and the longest wait from them", () => {
    const map = mapOf("corridor-wait");
    expect(vehicle(map, "AGV-1").waited).toBe(6);
    expect(vehicle(map, "AGV-2").waited).toBeNull();
    expect(map.traffic.longestWait).toBe(6);
    expect(mapOf("corridor-wait", { ...frame, time: 100 }).traffic.longestWait).toBe(0);
  });
  it("leaves a wait without since unknown: no seconds, and no invented since", () => {
    const { since: _since, ...rest } = frame.state["AGV-1"]!["wait"] as Record<string, unknown>;
    const map = mapOf("corridor-wait", edit(frame, "AGV-1", { wait: rest }));
    const agv = vehicle(map, "AGV-1");
    expect(agv.wait!.since).toBeNull();
    expect(agv.waited).toBeNull();
    expect(agv.doing).toBe("waiting for AGV-2");
    expect(map.traffic).toMatchObject({ waiting: 1, longestWait: 0 });
  });
  it("keeps SKUs named like members of Object.prototype", () => {
    const odd = JSON.parse('{"__proto__": 3, "constructor": 2, "crate": 1}') as Record<string, number>;
    const skus = JSON.parse('{"East/0": "__proto__", "East/1": "constructor", "East/2": "constructor", "East/3": "crate"}');
    const pallets = { "East/0": "p-0", "East/1": "p-1", "East/2": "p-2", "East/3": "p-3" };
    const map = mapOf("corridor-wait", edit(edit(frame, "AGV-1", { load: odd }), "East", { pallets, skus }));
    const load = vehicle(map, "AGV-1").load;
    expect(Object.keys(load).sort()).toEqual(["__proto__", "constructor", "crate"]);
    expect(load["constructor"]).toBe(2);
    const stock = facility(map, "East").stock!;
    expect(Object.keys(stock).sort()).toEqual(["__proto__", "constructor", "crate"]);
    expect(stock["constructor"]).toBe(2);
    expect(stock["__proto__"]).toBe(1);
    expect(facility(map, "East").count).toBe("4 / 50");
  });
  it("gives stock and a fill to a buffer that records a capacity, null to the others", () => {
    const map = mapOf("corridor-wait");
    expect(facility(map, "East").stock).toEqual({ crate: 50 });
    expect(facility(map, "Siding")).toMatchObject({ stock: null, fill: null });
    const unrecorded = facility(mapOf("corridor-wait", edit(frame, "East", { capacity: null })), "East");
    expect(unrecorded).toMatchObject({ stock: null, fill: null, count: "" });
  });
});

describe("routeIndex", () => {
  const at = (nodes: string[], node: string | null, arc: { from: string; to: string } | null) =>
    routeIndex({ route: { nodes, destination: nodes.at(-1)!, reason: "" }, node, arc });
  it("is the node the vehicle stands on, or the one it heads to", () => {
    expect(at(["A", "B", "C"], "B", null)).toBe(1);
    expect(at(["A", "B", "C"], "A", { from: "A", to: "B" })).toBe(1);
  });
  it("prefers the occurrence of a revisited node that follows the arc's from, else the first", () => {
    expect(at(["A", "B", "C", "B", "D"], "C", { from: "C", to: "B" })).toBe(3);
    expect(at(["A", "B", "C", "B", "D"], "X", { from: "X", to: "B" })).toBe(1);
    expect(at(["A", "B", "C", "B", "D"], "B", null)).toBe(1);
  });
  it("is -1 off the route or without one", () => {
    expect(at(["A", "B"], "Z", null)).toBe(-1);
    expect(at(["A", "B"], null, null)).toBe(-1);
    expect(routeIndex({ route: null, node: "A", arc: null })).toBe(-1);
  });
  it("puts the route ahead of a vehicle on a revisited node after the arc's from", () => {
    const route = { nodes: ["W", "W_S", "J1", "M1", "C", "D", "C", "S"], destination: "S", reason: "travel" };
    const moving = frame0Moving(route);
    const overlay = overlayFor(moving, "AGV-2")!;
    const point = (id: string) => {
      const node = moving.nodes.find((n) => n.id === id)!;
      return { x: node.x, y: node.y };
    };
    const agv = vehicle(moving, "AGV-2");
    expect(overlay.route).toEqual([{ x: agv.x, y: agv.y }, point("C"), point("S")]);
  });
});

/** AGV-2 of corridor-wait under way from D to C on the given route. */
function frame0Moving(route: object): MapModel {
  const frame = loadFrame("corridor-wait");
  const motion = { ...(frame.state["AGV-2"]!["motion"] as object), from: "D", to: "C" };
  return mapOf("corridor-wait", edit(frame, "AGV-2", { route, motion, node: "D" }));
}

describe("focusPoint with a scale", () => {
  const map = mapOf("advanced-charging");
  it("centres on a vehicle where its symbol is drawn: its fan-out offset at symbol level", () => {
    const agv = vehicle(map, "AGV-2");
    expect(agv.offset.x).toBe(-24);
    expect(focusPoint(map, "AGV-2", 8)).toEqual({ x: agv.x - 3, y: agv.y });
    // at true size every vehicle is drawn where it is
    expect(focusPoint(map, "AGV-2", 30)).toEqual({ x: agv.x, y: agv.y });
    expect(focusPoint(map, "AGV-2")).toEqual({ x: agv.x, y: agv.y });
  });
  it("includes a facility's offset", () => {
    const sprites = mapOf("sprites");
    const charger = facility(sprites, "Charger-A");
    expect(focusPoint(sprites, "Charger-A", 9.5)).toEqual({ x: charger.x - 2, y: charger.y });
  });
});

describe("strongHolds", () => {
  const map = mapOf("corridor-wait");
  it("is what the selected vehicle holds", () => {
    expect([...strongHolds(map, "AGV-1", overlayFor(map, "AGV-1"))].sort()).toEqual(["C", "C~M1", "J1~M1", "M1"]);
  });
  it("is the selected segment, node or the members of the selected zone", () => {
    expect([...strongHolds(map, "C~D", overlayFor(map, "C~D"))]).toEqual(["C~D"]);
    expect([...strongHolds(map, "M2", overlayFor(map, "M2"))]).toEqual(["M2"]);
    expect([...strongHolds(map, "corridor:M2", overlayFor(map, "corridor:M2"))]).toEqual(["D~M2", "M2", "J2~M2"]);
  });
  it("is nothing for another kind, an unknown id or no selection", () => {
    expect(strongHolds(map, "mission-0", overlayFor(map, "mission-0")).size).toBe(0);
    expect(strongHolds(map, "East", overlayFor(map, "East")).size).toBe(0);
    expect(strongHolds(map, "nowhere", null).size).toBe(0);
    expect(strongHolds(map, "constructor", null).size).toBe(0);
    expect(strongHolds(map, null, null).size).toBe(0);
  });
});

describe("holders and positions", () => {
  const map = mapOf("corridor-wait");
  it("takes the holder of a position as everything before its last slash", () => {
    expect(holderOf("R1/12")).toBe("R1");
    expect(holderOf("East-In/0")).toBe("East-In");
    expect(holderOf("a/b/3")).toBe("a/b");
    expect(holderOf("Lone")).toBe("Lone");
  });
  it("places a position of a buffer at the buffer's centre, and nothing else", () => {
    expect(positionPoint(map, "West/0")).toEqual({ x: -6.5, y: 0 });
    expect(positionPoint(map, "East-In/49")).toEqual({ x: 97.5, y: 0 });
    for (const position of ["East-In/50", "West/x", "West/07", "West/-1", "West", "Siding/0", "Nowhere/0"])
      expect(positionPoint(map, position), position).toBeNull();
  });
});

describe("the fill of a buffer", () => {
  const frame = loadFrame("sprites");
  it("counts only the keys that are its own positions below its capacity", () => {
    const pallets = {
      "Store/0": "p-0",
      "Store/4": "p-4",
      "Store/x": "p-x",
      "Store/5": "p-5",
      "Store/07": "p-7",
      "Store/-1": "p-m",
      "Store/1.0": "p-f",
      "Dock/1": "p-d",
      Store: "p-s",
    };
    const skus = { "Store/0": "bolts", "Store/4": "nuts", "Store/x": "bolts", "Store/5": "bolts" };
    const store = facility(mapOf("sprites", edit(frame, "Store", { pallets, skus })), "Store");
    expect(store).toMatchObject({ count: "2 / 5", fill: { occupied: 2, capacity: 5 }, stock: { bolts: 1, nuts: 1 } });
  });
});

describe("a frame recorded by an older version", () => {
  const frame = loadFrozen();
  const projection = projectFrame(frame);
  const map = projection.map!;
  it("projects with warehouse and order entities in its state, and shows neither", () => {
    const kinds = new Set(Object.values(frame.state).map((f) => f["$kind"]));
    expect(kinds.has("warehouse") && kinds.has("order")).toBe(true);
    expect(map.facilities.map((f) => f.id)).toEqual(["Siding"]);
    expect(JSON.stringify(map)).not.toMatch(/order-\d|"warehouse"/);
    // on the map its warehouses and orders are neither drawn nor picked (`onMap`); another unknown kind keeps its glyph
    const old = projection.glyphs.filter((g) => g.kind === "warehouse" || g.kind === "order");
    expect(old.map((g) => g.id).sort()).toEqual(["East", "West", "order-0", "order-1", "order-2", "order-3", "order-4"]);
    expect(old.some((g) => onMap(g))).toBe(false);
    expect(onMap({ ...old[0]!, kind: "conveyor" })).toBe(true);
    const camera = { x: 600 - 45 * 8, y: 250, scale: 8 };
    for (const g of old)
      expect(pickMap(map, projection.glyphs, camera, camera.x + g.x * 8, camera.y - g.y * 8), g.id).not.toBe(g.id);
  });
  it("shows the rest: the floor, the traffic and the vehicles in an older recording's states", () => {
    expect(map.strips).toHaveLength(15);
    expect(map.traffic).toMatchObject({ waiting: 1, longestWait: 6, waits: 2 });
    expect(map.vehicles.map((v) => [v.id, v.state, v.shown, v.doing, v.loaded, v.pallet, v.mission, v.goal])).toEqual([
      ["AGV-1", "TRAVELING_LOADED", "waiting", "waiting 6 s for AGV-2", true, null, null, "E"],
      ["AGV-2", "TRAVELING_LOADED", "moving", "moving", true, null, null, "W"],
      ["AGV-3", "WAITING_LOAD", "working", "loading", true, null, null, null],
    ]);
    expect(map.waitLines.map((l) => [l.agv, l.blocker])).toEqual([["AGV-1", "AGV-2"]]);
    expect(overlayFor(map, "AGV-1")!.flow).toBeNull();
    expect(overlayFor(map, "order-0")).toBeNull();
    expect(focusPoint(map, "order-0")).toBeNull();
  });
});

describe("the selection on warehouse-sprites", () => {
  const map = mapOf("warehouse-sprites");
  const frame = loadFrame("warehouse-sprites");
  it("draws the flow of a mission between the points of the new kinds", () => {
    expect(overlayFor(map, "A10")!.flow).toEqual([
      { x: 1.25, y: -2.0 },
      { x: 14.25, y: 0.75 },
    ]);
    // a mission to a truck ends on the centre of its dock
    const dock = facility(map, "D2");
    expect(overlayFor(map, "A9")!.flow![1]).toEqual({ x: dock.x, y: dock.y });
  });
  it("relates a holder to the vehicles with a mission from or to one of its positions", () => {
    expect(overlayFor(map, "R1")!.related).toEqual(["A10", "A11", "A12"]);
    expect(overlayFor(map, "SA1")!.related).toEqual(["A9", "A10", "A11", "A12"]);
    expect(overlayFor(map, "R2")!.related).toEqual([]);
  });
  it("relates a truck, and a dock with it, to the vehicles bound for its positions", () => {
    expect(overlayFor(map, "T1")!.related).toEqual(["A9"]);
    expect(overlayFor(map, "D2")!.related).toEqual(["A9"]);
    expect(overlayFor(map, "T1")).toMatchObject({ holds: [], route: [], waitLine: null, flow: null });
  });
  it("leaves out a mission that is over", () => {
    const over = edit(frame, "A12", { mission: { ...(frame.state["A12"]!["mission"] as object), state: "concluded" } });
    expect(overlayFor(mapOf("warehouse-sprites", over), "R1")!.related).toEqual(["A10", "A11"]);
  });
  it("relates the stand of a line as its line, with the vehicles bound for its node", () => {
    const route = { destination: "L2n", nodes: ["Q4", "L2n"], reason: "travel" };
    const bound = mapOf("warehouse-sprites", edit(frame, "A16", { route }));
    expect(overlayFor(bound, "L2")!.related).toEqual(["A16"]);
    expect(overlayFor(bound, "L2s")!.related).toEqual(["A16"]);
    const taken = edit(frame, "A16", { mission: { id: "m-8", pallet: "P-20", origin: "L2s/0", destination: "B1/4", state: "picking_up" } });
    expect(overlayFor(mapOf("warehouse-sprites", taken), "L2")!.related).toEqual(["A16"]);
  });
  it("centres a truck on its dock and the stand of a line on its line", () => {
    const dock = facility(map, "D2");
    expect(focusPoint(map, "T1")).toEqual({ x: dock.x, y: dock.y });
    expect(focusPoint(map, "T1", 8)).toEqual(focusPoint(map, "D2", 8));
    const line = facility(map, "L2");
    expect(focusPoint(map, "L2s")).toEqual({ x: line.x, y: line.y });
  });
});

describe("vehicles in the lanes of a passing strip", () => {
  // C~D and D~M2 pass: AGV-1 waits at C to enter D, AGV-2 comes from M2 to D, on arcs of the same lanes
  const frame = withPassing(loadFrame("corridor-wait"), [
    ["C", "D"],
    ["D", "M2"],
  ]);
  const map = mapOf("corridor-wait", frame);
  const half = map.laneWidth / 2;
  const agv1 = vehicle(map, "AGV-1"),
    agv2 = vehicle(map, "AGV-2");

  it("keeps the position and the heading of the model and draws the right-hand lane", () => {
    expect(agv1).toMatchObject({ x: 35, y: 0, heading: 0 });
    expect(agv1.drawn.x).toBe(35);
    expect(agv1.drawn.y).toBeCloseTo(-half, 12);
    expect(agv1.drawn.heading).toBe(0);
    expect(agv2.drawn.x).toBe(agv2.x);
    expect(agv2.drawn.y).toBeCloseTo(half, 12);
    expect(agv2.drawn.heading).toBeCloseTo(Math.PI, 12);
  });
  it("follows the layout in the places it draws: the same for every frame of a layout, new when the nodes move", () => {
    const projector = new Projector(frame.initialState ?? frame.state);
    const drawnOf = (f: PreparedFrame) => projector.project(f).map!.vehicles.map((v) => [v.id, v.drawn] as const);
    const first = drawnOf(frame);
    expect(drawnOf({ ...frame })).toEqual(first);
    expect(drawnOf(frame)).toEqual(first);
    // every node and vehicle moves by the same amount: the strips are elsewhere, and the places go with them
    const moved = structuredClone(frame);
    const placements = (moved.layout as unknown as { resolved: { placements: Record<string, { position: number[] }> } })
      .resolved.placements;
    for (const placement of Object.values(placements)) placement.position = [placement.position[0]! + 10, placement.position[1]! + 5, placement.position[2]!];
    const after = drawnOf(moved);
    expect(after).not.toEqual(first);
    first.forEach(([id, place], i) => {
      expect(after[i]![0]).toBe(id);
      expect(after[i]![1].x).toBeCloseTo(place.x + 10, 9);
      expect(after[i]![1].y).toBeCloseTo(place.y + 5, 9);
      expect(after[i]![1].heading).toBeCloseTo(place.heading, 12);
    });
    expect(drawnOf(frame)).toEqual(first);
  });
  it("draws a vehicle off the passing strips where it is", () => {
    expect(vehicle(map, "AGV-3").drawn).toEqual({ x: vehicle(map, "AGV-3").x, y: vehicle(map, "AGV-3").y, heading: vehicle(map, "AGV-3").heading });
    const plain = mapOf("corridor-wait");
    for (const v of plain.vehicles) expect(v.drawn).toEqual({ x: v.x, y: v.y, heading: v.heading });
  });
  it("is drawn at true size and not at symbol level", () => {
    const at = vehicleFrame(agv1, 40, "true");
    expect(at).toMatchObject({ x: agv1.drawn.x, y: agv1.drawn.y, heading: agv1.drawn.heading });
    const symbol = vehicleFrame(agv1, 8, "symbol");
    expect(symbol.y).toBe(agv1.y - agv1.offset.y / 8);
    expect(symbol.x).toBe(agv1.x + agv1.offset.x / 8);
  });
  it("is where focus centres at true size, and not at symbol level", () => {
    expect(focusPoint(map, "AGV-1", 40)).toEqual({ x: agv1.drawn.x, y: agv1.drawn.y });
    expect(focusPoint(map, "AGV-1", 8)).toEqual({ x: agv1.x + agv1.offset.x / 8, y: agv1.y - agv1.offset.y / 8 });
    expect(focusPoint(map, "AGV-1")).toEqual({ x: agv1.x, y: agv1.y });
  });
  it("starts the route ahead where the vehicle is drawn", () => {
    expect(overlayFor(map, "AGV-1")!.route[0]).toEqual({ x: agv1.drawn.x, y: agv1.drawn.y });
    expect(overlayFor(map, "AGV-2")!.route[0]).toEqual({ x: agv2.drawn.x, y: agv2.drawn.y });
  });
  it("draws the wait line between the places drawn at true size, and between the symbols at symbol level", () => {
    const points = (scale: number, detail: "true" | "symbol") => {
      const seen: [number, number][] = [];
      const g = {
        moveTo: (x: number, y: number) => (seen.push([x, y]), g),
        lineTo: (x: number, y: number) => (seen.push([x, y]), g),
        stroke: () => g,
      };
      drawWaitLine(g as unknown as Graphics, map.waitLines[0]!, map, scale, detail);
      return seen;
    };
    // a point on the line through the two drawn places has no distance from it
    const off = (p: [number, number], a: { x: number; y: number }, b: { x: number; y: number }) =>
      ((p[0] - a.x) * (b.y - a.y) - (p[1] - a.y) * (b.x - a.x)) / Math.hypot(b.x - a.x, b.y - a.y);
    const solid = points(40, "true");
    expect(solid.length).toBeGreaterThan(2);
    for (const p of solid) expect(off(p, agv1.drawn, agv2.drawn)).toBeCloseTo(0, 9);
    expect(Math.abs(off(solid[0]!, agv1, agv2))).toBeGreaterThan(0.1);
    const symbol = vehicleFrame(agv1, 8, "symbol"),
      other = vehicleFrame(agv2, 8, "symbol");
    for (const p of points(8, "symbol")) expect(off(p, symbol, other)).toBeCloseTo(0, 9);
  });
  it("leaves what the detail says about the vehicle as recorded", () => {
    expect(describeEntity(map, frame.state, "AGV-1")!.map((l) => l.text)).toContain("At node C · heading 0°");
    expect(describeEntity(map, frame.state, "AGV-2")!.map((l) => l.text)).toContain("On M2 → D · heading 180° · speed 1.5 m/s");
  });
});
