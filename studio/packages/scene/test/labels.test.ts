import { describe, expect, it } from "vitest";
import { MAP_LABEL_CHARS, clipLabel, vehicleText } from "../src/draw/vehicle";
import { edit, loadFrame, mapOf, vehicle } from "./fixtures";

const LONG = "x".repeat(500);
const corridor = loadFrame("corridor-wait");
const length = (text: string): number => [...text].length;

describe("map labels", () => {
  it("clip to the clip length, the last character an ellipsis", () => {
    expect(clipLabel("AGV-1")).toBe("AGV-1");
    expect(length(clipLabel(LONG))).toBe(MAP_LABEL_CHARS);
    expect(clipLabel(LONG).endsWith("…")).toBe(true);
  });
  it("clip the whole line of a vehicle whose goal id is 500 characters", () => {
    // the holder of its mission's destination, which is not in the frame: named by its id
    const frame = edit(corridor, "AGV-2", {
      mission: { ...(corridor.state["AGV-2"]!["mission"] as Record<string, unknown>), destination: `${LONG}/0` },
    });
    const agv = vehicle(mapOf(frame), "AGV-2");
    expect(agv.line).toContain(LONG);
    expect(length(vehicleText(agv, "true"))).toBeLessThanOrEqual(MAP_LABEL_CHARS);
  });
  it("clip the whole line of a vehicle whose blocker id is 500 characters", () => {
    const frame = edit(corridor, "AGV-1", {
      wait: { ...(corridor.state["AGV-1"]!["wait"] as Record<string, unknown>), blockers: [LONG] },
    });
    const agv = vehicle(mapOf(frame), "AGV-1");
    expect(agv.line).toContain(LONG);
    expect(length(vehicleText(agv, "true"))).toBeLessThanOrEqual(MAP_LABEL_CHARS);
  });
  it("clip the short label: the trailing digits of an id can be long", () => {
    const agv = vehicle(mapOf(corridor), "AGV-1");
    expect(vehicleText(agv, "symbol")).toBe("1");
    expect(length(vehicleText({ ...agv, short: "9".repeat(500) }, "symbol"))).toBe(MAP_LABEL_CHARS);
  });
});
