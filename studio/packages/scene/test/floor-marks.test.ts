import { describe, expect, it } from "vitest";
import type { Graphics } from "pixi.js";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector } from "../src/project";
import { detailAt, floorMarksAt, type MapModel, type Strip } from "../src/map/model";
import { drawFloor } from "../src/draw/floor";
import { loadFrame } from "./fixtures";

const mapOf = (name: string): MapModel => {
  const frame: PreparedFrame = loadFrame(name);
  return new Projector(frame.initialState ?? frame.state).project(frame).map!;
};

describe("the floor's reading aids", () => {
  it("begin at true size and with a metre as long as a vehicle symbol: 2 m vehicles are at true size from 11 px/m", () => {
    const plant = mapOf("plant");
    expect(plant.threshold).toBeCloseTo(11, 9);
    for (const [scale, detail, marks] of [
      [10.9, "symbol", false],
      [17, "true", false],
      [21.9, "true", false],
      [22, "true", true],
      [30, "true", true],
    ] as const) {
      expect(detailAt(plant, scale), `${scale} detail`).toBe(detail);
      expect(floorMarksAt(plant, scale), `${scale} marks`).toBe(marks);
    }
  });
  it("begin where true size does with vehicles of 1 m or less: nothing changes for them", () => {
    const bare = mapOf("bare-layout");
    expect(bare.threshold).toBeCloseTo(22, 9);
    for (const scale of [10, 21.9, 22, 30]) expect(floorMarksAt(bare, scale), `${scale}`).toBe(detailAt(bare, scale) === "true");
    expect(floorMarksAt(bare, 21.9)).toBe(false);
    expect(floorMarksAt(bare, 22)).toBe(true);
    const small = { ...bare, threshold: 11 / 2 };
    expect(floorMarksAt(small, 21.9)).toBe(false);
    expect(floorMarksAt(small, 22)).toBe(true);
  });

  /** The number of strokes begun on a two-way strip of 10 m: the strip's line, then its two chevrons. */
  const strokes = (marks: boolean | undefined): number => {
    const strip: Strip = { id: "a~b", a: { x: 0, y: 0 }, b: { x: 10, y: 0 }, width: 1, oneWay: false, passing: false, held: false };
    let moves = 0;
    const g = {
      moveTo: () => (moves++, g),
      lineTo: () => g,
      stroke: () => g,
    };
    drawFloor(g as unknown as Graphics, [strip], 30, "true", ...(marks === undefined ? [] : [marks]));
    return moves;
  };
  it("mark a two-way strip with a chevron at each end only when asked, and at true size by default", () => {
    expect(strokes(false)).toBe(1);
    expect(strokes(true)).toBe(3);
    expect(strokes(undefined)).toBe(3);
  });
});
