import { describe, expect, it } from "vitest";
import { Projector } from "../src/project";
import { loadFrame } from "./fixtures";

const frame = loadFrame("plant-passing");
const map = new Projector(frame.initialState ?? frame.state).project(frame).map!;
const vehicle = (id: string) => map.vehicles.find((v) => v.id === id)!;

describe("plant-passing", () => {
  const up = vehicle("AB-3"),
    down = vehicle("AB-2");
  it("has two vehicles under way in opposite directions on one arc of a backbone, which is two-lane", () => {
    expect([up.arc, down.arc]).toEqual([
      { from: "A:1", to: "A:2" },
      { from: "A:2", to: "A:1" },
    ]);
    expect(map.strips.find((s) => s.id === "A:1~A:2")).toMatchObject({ passing: true, width: 2 * map.laneWidth });
  });
  it("draws them one lane width apart across the arc, each in the right-hand lane of its direction", () => {
    expect(up.drawn.heading).toBeCloseTo(Math.PI / 2, 12);
    expect(down.drawn.heading).toBeCloseTo(-Math.PI / 2, 12);
    // the arc is vertical: the lanes differ in x, the right-hand lane of the way up being the east one
    expect(up.drawn.x - down.drawn.x).toBeCloseTo(map.laneWidth, 12);
    expect(up.drawn.x - up.x).toBeCloseTo(map.laneWidth / 2, 12);
    expect(down.drawn.x - down.x).toBeCloseTo(-map.laneWidth / 2, 12);
    expect(up.drawn.y).toBeCloseTo(up.y, 12);
    expect(down.drawn.y).toBeCloseTo(down.y, 12);
  });
});
