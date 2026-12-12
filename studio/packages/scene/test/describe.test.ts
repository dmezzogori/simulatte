import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import type { MapModel } from "../src/map/model";
import { describe as describeEntity, type DetailLine } from "../src/map/describe";
import { overview } from "../src/map/overview";
import { loadFrame, loadFrozen } from "./fixtures";

const mapOf = (frame: PreparedFrame): MapModel => {
  const map = new Projector(frame.initialState ?? frame.state).project(frame).map;
  if (!map) throw new Error("no map");
  return map;
};
const detail = (name: string, id: string, frame: PreparedFrame = loadFrame(name)): readonly DetailLine[] | null =>
  describeEntity(mapOf(frame), frame.state, id);
const texts = (lines: readonly DetailLine[] | null): string[] => (lines ?? []).map((l) => l.text);
const line = (lines: readonly DetailLine[] | null, start: string): DetailLine =>
  (lines ?? []).find((l) => l.text.startsWith(start)) ?? { text: `no line starts with "${start}"` };

describe("a vehicle on corridor-wait", () => {
  const lines = detail("corridor-wait", "AGV-1")!;
  it("gives the lines of spec section 5.7 in their order", () => {
    expect(texts(lines)).toEqual([
      "AGV-1 · fleet tuggers · TRAFFIC_WAIT",
      "Pallet pallet-0 · mission mission-0 (loaded_travel), West/0 → East-In/0",
      "At node C · heading 0°",
      "Battery 900.1 (90 %)",
      "Route W → W_S → J1 → M1 → C → [D] → M2 → J2 → E_S → E",
      "Waiting 6 s (since 121.5) to enter D",
      "Needs corridor:M2, C~D, D",
      "Blocked by AGV-2",
      "Holds C, C~M1, corridor:M1",
      "Size 1.2 × 0.6 m",
    ]);
  });
  it("lists the ids a line names that can be selected, in order of appearance", () => {
    expect(line(lines, "Pallet").refs).toEqual(["West", "East-In"]);
    expect(line(lines, "At node").refs).toEqual(["C"]);
    expect(line(lines, "Route").refs).toEqual(["W", "W_S", "J1", "M1", "C", "D", "M2", "J2", "E_S", "E"]);
    expect(line(lines, "Waiting").refs).toEqual(["D"]);
    expect(line(lines, "Needs").refs).toEqual(["corridor:M2", "C~D", "D"]);
    expect(line(lines, "Blocked by").refs).toEqual(["AGV-2"]);
    expect(line(lines, "Holds").refs).toEqual(["C", "C~M1", "corridor:M1"]);
    expect(line(lines, "AGV-1").refs ?? []).toEqual([]);
  });
  it("names an arc, a speed and the next node of a vehicle under way", () => {
    const moving = detail("corridor-wait", "AGV-2")!;
    expect(texts(moving)[2]).toMatch(/^On M2 → D · heading 180° · speed 1\.5 m\/s$/);
    expect(line(moving, "On").refs).toEqual(["M2", "D"]);
    expect(texts(moving).find((t) => t.startsWith("Route"))).toMatch(/→ \[D\] →/);
    expect(moving.some((l) => l.text.startsWith("Waiting"))).toBe(false);
  });
  it("says Empty without a pallet, with the mission when it has one", () => {
    expect(texts(detail("advanced-charging", "AGV-1"))[1]).toBe("Empty");
    expect(line(detail("corridor-wait", "AGV-3"), "Empty")).toEqual({
      text: "Empty · mission mission-2 (picking_up), West/1 → East-In/1",
      refs: ["West", "East-In"],
    });
  });
  it("names a holder that is not in the frame without a ref", () => {
    const frame = loadFrame("corridor-wait");
    const state = structuredClone(frame.state);
    (state["AGV-1"]!["mission"] as { origin: string }).origin = "R9/3";
    expect(line(describeEntity(mapOf({ ...frame, state }), state, "AGV-1")!, "Pallet")).toEqual({
      text: "Pallet pallet-0 · mission mission-0 (loaded_travel), R9/3 → East-In/0",
      refs: ["East-In"],
    });
  });
  it("names an id that is not in the frame without a ref", () => {
    const frame = loadFrame("corridor-wait");
    const state = structuredClone(frame.state);
    (state["AGV-1"]!["wait"] as { blockers: string[] }).blockers = ["AGV-9", "AGV-2"];
    (state["AGV-1"]!["route"] as { nodes: string[] }).nodes = ["W", "Z9", "C", "D"];
    const lines = describeEntity(mapOf({ ...frame, state }), state, "AGV-1")!;
    expect(line(lines, "Blocked by")).toEqual({ text: "Blocked by AGV-9, AGV-2", refs: ["AGV-2"] });
    expect(line(lines, "Route")).toMatchObject({ text: "Route W → Z9 → C → [D] → E" });
    expect(line(lines, "Route").refs).toEqual(["W", "C", "D", "E"]);
  });
  it("uses the seconds of the map's own wait text", () => {
    const frame = loadFrame("corridor-wait");
    const model = mapOf(frame);
    const agv = model.vehicles.find((v) => v.id === "AGV-1")!;
    expect(agv.doing).toBe("waiting 6 s for AGV-2");
    expect(texts(describeEntity(model, frame.state, "AGV-1"))).toContain("Waiting 6 s (since 121.5) to enter D");
    // the seconds are the model's own, computed once with it: a frame at an earlier time gives 0
    const early = mapOf({ ...frame, time: 100 });
    expect(texts(describeEntity(early, frame.state, "AGV-1"))).toContain("Waiting 0 s (since 121.5) to enter D");
  });
});

describe("the other kinds on corridor-wait", () => {
  it("describes a buffer: its pallets per SKU, its capacity, its node, the vehicles at it and its missions", () => {
    const lines = detail("corridor-wait", "West")!;
    expect(texts(lines)).toEqual([
      "West · buffer",
      "Pallets 50 of 50",
      "By SKU: crate 50",
      "Node W",
      "Vehicles at it: AGV-3",
      "Missions from it: mission-0 (AGV-1), mission-2 (AGV-3)",
      "Missions to it: none",
    ]);
    expect(line(lines, "Node").refs).toEqual(["W"]);
    expect(line(lines, "Vehicles at").refs).toEqual(["AGV-3"]);
    expect(line(lines, "Missions from").refs).toEqual(["AGV-1", "AGV-3"]);
    expect(line(lines, "Missions to").refs ?? []).toEqual([]);
    expect(texts(detail("corridor-wait", "East-In"))).toEqual([
      "East-In · buffer",
      "Pallets 0 of 50",
      "By SKU: none",
      "Node E",
      "Vehicles at it: none",
      "Missions from it: none",
      "Missions to it: mission-0 (AGV-1), mission-2 (AGV-3)",
    ]);
  });
  it("lists the SKUs of a buffer in natural order, and leaves out the fill when no capacity is recorded", () => {
    expect(line(detail("sprites", "Store"), "By SKU").text).toBe("By SKU: bolts 1, nuts 1, washers 1");
    const frame = loadFrame("corridor-wait");
    const state = { ...frame.state, West: { ...frame.state["West"]!, capacity: "many" } };
    expect(texts(detail("corridor-wait", "West", { ...frame, state })).slice(0, 2)).toEqual(["West · buffer", "Node W"]);
  });
  it("describes parking and charging by occupancy", () => {
    expect(texts(detail("corridor-wait", "Siding"))).toEqual([
      "Siding · parking area",
      "Parked 0 of 3",
      "Node S",
      "Vehicles at it: none",
    ]);
    const frame = loadFrame("advanced-charging");
    expect(texts(detail("advanced-charging", "Parking", frame))).toEqual([
      "Parking · parking area",
      "Parked 3 of 3: AGV-5, AGV-2, AGV-4",
      "Node PARK",
      "Vehicles at it: AGV-2, AGV-4, AGV-5",
    ]);
    expect(texts(detail("advanced-charging", "Charger", frame))).toEqual([
      "Charger · charging station",
      "Slots in use 1 of 2",
      "Node CHRG",
      "Vehicles at it: AGV-3",
    ]);
  });
  it("counts a charging station's reserved places and lists its queue (I6)", () => {
    const frame = loadFrame("advanced-charging");
    const state = { ...frame.state, Charger: { ...frame.state["Charger"]!, reserved: ["AGV-1"], queue: ["AGV-2", "AGV-4"] } };
    const changed = { ...frame, state };
    const map = mapOf(changed);
    expect(map.facilities.find((f) => f.id === "Charger")!.count).toBe("2 / 2");
    expect(overview(map, { filter: "", waitingOnly: false }, state).facilities.find((l) => l.id === "Charger")!.text).toBe(
      "Charger · 2 / 2 · 1 reserved · 2 queued",
    );
    const lines = detail("advanced-charging", "Charger", changed);
    expect(texts(lines).slice(0, 4)).toEqual([
      "Charger · charging station",
      "Slots in use 1 of 2",
      "Reserved 1: AGV-1",
      "Queued 2: AGV-2, AGV-4",
    ]);
    expect(line(lines, "Reserved").refs).toEqual(["AGV-1"]);
    expect(line(lines, "Queued").refs).toEqual(["AGV-2", "AGV-4"]);
  });
  it("describes a node: who stands on it, who holds it, the facility bound to it", () => {
    const lines = detail("corridor-wait", "C")!;
    expect(texts(lines)).toEqual(["Node C", "Vehicles on it: AGV-1", "Held by: AGV-1"]);
    expect(lines.flatMap((l) => l.refs ?? [])).toEqual(["AGV-1", "AGV-1"]);
    expect(texts(detail("corridor-wait", "E"))).toEqual([
      "Node E",
      "Vehicles on it: none",
      "Held by: nobody",
      "Bound to East",
      "Bound to East-In",
    ]);
  });
  it("describes a segment: its ends, length and holders per direction", () => {
    const lines = detail("corridor-wait", "C~M1")!;
    expect(texts(lines)).toEqual([
      "Segment C~M1",
      "Between C and M1",
      "Length 15.0 m",
      "Held C → M1 by: nobody",
      "Held M1 → C by: AGV-1",
    ]);
    expect(lines.flatMap((l) => l.refs ?? [])).toEqual(["C", "M1", "AGV-1"]);
  });
  it("describes a zone: rule, members, holders, orientation", () => {
    const lines = detail("corridor-wait", "corridor:M1")!;
    expect(texts(lines)).toEqual([
      "Zone corridor:M1",
      "Rule same_direction",
      "Members: C~M1, M1, J1~M1",
      "Held by: AGV-1",
      "Orientation backward",
    ]);
    expect(line(lines, "Members").refs).toEqual(["C~M1", "M1", "J1~M1"]);
    expect(line(lines, "Held by").refs).toEqual(["AGV-1"]);
  });
  it("returns null for a server, a fleet, the coordinator and an unknown id", () => {
    const frame = loadFrame("corridor-wait");
    const state = { ...frame.state, "server-0": { $kind: "server", label: "server-0" } };
    expect(describeEntity(mapOf(frame), state, "server-0")).toBeNull();
    expect(describeEntity(mapOf(frame), state, "tuggers")).toBeNull();
    expect(describeEntity(mapOf(frame), state, "coordinator-0")).toBeNull();
    expect(describeEntity(mapOf(frame), state, "mission-0")).toBeNull();
    expect(describeEntity(mapOf(frame), state, "nobody")).toBeNull();
    expect(describeEntity(mapOf(frame), state, "__proto__")).toBeNull();
    expect(describeEntity(mapOf(frame), state, "constructor")).toBeNull();
  });
});

describe("a trace without the newer fields", () => {
  it("omits the wait, the route, the size and the percentage", () => {
    const frame = loadFrame("bare-layout");
    const lines = detail("bare-layout", "AGV-1", frame)!;
    expect(texts(lines)).toEqual([
      "AGV-1 · fleet tuggers · TRAFFIC_WAIT",
      "Pallet pallet-0 · mission mission-0 (loaded_travel), West/0 → East-In/0",
      "At node C · heading 0°",
      "Battery 900.1",
      "Holds C, C~M1, corridor:M1",
    ]);
  });
  it("describes every entity of every fixture without throwing", () => {
    for (const name of ["corridor-wait", "corridor-idle", "advanced-charging", "two-fleets", "bare-layout", "sprites", "frozen"]) {
      const frame = name === "frozen" ? loadFrozen() : loadFrame(name);
      const model = mapOf(frame);
      for (const id of Object.keys(frame.state)) {
        const lines = describeEntity(model, frame.state, id);
        for (const l of lines ?? []) expect(typeof l.text).toBe("string");
      }
    }
  });
  it("draws a vehicle without a battery, a heading, a load or a fleet: no heading is printed", () => {
    const frame = loadFrame("bare-layout");
    const state = structuredClone(frame.state);
    for (const key of ["battery", "heading", "load", "pallet", "mission", "fleet"]) delete state["AGV-3"]![key];
    const lines = describeEntity(mapOf({ ...frame, state }), state, "AGV-3")!;
    expect(texts(lines)).toEqual(["AGV-3 · SERVICE", "Empty", "At node W", "Holds W, W~W_N"]);
  });
  it("describes a vehicle of a 0.18.0 recording by its load, and its warehouses and orders not at all", () => {
    const frame = loadFrozen();
    const model = mapOf(frame);
    expect(texts(describeEntity(model, frame.state, "AGV-3")).slice(0, 2)).toEqual([
      "AGV-3 · fleet tuggers · WAITING_LOAD",
      "Load 1 crate",
    ]);
    for (const id of ["East", "West", "order-0"]) expect(describeEntity(model, frame.state, id)).toBeNull();
    // a node a warehouse was bound to names no facility
    expect(texts(describeEntity(model, frame.state, "E"))).toEqual(["Node E", "Vehicles on it: none", "Held by: nobody"]);
  });
});

describe("a size and a heading only when known", () => {
  it("starts a line with a capital when only the heading or the speed is known", () => {
    const frame = loadFrame("corridor-wait");
    const model = mapOf(frame);
    const agv = model.vehicles.find((v) => v.id === "AGV-3")!;
    const lone = { ...model, vehicles: model.vehicles.map((v) => (v === agv ? { ...v, node: null, headingKnown: true, speed: 2 } : v)) };
    expect(texts(describeEntity(lone, frame.state, "AGV-3"))).toContain("Heading 225° · speed 2.0 m/s");
    const none = { ...model, vehicles: model.vehicles.map((v) => (v === agv ? { ...v, node: null, headingKnown: false } : v)) };
    expect(texts(describeEntity(none, frame.state, "AGV-3")).some((t) => /^(?:At|On|Heading|heading|speed)/.test(t))).toBe(false);
  });
  it("knows the heading from an arc under way or a recorded one", () => {
    const model = mapOf(loadFrame("corridor-wait"));
    expect(model.vehicles.map((v) => v.headingKnown)).toEqual([true, true, true]);
    const bare = loadFrame("bare-layout");
    const state = structuredClone(bare.state);
    delete state["AGV-1"]!["heading"];
    const known = mapOf({ ...bare, state }).vehicles.map((v) => [v.id, v.headingKnown]);
    expect(known).toEqual([["AGV-1", false], ["AGV-2", true], ["AGV-3", true]]);
  });
  it("prints the type's size from the target, whatever footprint the placement has", () => {
    const frame = loadFrame("corridor-wait");
    expect(mapOf(frame).vehicles.every((v) => v.size !== null)).toBe(true);
    type Layout = {
      targets: Record<string, Record<string, unknown>>;
      resolved: { placements: Record<string, { footprint: Record<string, unknown> }> };
    };
    // an explicit placement footprint wins over the type's: the map draws it, the detail names the type's size
    const explicit = structuredClone(frame.layout) as unknown as Layout;
    Object.assign(explicit.resolved.placements["AGV-1"]!.footprint, { width: 2, depth: 1 });
    delete explicit.resolved.placements["AGV-2"]!.footprint["depth"];
    let model = mapOf({ ...frame, layout: explicit as never });
    const agv1 = model.vehicles.find((v) => v.id === "AGV-1")!;
    expect([agv1.length, agv1.width, agv1.size]).toEqual([2, 1, { length: 1.2, width: 0.6 }]);
    expect(line(describeEntity(model, frame.state, "AGV-1"), "Size").text).toBe("Size 1.2 × 0.6 m");
    expect(line(describeEntity(model, frame.state, "AGV-2"), "Size").text).toBe("Size 1.2 × 0.6 m");
    // without the target's size the type's size is not known, whatever the footprint
    const unsized = structuredClone(frame.layout) as unknown as Layout;
    delete unsized.targets["AGV-1"]!["size"];
    unsized.targets["AGV-2"]!["size"] = [1.2, 0];
    model = mapOf({ ...frame, layout: unsized as never });
    for (const id of ["AGV-1", "AGV-2"]) {
      expect(model.vehicles.find((v) => v.id === id)!.size).toBeNull();
      expect(texts(describeEntity(model, frame.state, id)).some((t) => t.startsWith("Size"))).toBe(false);
    }
    expect(model.vehicles.find((v) => v.id === "AGV-3")!.size).toEqual({ length: 1.2, width: 0.6 });
  });
});

describe("malformed state", () => {
  it("returns lines or null and never throws", () => {
    const frame = loadFrame("corridor-wait");
    const state = structuredClone(frame.state);
    Object.assign(state["C"]!, { agvs: "x", reserved_by: 5, capacity: "many" });
    Object.assign(state["corridor:M1"]!, { members: [1, null], reserved_by: null, rule: 3, orientation: {} });
    Object.assign(state["East"]!, { pallets: 5, skus: ["x"], capacity: "x" });
    Object.assign(state["West"]!, { pallets: { "West/0": 1, "West/1": "p" }, skus: { "West/0": 7 } });
    Object.assign(state["Siding"]!, { parked: "x", capacity: null });
    Object.assign(state["C~M1"]!, { forward: null, backward: 7, source: 1, length: "long" });
    state["order-5"] = { $kind: "order" };
    state["Old"] = { $kind: "warehouse", inventory: 5 };
    Object.assign(state["AGV-1"]!, { load: 5, wait: { node: 3, resources: "x", blockers: [1] }, route: { nodes: 5 }, battery: "full" });
    Object.assign(state["AGV-2"]!, { pallet: 3, mission: { id: "m", origin: 1 } });
    Object.assign(state["AGV-3"]!, { pallet: "", mission: "x" });
    const model = mapOf({ ...frame, state });
    for (const id of Object.keys(state)) {
      const lines = describeEntity(model, state, id);
      expect(lines === null || Array.isArray(lines)).toBe(true);
      for (const l of lines ?? []) expect(typeof l.text).toBe("string");
    }
    expect(texts(describeEntity(model, state, "corridor:M1"))).toContain("Members: none");
    expect(texts(describeEntity(model, state, "C"))).toEqual(["Node C"]);
    expect(texts(describeEntity(model, state, "AGV-2"))[1]).toBe("Empty");
    expect(texts(describeEntity(model, state, "AGV-3"))[1]).toBe("Empty");
    // the two keys of West are positions; a SKU that is not a string is not counted
    expect(texts(describeEntity(model, state, "West")).slice(1, 3)).toEqual(["Pallets 2 of 50", "By SKU: none"]);
    expect(describeEntity(model, state, "order-5")).toBeNull();
    expect(describeEntity(model, state, "Old")).toBeNull();
  });
});

describe("hostile labels", () => {
  it("keeps a closing-script label as text of a line", () => {
    const frame = loadFrame("corridor-wait");
    const state = structuredClone(frame.state);
    state["AGV-1"]!["label"] = "</script><img src=x onerror=alert(1)>";
    const lines = describeEntity(mapOf({ ...frame, state }), state, "AGV-1")!;
    expect(lines[0]!.text.startsWith("</script><img src=x onerror=alert(1)> · fleet tuggers")).toBe(true);
  });
});

describe("names, waits and positions as the map model gives them", () => {
  const frame = loadFrame("corridor-wait");
  const relabel = (state: PreparedFrame["state"]) => ({
    ...state,
    East: { ...state["East"]!, label: "East dock" },
    "East-In": { ...state["East-In"]!, label: "East inbound" },
    "AGV-2": { ...state["AGV-2"]!, label: "Tugger two" },
  });
  const relabelled: PreparedFrame = { ...frame, state: relabel(frame.state) };
  it("names vehicles and facilities by their labels, and keeps their ids as refs", () => {
    const agv = detail("corridor-wait", "AGV-1", relabelled)!;
    // the positions are printed as recorded; the refs are the holders' ids
    expect(line(agv, "Pallet")).toEqual({
      text: "Pallet pallet-0 · mission mission-0 (loaded_travel), West/0 → East-In/0",
      refs: ["West", "East-In"],
    });
    expect(line(agv, "Blocked by")).toEqual({ text: "Blocked by Tugger two", refs: ["AGV-2"] });
    expect(line(detail("corridor-wait", "West-In", relabelled), "Missions to")).toEqual({
      text: "Missions to it: mission-1 (Tugger two)",
      refs: ["AGV-2"],
    });
    expect(texts(detail("corridor-wait", "E", relabelled)).slice(-2)).toEqual(["Bound to East dock", "Bound to East inbound"]);
    expect(line(detail("corridor-wait", "E", relabelled), "Bound to")).toEqual({ text: "Bound to East dock", refs: ["East"] });
    expect(line(detail("corridor-wait", "D", relabelled), "Held by")).toEqual({ text: "Held by: Tugger two", refs: ["AGV-2"] });
  });
  it("prints whole seconds at a non-finite time", () => {
    const lines = detail("corridor-wait", "AGV-1", { ...frame, time: Number.POSITIVE_INFINITY })!;
    expect(texts(lines).join("\n")).not.toContain("Infinity");
    expect(texts(lines)).toContain("Waiting 0 s (since 121.5) to enter D");
  });
  it("leaves out how long and since when for a wait without since", () => {
    const { since: _since, ...rest } = frame.state["AGV-1"]!["wait"] as Record<string, unknown>;
    const state = { ...frame.state, "AGV-1": { ...frame.state["AGV-1"]!, wait: rest } };
    expect(texts(detail("corridor-wait", "AGV-1", { ...frame, state }))).toContain("Waiting to enter D");
  });
  it("does not count a vehicle leaving a facility's node as at it", () => {
    // AGV-3 is under way from W, its recorded node still W
    const frame = loadFrame("corridor-wait");
    const motion = { ...(frame.state["AGV-2"]!["motion"] as object), from: "W", to: "W_S" };
    const state = { ...frame.state, "AGV-3": { ...frame.state["AGV-3"]!, motion } };
    expect(texts(detail("corridor-wait", "West", { ...frame, state }))).toContain("Vehicles at it: none");
  });
});

describe("a vehicle on warehouse-sprites", () => {
  it("names the holders of its mission as refs, those of the new kinds among them", () => {
    const lines = detail("warehouse-sprites", "A10")!;
    expect(lines[1]!.text).toBe("Pallet P-30 · mission m-1 (loaded_travel), R1/9 → SA1/4");
    expect(lines[1]!.refs).toEqual(["R1", "SA1"]);
  });
  it("names the truck of a mission as a ref: a truck can be selected", () => {
    const lines = detail("warehouse-sprites", "A9")!;
    expect(lines[1]!.text).toContain("SA1/2 → T1/3");
    expect(lines[1]!.refs).toEqual(["SA1", "T1"]);
  });
});

describe("the holders of warehouse-sprites", () => {
  const frame = loadFrame("warehouse-sprites");
  it("describes a rack: occupancy, geometry, levels, who serves it, its aisle nodes and the vehicles at them", () => {
    const lines = detail("warehouse-sprites", "R1")!;
    expect(texts(lines)).toEqual([
      "R1 · rack",
      "Occupied 4 of 24 · reserved 1 · leaving 1",
      "4 verticals · 2 spans of 2 · sides left, right · levels 0.0, 1.5, 3.0 m",
      "One rack, two faces: its slots left and right of one aisle, drawn as a band on each side of it",
      "At true size a band's rows are its levels seen from above: level 0 (0.0 m) by the aisle, level 2 (3.0 m) furthest out",
      "By level: 0.0 m 2 of 8 · 1.5 m 1 of 8 · 3.0 m 1 of 8",
      "Serving: vertical 2 by A12",
      "Aisle nodes R1a0, R1a1, R1a2, R1a3",
      "Vehicles at it: A12",
    ]);
    expect(line(lines, "Serving").refs).toEqual(["A12"]);
    expect(line(lines, "Aisle nodes").refs).toEqual(["R1a0", "R1a1", "R1a2", "R1a3"]);
    expect(line(lines, "Vehicles at it").refs).toEqual(["A12"]);
  });
  it("says how the map draws a rack of one face, and of one level (D1)", () => {
    const oneFace = { ...frame.state["R1"]!, sides: ["right"] };
    const faces = texts(detail("warehouse-sprites", "R1", { ...frame, state: { ...frame.state, R1: oneFace } }));
    expect(faces).toContain("One face: its slots right of its aisle, drawn as one band beside it");
    const oneLevel = { ...frame.state["R1"]!, levels: [0] };
    const rows = texts(detail("warehouse-sprites", "R1", { ...frame, state: { ...frame.state, R1: oneLevel } }));
    expect(rows).toContain("At true size a band is its one level, 0.0 m");
  });
  it("claims no bands or level rows for a rack the map does not draw that way", () => {
    // without its constants the rack is drawn as its outline, filled as a whole
    const { bay_width: _b, depth: _d, aisle_width: _a, ...bare } = frame.state["R1"]! as Record<string, unknown>;
    const outline = texts(detail("warehouse-sprites", "R1", { ...frame, state: { ...frame.state, R1: bare } } as PreparedFrame));
    expect(outline.some((t) => /face|At true size/.test(t))).toBe(false);
    expect(outline).toContain("4 verticals · 2 spans of 2 · sides left, right · levels 0.0, 1.5, 3.0 m");
    // above RACK_STRIPES_MAX slots its levels are never drawn as rows, but it keeps its bands
    const huge = { ...frame.state["R1"]!, verticals: 40_000 };
    const banded = texts(detail("warehouse-sprites", "R1", { ...frame, state: { ...frame.state, R1: huge } }));
    expect(banded).toContain("One rack, two faces: its slots left and right of one aisle, drawn as a band on each side of it");
    expect(banded.some((t) => t.startsWith("At true size"))).toBe(false);
  });
  it("names the first six aisle nodes of a rack and counts the others", () => {
    const aisle = Object.fromEntries(
      Array.from({ length: 50 }, (_, i) => [`R1:aisle/${i}`, { address: { id: `R1a${i}`, kind: "explicit" }, endpoint: `R1a${i}` }]),
    );
    const layout = { ...frame.layout, bindings: { ...(frame.layout as unknown as { bindings: object }).bindings, ...aisle } };
    const state = { ...frame.state, R1: { ...frame.state["R1"]!, verticals: 50 } };
    const lines = detail("warehouse-sprites", "R1", { ...frame, layout, state } as PreparedFrame)!;
    expect(line(lines, "Aisle nodes").text).toBe("Aisle nodes R1a0, R1a1, R1a2, R1a3, R1a4, R1a5 and 44 more");
    // only the nodes that the layout's network holds can be selected: the four of the fixture
    expect(line(lines, "Aisle nodes").refs).toEqual(["R1a0", "R1a1", "R1a2", "R1a3"]);
  });
  it("says that nobody serves a rack that is not served, and writes a hostile label as text", () => {
    const lines = detail("warehouse-sprites", "R2")!;
    expect(lines[0]!.text).toBe("</script><img src=x onerror=alert(1)> · rack");
    expect(texts(lines)).toContain("Occupied 0 of 3 · reserved 0 · leaving 0");
    expect(texts(lines)).toContain("Serving: nobody");
  });
  it("describes a staging area by its rows", () => {
    const lines = detail("warehouse-sprites", "SA1")!;
    expect(texts(lines).slice(0, 5)).toEqual([
      "SA1 · staging area",
      "Occupied 2 of 6 · reserved 1 · leaving 0",
      "2 rows × 3 columns · drop-off from start · pick-up from end",
      "Row 0: 2 occupied",
      "Row 1: 1 reserved",
    ]);
    const empty = { ...frame.state["SA1"]!, pallets: {}, reserved: {} };
    expect(texts(detail("warehouse-sprites", "SA1", { ...frame, state: { ...frame.state, SA1: empty } }))).toContain("Row 0: empty");
  });
  it("leaves out the facts of a rack that its entity does not record", () => {
    const bare = { ...frame.state["R1"]!, verticals: 0, sides: [], levels: [] };
    const none = texts(detail("warehouse-sprites", "R1", { ...frame, state: { ...frame.state, R1: bare } }));
    expect(none.some((t) => /verticals|spans|sides|levels/.test(t) && !t.startsWith("By level"))).toBe(false);
    expect(none[1]).toMatch(/^Occupied /);
    // without sides and levels the map's rule of faces and rows has nothing to say
    expect(none.some((t) => /face|At true size/.test(t))).toBe(false);
    const part = { ...frame.state["R1"]!, sides: [] };
    expect(texts(detail("warehouse-sprites", "R1", { ...frame, state: { ...frame.state, R1: part } }))).toContain(
      "4 verticals · 2 spans of 2 · levels 0.0, 1.5, 3.0 m",
    );
  });
  it("leaves out the facts of a staging area that its entity does not record", () => {
    const bare = { ...frame.state["SA1"]!, rows: 0, columns: 0, drop_off: "", pick_up: "" };
    const none = texts(detail("warehouse-sprites", "SA1", { ...frame, state: { ...frame.state, SA1: bare } }));
    expect(none.some((t) => /rows|columns|drop-off|pick-up/.test(t) && !t.startsWith("Row "))).toBe(false);
    const part = { ...frame.state["SA1"]!, drop_off: "" };
    expect(texts(detail("warehouse-sprites", "SA1", { ...frame, state: { ...frame.state, SA1: part } }))).toContain(
      "2 rows × 3 columns · pick-up from end",
    );
  });
  it("describes a dock and its truck, and a dock without one", () => {
    const dock = detail("warehouse-sprites", "D2")!;
    expect(texts(dock).slice(0, 5)).toEqual([
      "D2 · dock",
      "Bed 13.6 × 2.4 m",
      "Truck T1: 4 of 6 loaded",
      "Inside: A9",
      "Node D2n",
    ]);
    expect(line(dock, "Truck").refs).toEqual(["T1"]);
    expect(line(dock, "Inside").refs).toEqual(["A9"]);
    expect(line(dock, "Node").refs).toEqual(["D2n"]);
    expect(texts(detail("warehouse-sprites", "D1")).slice(1, 4)).toEqual(["Bed 13.6 × 2.4 m", "No truck", "Inside: nobody"]);
  });
  it("describes a truck at its dock", () => {
    const lines = detail("warehouse-sprites", "T1")!;
    expect(lines[0]).toEqual({ text: "T1 · truck at D2", refs: ["D2"] });
    expect(texts(lines)).toEqual(["T1 · truck at D2", "Loaded 4 of 6: A 3, B 1", "Inside: A9", "Reserved 0"]);
    expect(line(lines, "Inside").refs).toEqual(["A9"]);
  });
  it("describes a stand, free or holding a pallet, and the mission that reserves it", () => {
    expect(texts(detail("warehouse-sprites", "S1"))).toEqual(["S1 · stand", "Holds P-7 (A)"]);
    expect(texts(detail("warehouse-sprites", "S2"))).toEqual(["S2 · stand", "Free", "Reserved by mission m-4"]);
  });
  it("describes a production line from its stand, and the stand of a line as a stand", () => {
    const lines = detail("warehouse-sprites", "L2")!;
    expect(texts(lines)).toEqual(["L2 · production line", "Holds P-20 (B)", "Status awaiting pickup · SKU B · batch b-2", "Stand L2s"]);
    expect(line(lines, "Stand").refs).toEqual(["L2s"]);
    expect(texts(detail("warehouse-sprites", "L2s"))).toEqual(["L2s · stand", "Holds P-20 (B)"]);
    expect(texts(detail("warehouse-sprites", "L1"))).toEqual([
      "L1 · production line",
      "Free",
      "Status producing · SKU A · batch b-1",
      "Stand L1s",
    ]);
    expect(texts(detail("warehouse-sprites", "L3"))).toEqual(["L3 · production line", "Free", "Status free", "Stand L3s"]);
  });
  it("prints a state of a line that it does not know as recorded, and leaves out what is missing", () => {
    const state = { ...frame.state, L3: { ...frame.state["L3"]!, state: "cleaning" }, L2: { ...frame.state["L2"]!, state: "", batch: null } };
    expect(texts(detail("warehouse-sprites", "L3", { ...frame, state }))).toContain("Status cleaning");
    expect(texts(detail("warehouse-sprites", "L2", { ...frame, state }))).toEqual(["L2 · production line", "Holds P-20 (B)", "Stand L2s"]);
  });
});
