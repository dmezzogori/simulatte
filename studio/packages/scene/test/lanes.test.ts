import { describe, expect, it } from "vitest";
import { lanePlaces, type Drawn, type LaneVehicle } from "../src/map/lanes";
import type { StaticStrip } from "../src/map/model";

const LANE = 1.12;
const HALF = LANE / 2;
const UP = Math.PI / 2;

const strip = (id: string, a: [number, number], b: [number, number], passing: boolean): StaticStrip => ({
  id,
  a: { x: a[0], y: a[1] },
  b: { x: b[0], y: b[1] },
  width: passing ? 2 * LANE : LANE,
  oneWay: false,
  passing,
});
/** A passing strip from C:4 up to C:5, and a side arc from D0 to C:4. */
const STRIPS = [strip("C:4~C:5", [0, 0], [0, 0.8], true), strip("C:4~D0", [2.5, 0], [0, 0], false)];

/** A vehicle standing on C:4, heading up, with no route. */
const standing = (id: string, over: Partial<LaneVehicle> = {}): LaneVehicle => ({
  id,
  x: 0,
  y: 0,
  heading: UP,
  headingKnown: true,
  arc: null,
  node: "C:4",
  route: null,
  ...over,
});
const route = (...nodes: string[]) => ({ nodes, destination: nodes.at(-1)!, reason: "travel" });
const placesOf = (vehicles: LaneVehicle[], strips: StaticStrip[] = STRIPS) => lanePlaces(vehicles, strips, LANE);
/** The place is the expected one, to rounding: a shift along a heading of π/2 has a cosine that is not exactly 0. */
const expectPlace = (place: Drawn, x: number, y: number, heading: number) => {
  expect(place.x).toBeCloseTo(x, 12);
  expect(place.y).toBeCloseTo(y, 12);
  expect(place.heading).toBeCloseTo(heading, 12);
};
const drawn = (vehicle: LaneVehicle, strips: StaticStrip[] = STRIPS) => placesOf([vehicle], strips).get(vehicle.id)!;

describe("a vehicle under way", () => {
  const up = standing("A", { y: 0.4, node: null, arc: { from: "C:4", to: "C:5" } });
  const down = standing("B", { y: 0.4, heading: -UP, node: null, arc: { from: "C:5", to: "C:4" } });
  it("is drawn half a lane to the right of its direction, whichever way it goes", () => {
    expect(drawn(up).x).toBeCloseTo(HALF, 12);
    expect(drawn(down).x).toBeCloseTo(-HALF, 12);
    expect(drawn(up).x - drawn(down).x).toBeCloseTo(LANE, 12);
    expect(drawn(up).y).toBeCloseTo(0.4, 12);
    expect(drawn(down).y).toBeCloseTo(0.4, 12);
    expect(drawn(up).heading).toBe(UP);
  });
  it("is not moved on an arc that does not pass", () => {
    const side = standing("A", { x: 1.5, heading: Math.PI, node: null, arc: { from: "D0", to: "C:4" } });
    expect(drawn(side)).toEqual({ x: 1.5, y: 0, heading: Math.PI });
  });
  it("is not moved by a layout without passing strips", () => {
    expect(drawn(up, [strip("C:4~C:5", [0, 0], [0, 0.8], false)])).toEqual({ x: 0, y: 0.4, heading: UP });
  });
  it("does not move a vehicle at rest that stands across the strip where it passes, and joins no group", () => {
    const places = placesOf([
      standing("A", { heading: Math.PI }),
      standing("B", { arc: { from: "C:4", to: "C:5" } }),
    ]);
    expect(places.get("A")).toEqual({ x: 0, y: 0, heading: Math.PI });
    expect(places.get("B")!.x).toBeCloseTo(HALF, 12);
  });
});

describe("a vehicle at rest on a node of a passing strip", () => {
  it("is drawn in the right-hand lane when its heading is along the strip", () => {
    expectPlace(drawn(standing("A")), HALF, 0, UP);
    const down = drawn(standing("A", { y: 0.8, node: "C:5", heading: -UP }));
    expect(down.x).toBeCloseTo(-HALF, 12);
  });
  it("is drawn turned and shifted when it leaves along the strip from a side leg", () => {
    const side = standing("A", { heading: Math.PI, route: route("D0", "C:4", "C:5") });
    expectPlace(drawn(side), HALF, 0, UP);
  });
  it("is drawn turned when it came along the strip and goes back", () => {
    const back = standing("A", { y: 0.8, node: "C:5", route: route("C:4", "C:5", "C:4") });
    const place = drawn(back);
    expect(place.heading).toBeCloseTo(-UP, 12);
    expect(place.x).toBeCloseTo(-HALF, 12);
    expect(place.y).toBe(0.8);
  });
  it("has no next leg when its node occurs twice in its route: the recorded heading decides", () => {
    // C:4 is the first and the last node, so its first occurrence says nothing of where the vehicle is
    const back = standing("A", { heading: -UP, route: route("C:4", "C:5", "C:4") });
    expectPlace(drawn(back), -HALF, 0, -UP);
    const across = standing("A", { heading: Math.PI, route: route("C:4", "C:5", "C:4") });
    expect(drawn(across)).toEqual({ x: 0, y: 0, heading: Math.PI });
  });
  it("is not moved across the strip with a next leg that is not on it, or without a route", () => {
    expect(drawn(standing("A", { heading: Math.PI, route: route("D0", "C:4", "D0") }))).toEqual({
      x: 0,
      y: 0,
      heading: Math.PI,
    });
    expect(drawn(standing("A", { heading: Math.PI }))).toEqual({ x: 0, y: 0, heading: Math.PI });
  });
  it("is not moved without a known heading, unless it leaves along the strip", () => {
    expect(drawn(standing("A", { headingKnown: false, heading: 0 }))).toEqual({ x: 0, y: 0, heading: 0 });
    expectPlace(drawn(standing("A", { headingKnown: false, heading: 0, route: route("C:4", "C:5") })), HALF, 0, UP);
  });
  it("is not moved when the next node of its route is not in the layout, and every value is finite", () => {
    const place = drawn(standing("A", { heading: Math.PI, route: route("D0", "C:4", "nowhere") }));
    expect(place).toEqual({ x: 0, y: 0, heading: Math.PI });
    const lost = drawn(standing("A", { node: "nowhere", route: route("C:4", "nowhere", "C:5") }));
    expect(Object.values(lost).every(Number.isFinite)).toBe(true);
  });
  it("is not moved at a node that is on no passing strip", () => {
    expect(drawn(standing("A", { x: 2.5, node: "D0", heading: 0 }))).toEqual({ x: 2.5, y: 0, heading: 0 });
  });
  it("is shifted perpendicular to a diagonal strip, whichever way it points", () => {
    const h = Math.atan2(4, 3);
    const diagonal = [strip("P~Q", [0, 0], [3, 4], true)];
    const at = (heading: number) => drawn(standing("A", { node: "P", heading }), diagonal);
    const along = at(h),
      against = at(h + Math.PI);
    expect(along.x).toBeCloseTo((Math.sin(h) * LANE) / 2, 12);
    expect(along.y).toBeCloseTo((-Math.cos(h) * LANE) / 2, 12);
    expect(against.x).toBeCloseTo(-along.x, 12);
    expect(against.y).toBeCloseTo(-along.y, 12);
    // parallel means within a millionth of a radian
    expect(at(h + 5e-7).x).not.toBe(0);
    expect(at(h + 1e-4)).toEqual({ x: 0, y: 0, heading: h + 1e-4 });
  });
});

describe("vehicles at rest that would coincide", () => {
  it("are drawn on either side of the line of nodes, the first id in natural order on the left", () => {
    const places = placesOf([standing("AGV-10"), standing("AGV-2")]);
    expect(places.get("AGV-2")!.x).toBeCloseTo(-HALF, 12);
    expect(places.get("AGV-10")!.x).toBeCloseTo(HALF, 12);
    expect(places.get("AGV-2")!.y).toBeCloseTo(0, 12);
    expect(places.get("AGV-2")!.heading).toBe(UP);
  });
  it("are spread evenly over the width of the lanes when there are three", () => {
    const places = placesOf([standing("C"), standing("A"), standing("B")]);
    expect(["A", "B", "C"].map((id) => places.get(id)!.x)).toEqual([-HALF, 0, HALF].map((x) => expect.closeTo(x, 12)));
  });
  it("are spread across the heading of the first, also when they stand across the strip", () => {
    const places = placesOf([standing("B", { heading: Math.PI }), standing("A", { heading: Math.PI })]);
    expect(places.get("A")!.x).toBeCloseTo(0, 12);
    expect(places.get("A")!.y).toBeCloseTo(-HALF, 12);
    expect(places.get("B")!.y).toBeCloseTo(HALF, 12);
  });
  it("are left alone off the strips", () => {
    const at = (id: string) => standing(id, { x: 2.5, node: "D0", heading: 0 });
    const places = placesOf([at("A"), at("B")]);
    expect([places.get("A")!.x, places.get("B")!.x]).toEqual([2.5, 2.5]);
  });
  it("are not changed in their inputs", () => {
    const a = standing("A"),
      before = { ...a };
    placesOf([a, standing("B")]);
    expect(a).toEqual(before);
  });
});
