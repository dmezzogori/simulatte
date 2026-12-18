import { readdirSync } from "node:fs";
import { expect, it } from "vitest";
import { Projector } from "../src/project";
import { loadFrame, loadFrozen } from "./fixtures";

const NAMES = [
  "corridor-wait",
  "corridor-idle",
  "advanced-charging",
  "simple-moving",
  "intermediate-moving",
  "two-fleets",
  "bare-layout",
  "production",
  "no-layout",
  "sprites",
  "warehouse-sprites",
  "components",
  "plant",
  "plant-yard",
  "plant-passing",
];

it("has exactly the documented fixtures", () => {
  const files = readdirSync(new URL("../../../fixtures/map/", import.meta.url))
    .filter((file) => file.endsWith(".json"))
    .map((file) => file.slice(0, -".json".length));
  expect(files.sort()).toEqual([...NAMES].sort());
});

it.each(NAMES)("loads %s", (name) => {
  const frame = loadFrame(name);
  expect(Object.keys(frame.state).length).toBeGreaterThan(0);
  expect(frame.initialState).not.toBeNull();
  expect(frame.cursor).toHaveLength(2);
  expect(frame.mode).toBe("continuous");
  expect(frame.crossingsComplete).toBe(true);
  if (name === "no-layout") expect(frame.layout).toBeNull();
  else expect(frame.layout).not.toBeNull();
});

it("records the wait of AGV-1 in corridor-wait", () => {
  const agv = loadFrame("corridor-wait").state["AGV-1"] as { wait: { blockers: string[] } };
  expect(agv.wait.blockers).toEqual(["AGV-2"]);
});

it("keeps the frozen frame of an older version, with its warehouses, orders and vehicle states", () => {
  const frame = loadFrozen();
  const kinds = Object.values(frame.state).map((f) => f["$kind"]);
  expect(kinds.filter((k) => k === "warehouse")).toHaveLength(2);
  expect(kinds.filter((k) => k === "order")).toHaveLength(5);
  expect(frame.state["AGV-3"]).toMatchObject({ state: "WAITING_LOAD", load: { crate: 1 }, order: "order-2" });
  expect(frame.state["AGV-1"]).not.toHaveProperty("pallet");
  expect(frame).toMatchObject({ time: 128, cursor: expect.any(Array) });
});

it("gives bare-layout no wait key", () => {
  expect(loadFrame("bare-layout").state["AGV-1"]).not.toHaveProperty("wait");
});

it("projects every vehicle of warehouse-sprites by the rules of the vehicle table", () => {
  const frame = loadFrame("warehouse-sprites");
  const map = new Projector(frame.state).project(frame).map!;
  const vehicles = new Map(map.vehicles.map((v) => [v.id, v]));
  expect([...vehicles.keys()].sort()).toEqual(["A10", "A11", "A12", "A13", "A14", "A15", "A16", "A9"]);
  const shown = (id: string) => {
    const v = vehicles.get(id)!;
    return { shown: v.shown, doing: v.doing, loaded: v.loaded, pallet: v.pallet, mission: v.mission?.id ?? null };
  };
  expect(shown("A9")).toEqual({ shown: "working", doing: "leaving", loaded: false, pallet: null, mission: "m-9" });
  expect(shown("A10")).toEqual({ shown: "moving", doing: "moving", loaded: true, pallet: "P-30", mission: "m-1" });
  expect(shown("A11")).toMatchObject({ loaded: false, pallet: null, mission: "m-2" });
  expect(shown("A12")).toEqual({ shown: "working", doing: "picking up", loaded: false, pallet: null, mission: "m-3" });
  expect(shown("A13")).toEqual({ shown: "resting", doing: "waiting to charge", loaded: false, pallet: null, mission: null });
  expect(shown("A14")).toEqual({ shown: "resting", doing: "waiting for service", loaded: false, pallet: null, mission: null });
  expect(shown("A15")).toMatchObject({ shown: "waiting", loaded: false, mission: null });
  expect(shown("A16")).toEqual({ shown: "idle", doing: "idle", loaded: false, pallet: null, mission: null });
});

it("gives warehouse-sprites a truck in the state only, and the lines free at the start", () => {
  const frame = loadFrame("warehouse-sprites");
  expect(frame.state["T1"]).toMatchObject({ $kind: "truck", dock: "D2", inside: "A9" });
  expect(frame.initialState).not.toHaveProperty("T1");
  expect(frame.state["D2"]).toMatchObject({ truck: "T1" });
  expect(frame.initialState!["D2"]).toMatchObject({ truck: null });
  for (const line of ["L1", "L2", "L3"]) expect(frame.initialState![line]).toMatchObject({ state: "free", batch: null });
});
