import { describe, expect, it } from "vitest";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import type { MapModel, Shown, VehicleItem } from "../src/map/model";
import { describe as describeEntity } from "../src/map/describe";
import { overview } from "../src/map/overview";
import { loadFrame } from "./fixtures";

// The eight vehicle states of W19 and the states of a mission, on a hand-built frame: one vehicle per row of the
// table of plan 1c, Task 17, on the corridor's layout, with its buffers as the holders of the missions.

type Fields = Record<string, unknown>;
interface Row {
  id: string;
  state: string;
  /** The mission's state; no mission when absent. */
  mission?: string;
  pallet?: string;
  wait?: boolean;
  moving?: boolean;
  load?: Record<string, number>;
  shown: Shown;
  doing: string;
  loaded: boolean;
  goal: string | null;
}

const ROWS: Row[] = [
  { id: "V-01", state: "STRANDED", shown: "stranded", doing: "stranded", loaded: false, goal: null },
  {
    id: "V-02",
    state: "TRAFFIC_WAIT",
    wait: true,
    mission: "loaded_travel",
    pallet: "pallet-2",
    shown: "waiting",
    doing: "waiting 3 s",
    loaded: true,
    goal: "East-In",
  },
  { id: "V-03", state: "LOADED_TRAVEL", moving: true, mission: "loaded_travel", pallet: "pallet-3", shown: "moving", doing: "moving", loaded: true, goal: "East-In" },
  { id: "V-04", state: "UNLOADED_TRAVEL", moving: true, mission: "unloaded_travel", shown: "moving", doing: "moving", loaded: false, goal: "West" },
  { id: "V-05", state: "SERVICE", mission: "picking_up", shown: "working", doing: "picking up", loaded: false, goal: "West" },
  { id: "V-06", state: "SERVICE", mission: "dropping_off", pallet: "pallet-6", shown: "working", doing: "dropping off", loaded: true, goal: "East-In" },
  { id: "V-07", state: "SERVICE", mission: "leaving", shown: "working", doing: "leaving", loaded: false, goal: "East-In" },
  { id: "V-08", state: "SERVICE", mission: "confirmed", shown: "working", doing: "in service", loaded: false, goal: "West" },
  { id: "V-09", state: "SERVICE", shown: "working", doing: "in service", loaded: false, goal: null },
  { id: "V-10", state: "IDLE", shown: "idle", doing: "idle", loaded: false, goal: null },
  { id: "V-11", state: "CHARGING", shown: "charging", doing: "charging", loaded: false, goal: null },
  { id: "V-12", state: "OPERATIONAL_WAIT", mission: "confirmed", shown: "resting", doing: "waiting for service", loaded: false, goal: "West" },
  { id: "V-13", state: "CHARGING_WAIT", shown: "resting", doing: "waiting to charge", loaded: false, goal: null },
  { id: "V-14", state: "TRAFFIC_WAIT", mission: "concluded", shown: "resting", doing: "stopped", loaded: false, goal: null },
  // the names of 0.18.0 recordings keep their rows; a 0.18.0 load makes a vehicle loaded
  { id: "V-15", state: "WAITING_LOAD", load: { crate: 1 }, shown: "working", doing: "loading", loaded: true, goal: null },
  { id: "V-16", state: "TRAVELING_EMPTY", shown: "resting", doing: "stopped", loaded: false, goal: null },
  { id: "V-17", state: "REBOOTING", shown: "unknown", doing: "rebooting", loaded: false, goal: null },
];

function frameOf(): PreparedFrame {
  const base = loadFrame("corridor-wait");
  const template = base.state["AGV-3"]!;
  const motion = base.state["AGV-2"]!["motion"];
  const state: Record<string, Fields> = {};
  for (const [id, fields] of Object.entries(base.state)) if (fields["$kind"] !== "agv") state[id] = fields;
  for (const [i, row] of ROWS.entries())
    state[row.id] = {
      ...template,
      label: row.id,
      node: "M1",
      state: row.state,
      route: null,
      wait: row.wait ? { since: base.time - 3, node: "C", resources: ["C"], blockers: [] } : null,
      motion: row.moving ? motion : null,
      load: row.load ?? null,
      pallet: row.pallet ?? null,
      mission:
        row.mission === undefined
          ? null
          : { id: `mission-${i}`, pallet: row.pallet ?? `pallet-${i}`, origin: `West/${i}`, destination: `East-In/${i}`, state: row.mission },
    };
  return { ...base, state, initialState: state };
}

const frame = frameOf();
const map: MapModel = new Projector(frame.state).project(frame).map!;
const vehicle = (id: string): VehicleItem => map.vehicles.find((v) => v.id === id)!;

describe("the vehicle table (W19)", () => {
  it.each(ROWS)("$id in $state shows $shown, doing $doing", (row) => {
    expect(vehicle(row.id)).toMatchObject({ shown: row.shown, doing: row.doing, loaded: row.loaded, goal: row.goal });
  });
  it("writes each vehicle's Overview line from its pallet, its goal and what it does", () => {
    const lines = new Map(overview(map, { filter: "", waitingOnly: false }).vehicles[0]!.lines.map((l) => [l.id, l.text]));
    expect(lines.get("V-02")).toBe("V-02 · loaded pallet-2 → East-In · waiting 3 s");
    expect(lines.get("V-03")).toBe("V-03 · loaded pallet-3 → East-In · moving");
    expect(lines.get("V-05")).toBe("V-05 · empty → West · picking up");
    expect(lines.get("V-06")).toBe("V-06 · loaded pallet-6 → East-In · dropping off");
    expect(lines.get("V-07")).toBe("V-07 · empty → East-In · leaving");
    expect(lines.get("V-09")).toBe("V-09 · empty · in service");
    expect(lines.get("V-12")).toBe("V-12 · empty → West · waiting for service");
    expect(lines.get("V-14")).toBe("V-14 · empty · stopped");
    expect(lines.get("V-15")).toBe("V-15 · loaded, 1 crate · loading");
    expect(lines.size).toBe(ROWS.length);
  });
  it("writes the detail's second line: the pallet or Empty, then the mission with refs to its holders", () => {
    const second = (id: string) => describeEntity(map, frame.state, id)![1];
    expect(second("V-02")).toEqual({
      text: "Pallet pallet-2 · mission mission-1 (loaded_travel), West/1 → East-In/1",
      refs: ["West", "East-In"],
    });
    expect(second("V-05")).toEqual({
      text: "Empty · mission mission-4 (picking_up), West/4 → East-In/4",
      refs: ["West", "East-In"],
    });
    expect(second("V-10")).toEqual({ text: "Empty" });
    expect(second("V-14")).toEqual({
      text: "Empty · mission mission-13 (concluded), West/13 → East-In/13",
      refs: ["West", "East-In"],
    });
    expect(second("V-15")).toEqual({ text: "Load 1 crate" });
  });
  it("counts the shown states in the group heading", () => {
    expect(overview(map, { filter: "", waitingOnly: false }).vehicles[0]!.counts).toEqual({
      stranded: 1,
      waiting: 1,
      moving: 2,
      working: 6,
      idle: 1,
      charging: 1,
      resting: 4,
      unknown: 1,
    });
  });
  it("takes a mission with a field missing or not a string as no mission", () => {
    const broken = { ...frame.state["V-05"]!, mission: { id: "m", pallet: "p", origin: "West/0", state: "picking_up" } };
    const odd = { ...frame.state["V-06"]!, mission: { ...(frame.state["V-06"]!["mission"] as Fields), state: 3 } };
    const state = { ...frame.state, "V-05": broken, "V-06": odd };
    const model = new Projector(state).project({ ...frame, state }).map!;
    expect(model.vehicles.find((v) => v.id === "V-05")).toMatchObject({ mission: null, doing: "in service", goal: null });
    expect(model.vehicles.find((v) => v.id === "V-06")).toMatchObject({ mission: null, loaded: true, goal: null });
  });
});
