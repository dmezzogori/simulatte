import { readdirSync } from "node:fs";
import { expect, it } from "vitest";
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
  "components",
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

it("keeps the frozen frame of 0.18.0, with its warehouses, orders and vehicle states", () => {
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
