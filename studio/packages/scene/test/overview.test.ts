import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import type { MapModel, VehicleItem } from "../src/map/model";
import { overview, type OverviewOptions } from "../src/map/overview";
import { loadFrame, loadFrozen } from "./fixtures";

const mapOf = (name: string, frame: PreparedFrame = loadFrame(name)): MapModel => {
  const map = new Projector(frame.initialState ?? frame.state).project(frame).map;
  if (!map) throw new Error(`${name} has no map`);
  return map;
};
const none: OverviewOptions = { filter: "", waitingOnly: false };
const group = (model: MapModel, fleet = "tuggers", options = none) =>
  overview(model, options).vehicles.find((g) => g.fleet === fleet)!;
/** Copies of one vehicle, with their own ids, to fill a fleet. */
const copies = (model: MapModel, count: number, patch: (i: number) => Partial<VehicleItem> = () => ({})): MapModel => {
  const base = model.vehicles.find((v) => v.id === "AGV-3")!;
  return {
    ...model,
    vehicles: Array.from({ length: count }, (_, i) => ({ ...base, id: `V-${i}`, label: `V-${i}`, ...patch(i) })),
  };
};

describe("corridor-wait", () => {
  const model = mapOf("corridor-wait");
  it("writes a vehicle line from the model's own texts", () => {
    const lines = group(model).lines;
    expect(lines[0]).toEqual({
      id: "AGV-1",
      shown: "waiting",
      text: "AGV-1 · loaded pallet-0 → East-In · waiting 6 s for AGV-2",
    });
    expect(lines.map((l) => l.id)).toEqual(["AGV-1", "AGV-2", "AGV-3"]);
    expect(lines[2]!.text).toBe("AGV-3 · empty → West · picking up");
    expect(lines[1]!.text).toBe("AGV-2 · loaded pallet-50 → West-In · moving");
  });
  it("counts every state in a group heading", () => {
    expect(group(model).counts).toEqual({
      stranded: 0,
      waiting: 1,
      moving: 1,
      working: 1,
      idle: 0,
      charging: 0,
      resting: 0,
      unknown: 0,
    });
    expect(group(model).hidden).toBe(0);
  });
  it("sums the traffic", () => {
    expect(overview(model, none).traffic).toBe("1 waiting · longest 6 s · waits 2 · stuck 0 · deadlocks 0");
  });
  it("narrows by the waiting-only switch and by a case-insensitive filter of the text", () => {
    expect(group(model, "tuggers", { filter: "", waitingOnly: true }).lines.map((l) => l.id)).toEqual(["AGV-1"]);
    expect(group(model, "tuggers", { filter: "PICKING UP", waitingOnly: false }).lines.map((l) => l.id)).toEqual(["AGV-3"]);
    expect(group(model, "tuggers", { filter: "east", waitingOnly: false }).lines.map((l) => l.id)).toEqual(["AGV-1"]);
    expect(group(model, "tuggers", { filter: "zzz", waitingOnly: false })).toMatchObject({ lines: [], hidden: 0 });
    // the counts describe the fleet, not the filter
    expect(group(model, "tuggers", { filter: "zzz", waitingOnly: false }).counts.waiting).toBe(1);
  });
  it("counts the missions of the vehicles by mission state", () => {
    expect(overview(model, none).goods.counts).toEqual({ loaded_travel: 2, picking_up: 1 });
  });
  it("lists the facilities in id order, a buffer with its fill and its pallets per SKU", () => {
    expect(overview(model, none).facilities).toEqual([
      { id: "East", shown: null, text: "East · 50 / 50 · crate 50" },
      { id: "East-In", shown: null, text: "East-In · 0 / 50" },
      { id: "Siding", shown: null, text: "Siding · 0 / 3" },
      { id: "West", shown: null, text: "West · 50 / 50 · crate 50" },
      { id: "West-In", shown: null, text: "West-In · 0 / 50" },
    ]);
  });
  it("writes a vehicle without a pallet as empty, and leaves out a mission that is over", () => {
    const over = (v: VehicleItem): VehicleItem => ({ ...v, mission: { ...v.mission!, state: "concluded" } });
    const vehicles = model.vehicles.map((v) => (v.id === "AGV-2" ? over(v) : v));
    const changed = overview({ ...model, vehicles }, none);
    expect(changed.goods.counts).toEqual({ loaded_travel: 1, picking_up: 1 });
    expect(changed.vehicles[0]!.lines[2]!.text).toBe("AGV-3 · empty → West · picking up");
  });
});

describe("other frames", () => {
  it("reports no waits on a bare layout", () => {
    expect(overview(mapOf("bare-layout"), none).traffic).toBe("0 waiting · longest 0 s");
  });
  it("gives two fleets two groups", () => {
    const groups = overview(mapOf("two-fleets"), none).vehicles;
    expect(groups).toHaveLength(2);
    expect(groups.map((g) => g.fleet)).toEqual([...mapOf("two-fleets").fleets]);
  });
  it("puts a vehicle without a fleet in a group named by the empty string", () => {
    const model = mapOf("corridor-wait");
    const vehicles = model.vehicles.map((v) => (v.id === "AGV-3" ? { ...v, fleet: null } : v));
    const groups = overview({ ...model, vehicles }, none).vehicles;
    expect(groups.map((g) => g.fleet)).toEqual(["tuggers", ""]);
    expect(groups[1]!.lines.map((l) => l.id)).toEqual(["AGV-3"]);
    expect(groups[1]!.counts.working).toBe(1);
  });
  it("lists a buffer without a recorded capacity by its label alone", () => {
    const frame = loadFrame("corridor-wait");
    const state = { ...frame.state, East: { ...frame.state["East"]!, capacity: null } };
    expect(overview(mapOf("corridor-wait", { ...frame, state }), none).facilities[0]!.text).toBe("East");
  });
  it("lists the SKUs of a buffer in natural order", () => {
    expect(overview(mapOf("sprites"), none).facilities.find((l) => l.id === "Store")!.text).toBe(
      "Store · 3 / 5 · bolts 1, nuts 1, washers 1",
    );
  });
  it("writes the load of a 0.18.0 recording, and no mission; its warehouses are not facilities", () => {
    const value = overview(mapOf("frozen", loadFrozen()), none);
    // the goal is the route's destination node: no facility of the map is bound to it
    expect(value.vehicles[0]!.lines.map((l) => l.text)).toEqual([
      "AGV-1 · loaded, 1 crate → E · waiting 6 s for AGV-2",
      "AGV-2 · loaded, 1 crate → W · moving",
      "AGV-3 · loaded, 1 crate · loading",
    ]);
    expect(value.goods).toEqual({ counts: {}, requests: [] });
    expect(value.facilities).toEqual([{ id: "Siding", shown: null, text: "Siding · 0 / 3" }]);
  });
});

describe("order inside a group", () => {
  const base = mapOf("corridor-wait");
  it("puts stranded first, then waiting by longest wait, then the others by natural id", () => {
    const wait = (since: number) => ({ since, node: "D", resources: [], blockers: [] });
    const model = copies(base, 5, (i) => [
      { shown: "moving" as const, doing: "moving" },
      { shown: "waiting" as const, doing: "waiting 3 s", wait: wait(base.time - 3) },
      { shown: "stranded" as const, doing: "stranded" },
      { shown: "waiting" as const, doing: "waiting 9 s", wait: wait(base.time - 9) },
      { shown: "idle" as const, doing: "idle" },
    ][i]!);
    expect(group({ ...model, time: base.time }, "tuggers").lines.map((l) => l.id)).toEqual(["V-2", "V-3", "V-1", "V-0", "V-4"]);
  });
  it("compares ids naturally", () => {
    const model = copies(base, 12);
    const ids = group(model).lines.map((l) => l.id);
    expect(ids.slice(0, 4)).toEqual(["V-0", "V-1", "V-2", "V-3"]);
    expect(ids.indexOf("V-2")).toBeLessThan(ids.indexOf("V-10"));
  });
});

describe("caps", () => {
  const base = mapOf("corridor-wait");
  it("caps a group at 200 lines and says how many are hidden", () => {
    const g = group(copies(base, 250));
    expect(g.lines).toHaveLength(200);
    expect(g.hidden).toBe(50);
    expect(g.counts.working).toBe(250);
  });
  it("takes a smaller cap and counts the hidden after the filter", () => {
    const model = copies(base, 20);
    const g = group(model, "tuggers", { filter: "V-1", waitingOnly: false, cap: 5 });
    // V-1 and V-10 .. V-19 match: 11 lines, 5 shown
    expect(g.lines).toHaveLength(5);
    expect(g.hidden).toBe(6);
  });
});

describe("names and keys", () => {
  const frame = loadFrame("corridor-wait");
  it("names vehicles and facilities by their labels in every line", () => {
    const state = {
      ...frame.state,
      "East-In": { ...frame.state["East-In"]!, label: "East dock" },
      "AGV-2": { ...frame.state["AGV-2"]!, label: "Tugger two" },
    };
    const value = overview(mapOf("corridor-wait", { ...frame, state }), none);
    expect(value.vehicles[0]!.lines[0]!.text).toBe("AGV-1 · loaded pallet-0 → East dock · waiting 6 s for Tugger two");
    expect(value.facilities.map((l) => l.text)).toContain("East dock · 0 / 50");
  });
  it("counts mission states named like members of Object.prototype", () => {
    const model = mapOf("corridor-wait");
    const vehicles = model.vehicles.map((v, i) => ({ ...v, mission: { ...v.mission!, state: ["constructor", "__proto__", "x"][i]! } }));
    const counts = overview({ ...model, vehicles }, none).goods.counts;
    expect(Object.keys(counts).sort()).toEqual(["__proto__", "constructor", "x"]);
    expect(counts["constructor"]).toBe(1);
    expect(counts["__proto__"]).toBe(1);
  });
});

describe("transport requests nobody has taken (W64)", () => {
  /** The corridor frame with a coordinator that records these open requests; a request a vehicle took is closed and absent. */
  const withRequests = (requests: unknown, kind = "coordinator"): MapModel => {
    const frame = loadFrame("corridor-wait");
    const state = { ...frame.state, "coordinator-0": { $kind: kind, label: "coordinator", requests } };
    return mapOf("corridor-wait", { ...frame, state });
  };
  it("lists one line per open request, in natural order of id, beside the counts of the missions under way", () => {
    // three requests were opened and request-3 was taken: its mission is under way, so it is no longer recorded
    const value = overview(withRequests(["request-10", "request-4", "request-2"]), none);
    expect(value.goods.requests).toEqual([
      { id: "request-2", shown: null, text: "request-2 · waiting for a vehicle" },
      { id: "request-4", shown: null, text: "request-4 · waiting for a vehicle" },
      { id: "request-10", shown: null, text: "request-10 · waiting for a vehicle" },
    ]);
    expect(value.goods.counts).toEqual({ loaded_travel: 2, picking_up: 1 });
  });
  it("reads a plant's coordinator (W100) as it reads a generic one", () => {
    const value = overview(withRequests(["request-7"], "plant_coordinator"), none);
    expect(value.goods.requests.map((l) => l.id)).toEqual(["request-7"]);
  });
  it("shows no line for a coordinator without open requests, and ignores a value that is not a list of ids", () => {
    expect(overview(withRequests([]), none).goods.requests).toEqual([]);
    expect(overview(withRequests(null), none).goods.requests).toEqual([]);
    expect(overview(withRequests(["request-1", 7, "request-1"]), none).goods.requests.map((l) => l.id)).toEqual(["request-1"]);
  });
  it("shows none for a frame without a coordinator, for a 0.18.0 recording, and for an entity of another kind", () => {
    const frame = loadFrame("corridor-wait");
    const state = Object.fromEntries(Object.entries(frame.state).filter(([, f]) => f["$kind"] !== "coordinator"));
    expect(overview(mapOf("corridor-wait", { ...frame, state }), none).goods.requests).toEqual([]);
    expect(overview(mapOf("frozen", loadFrozen()), none).goods.requests).toEqual([]);
    expect(overview(withRequests(["request-1"], "fleet"), none).goods.requests).toEqual([]);
  });
  it("reads the requests of the fixtures that record some", () => {
    expect(overview(mapOf("corridor-wait"), none).goods.requests.map((l) => l.id)).toEqual(["request-3", "request-4"]);
    expect(overview(mapOf("intermediate-moving"), none).goods.requests.map((l) => l.id)).toEqual(["request-3", "request-4", "request-5"]);
    expect(overview(mapOf("corridor-idle"), none).goods.requests).toEqual([]);
  });
});

describe("the holders of warehouse-sprites", () => {
  const frame = loadFrame("warehouse-sprites");
  const model = mapOf("warehouse-sprites", frame);
  const text = (id: string, state = frame.state) => overview(model, none, state).facilities.find((l) => l.id === id)!.text;
  it("writes a line for each new kind, in natural id order", () => {
    expect(text("R1")).toBe("R1 · 4 / 24 occupied · 1 reserved · 1 leaving");
    expect(text("SA1")).toBe("SA1 · 2 / 6 occupied · 1 reserved");
    expect(text("D1")).toBe("D1 · no truck");
    expect(text("D2")).toBe("D2 · T1 4 / 6 loaded · A9 inside");
    expect(text("S1")).toBe("S1 · P-7 (A)");
    expect(text("S2")).toBe("S2 · free · 1 reserved");
    expect(text("L1")).toBe("L1 · producing A · batch b-1");
    expect(text("L2")).toBe("L2 · awaiting pickup · P-20 (B)");
    expect(text("L3")).toBe("L3 · free");
    expect(text("B1")).toBe("B1 · 3 / 5 · A 2, B 1");
    const ids = overview(model, none, frame.state).facilities.map((l) => l.id);
    expect(ids).toEqual([...ids].sort((a, b) => a.localeCompare(b, "en", { numeric: true })));
  });
  it("leaves the hostile label of a rack as text, unchanged", () => {
    expect(text("R2")).toBe("</script><img src=x onerror=alert(1)> · 0 / 3 occupied");
  });
  it("writes a stand from the fill alone when it gets no state", () => {
    expect(overview(model, none).facilities.find((l) => l.id === "S1")!.text).toBe("S1 · occupied");
    expect(overview(model, none).facilities.find((l) => l.id === "L2")!.text).toBe("L2 · awaiting pickup");
  });
  it("leaves a truck's loaded count out when its fill is not known", () => {
    const state = { ...frame.state, T1: { ...frame.state["T1"]!, capacity: null } };
    const changed = mapOf("warehouse-sprites", { ...frame, state });
    expect(overview(changed, none, state).facilities.find((l) => l.id === "D2")!.text).toBe("D2 · T1 · A9 inside");
  });
});
