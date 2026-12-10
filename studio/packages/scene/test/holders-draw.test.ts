import { describe, expect, it } from "vitest";
import type { Graphics } from "pixi.js";
import type { PreparedFrame } from "@simulatte/playback";
import { Projector, type Point } from "../src/project";
import { BAY_PX } from "../src/draw/facility";
import type { DockShape, FacilityItem, LineShape, MapModel, RackShape } from "../src/map/model";
import { boundToSprite, drawBayLines, drawSmall, facilityBox, hitsFacility, lineMark, outputBox } from "../src/draw/facility";
import {
  CELL_MIN_PX,
  OUTLINE_MIN_PX,
  cellsAlong,
  dockBracket,
  drawOutlinedFill,
  drawOutlinedFrame,
  drawTruck,
  drawYardMark,
  mergeFactor,
  YARD_MARK_PX,
  outlinedSignature,
  rackBands,
  rackGroups,
  truckBox,
} from "../src/draw/holders";
import { PALETTE } from "../src/draw/palette";
import { loadFrame } from "./fixtures";

const mapOf = (frame: PreparedFrame): MapModel => {
  const map = new Projector(frame.initialState ?? frame.state).project(frame).map;
  if (!map) throw new Error("no map");
  return map;
};
const item = (map: MapModel, id: string): FacilityItem => {
  const found = map.facilities.find((f) => f.id === id);
  if (!found) throw new Error(`no facility ${id}`);
  return found;
};

/** A stand-in for a Graphics that records the shapes of each path and how it was painted. */
interface Painted {
  kind: "fill" | "stroke";
  style: { color?: number; width?: number; alpha?: number };
  polys: number[][];
  lines: number[][];
}
class Recorder {
  readonly painted: Painted[] = [];
  #polys: number[][] = [];
  #lines: number[][] = [];
  #line: number[] | null = null;
  poly(points: number[]): this {
    this.#polys.push(points);
    return this;
  }
  rect(x: number, y: number, w: number, h: number): this {
    this.#polys.push([x, y, x + w, y, x + w, y + h, x, y + h]);
    return this;
  }
  moveTo(x: number, y: number): this {
    this.#line = [x, y];
    this.#lines.push(this.#line);
    return this;
  }
  lineTo(x: number, y: number): this {
    this.#line!.push(x, y);
    return this;
  }
  fill(style: number | { color?: number; alpha?: number }): this {
    return this.#paint("fill", typeof style === "number" ? { color: style } : style);
  }
  stroke(style: { color?: number; width?: number; alpha?: number }): this {
    return this.#paint("stroke", style);
  }
  #paint(kind: "fill" | "stroke", style: Painted["style"]): this {
    this.painted.push({ kind, style, polys: this.#polys, lines: this.#lines });
    this.#polys = [];
    this.#lines = [];
    this.#line = null;
    return this;
  }
  /** The polygons filled with a colour, as points. */
  filled(color: number): Point[][] {
    return this.painted
      .filter((p) => p.kind === "fill" && p.style.color === color)
      .flatMap((p) => p.polys.map(points));
  }
  outlined(color: number): Point[][] {
    return this.painted
      .filter((p) => p.kind === "stroke" && p.style.color === color)
      .flatMap((p) => p.polys.map(points));
  }
}
const points = (flat: number[]): Point[] => flat.flatMap((_, i) => (i % 2 ? [] : [{ x: flat[i]!, y: flat[i + 1]! }]));
const graphics = (r: Recorder): Graphics => r as unknown as Graphics;
const bounds = (poly: Point[]) => ({
  x0: Math.min(...poly.map((p) => p.x)),
  x1: Math.max(...poly.map((p) => p.x)),
  y0: Math.min(...poly.map((p) => p.y)),
  y1: Math.max(...poly.map((p) => p.y)),
});
const close = (p: Point, x: number, y: number) => {
  expect(p.x).toBeCloseTo(x, 9);
  expect(p.y).toBeCloseTo(y, 9);
};

const map = mapOf(loadFrame("warehouse-sprites"));
const R1 = item(map, "R1"),
  R2 = item(map, "R2"),
  SA1 = item(map, "SA1"),
  D1 = item(map, "D1"),
  D2 = item(map, "D2");
const rack = (i: FacilityItem): RackShape => i.shape as RackShape;

describe("the bands of a rack", () => {
  it("are one per side, from half the aisle to half the aisle and the depth, along the outline", () => {
    const [left, right] = rackBands(R1);
    expect(left).toMatchObject({ side: "left" });
    expect(left!.corners).toEqual([
      { x: -0.625, y: 1.5 },
      { x: 4.375, y: 1.5 },
      { x: 4.375, y: 2.5 },
      { x: -0.625, y: 2.5 },
    ]);
    expect(right).toMatchObject({ side: "right" });
    expect(right!.corners).toEqual([
      { x: -0.625, y: -2.5 },
      { x: 4.375, y: -2.5 },
      { x: 4.375, y: -1.5 },
      { x: -0.625, y: -1.5 },
    ]);
  });

  it("are one for a rack with one side, measured from an aisle line that is depth / 2 off its centre", () => {
    const bands = rackBands(R2);
    expect(bands).toHaveLength(1);
    const expected: [number, number][] = [
      [6.5, -0.625],
      [6.5, 3.125],
      [5.5, 3.125],
      [5.5, -0.625],
    ];
    bands[0]!.corners.forEach((p, i) => close(p, expected[i]![0], expected[i]![1]));
  });

  it("are the whole outline without the constants of P1", () => {
    const bare = { ...R1, shape: { ...rack(R1), bayWidth: null, depth: null, aisleWidth: null } } as FacilityItem;
    const bands = rackBands(bare);
    expect(bands).toHaveLength(1);
    expect(bands[0]!.corners).toEqual([
      { x: -0.625, y: -2.5 },
      { x: 4.375, y: -2.5 },
      { x: 4.375, y: 2.5 },
      { x: -0.625, y: 2.5 },
    ]);
  });

  it("are none for an item that is not a rack", () => {
    expect(rackBands(SA1)).toEqual([]);
  });
});

describe("the groups of a rack", () => {
  it("are single verticals at 8 px per metre", () => {
    const groups = rackGroups(rack(R1), 8);
    expect(groups.map((g) => g.occupied)).toEqual([3, 0, 1, 0]);
    expect(groups.every((g) => g.total === 6 && g.to - g.from === 1)).toBe(true);
  });

  it("merge to hold CELL_MIN_PX at 2 px per metre", () => {
    expect(rackGroups(rack(R1), 2)).toEqual([
      { from: 0, to: 2, occupied: 3, total: 12 },
      { from: 2, to: 4, occupied: 1, total: 12 },
    ]);
  });

  it("are 25 at scale 2 and ten of five at scale 0.5 for a rack of 50 verticals", () => {
    const long: RackShape = { ...rack(R1), verticals: 50, perVertical: new Uint16Array(50), aisle: [] };
    expect(rackGroups(long, 2)).toHaveLength(25);
    const far = rackGroups(long, 0.5);
    expect(far).toHaveLength(10);
    expect(far.every((g) => g.to - g.from === 5)).toBe(true);
    expect(mergeFactor(long, 100)).toBe(1);
    expect(CELL_MIN_PX).toBe(3);
  });

  it("have a last group that is shorter", () => {
    const odd: RackShape = { ...rack(R1), verticals: 7, perVertical: new Uint16Array(7), aisle: [] };
    const groups = rackGroups(odd, 2);
    expect(groups.map((g) => g.to - g.from)).toEqual([2, 2, 2, 1]);
    expect(groups.at(-1)!.total).toBe(6);
  });
});

describe("the cells of a rack", () => {
  // R1's placement is centred at x = 1.875, rotation 0, so a node at x lies at x - 1.875 along the rack
  const withAisle = (xs: (number | null)[], bayWidth: number): [FacilityItem, RackShape] => {
    const shape: RackShape = {
      ...rack(R1),
      bayWidth,
      verticals: xs.length,
      perVertical: new Uint16Array(xs.length),
      aisle: xs.map((x) => (x === null ? null : { x, y: 0 })),
    };
    return [{ ...R1, shape }, shape];
  };
  const ranges = (xs: (number | null)[], bayWidth: number) => cellsAlong(...withAisle(xs, bayWidth));

  it("are a bay centred on each node when the nodes are a bay apart", () => {
    const cells = cellsAlong(R1, rack(R1));
    expect(cells).toEqual([
      { a0: -2.5, a1: -1.25 },
      { a0: -1.25, a1: 0 },
      { a0: 0, a1: 1.25 },
      { a0: 1.25, a1: 2.5 },
    ]);
  });

  it("meet halfway between nodes closer than a bay, in decreasing order too", () => {
    const sorted = (cells: ReturnType<typeof ranges>) =>
      cells.map((c) => [c!.a0, c!.a1]).sort((p, q) => p[0]! - q[0]!);
    for (const xs of [
      [1.875, 2.775, 3.675],
      [3.675, 2.775, 1.875],
    ]) {
      const cells = sorted(ranges(xs, 1.2));
      const expected = [
        [-0.6, 0.45],
        [0.45, 1.35],
        [1.35, 2.4],
      ];
      cells.forEach(([a0, a1], i) => {
        expect(a0).toBeCloseTo(expected[i]![0]!, 9);
        expect(a1).toBeCloseTo(expected[i]![1]!, 9);
      });
    }
  });

  it("do not overlap across a vertical with no node", () => {
    const cells = ranges([0, null, 1.0, 1.5], 1.2);
    expect(cells[1]).toBeNull();
    expect(cells[0]!.a1).toBeCloseTo(-1.375, 9);
    expect(cells[2]!.a0).toBeCloseTo(-1.375, 9);
    expect(cells[2]!.a1).toBeCloseTo(-0.625, 9);
    expect(cells[3]!.a0).toBeCloseTo(-0.625, 9);
  });

  it("keep a bay's merge factor when the nodes are a bay apart up to rounding", () => {
    // 0.3 + 1.2 i is not exact in binary: the gaps come out an ulp below 1.2, and 3 px at 2.5 px per metre is a bay
    const [, shape] = withAisle([0.3, 1.5, 2.7, 3.9], 1.2);
    expect(mergeFactor(shape, 2.5)).toBe(1);
    const [, close] = withAisle([0.3, 1.2, 2.1, 3.0], 1.2);
    expect(mergeFactor(close, 2.5)).toBe(2);
  });
});

describe("the truck of a dock", () => {
  it("is the footprint inset by a tenth of the bed's width on every side", () => {
    const box = truckBox(D2);
    expect(box.hw * 2).toBeCloseTo(13.12, 9);
    expect(box.hh * 2).toBeCloseTo(1.92, 9);
    expect(box.x).toBe(D2.x);
    expect(box.y).toBe(D2.y);
    expect(box.rotation).toBe(D2.rotation);
  });
});

describe("the bracket of a dock", () => {
  it("is open on the side that contains its node", () => {
    const node = map.nodes.find((n) => n.id === "D2n")!;
    const { open, path } = dockBracket(D2, node);
    const [a, b] = open;
    // the node lies on the open side's segment
    const cross = (b.x - a.x) * (node.y - a.y) - (b.y - a.y) * (node.x - a.x);
    const along = (node.x - a.x) * (b.x - a.x) + (node.y - a.y) * (b.y - a.y);
    expect(Math.abs(cross)).toBeLessThan(1e-9);
    expect(along).toBeGreaterThanOrEqual(-1e-9);
    expect(along).toBeLessThanOrEqual((b.x - a.x) ** 2 + (b.y - a.y) ** 2 + 1e-9);
    // the three drawn sides run from one end of the open side to the other
    expect(path).toHaveLength(4);
    close(path[0]!, b.x, b.y);
    close(path[3]!, a.x, a.y);
  });
});

describe("the boxes of the outlined kinds", () => {
  const nodes = new Map(map.nodes.map((n) => [n.id, n]));
  it("are the footprint at both levels, with no fan-out offset", () => {
    for (const scale of [8, 30]) {
      const box = facilityBox(R1, map, nodes, scale, scale >= map.threshold ? "true" : "symbol");
      expect(box).toMatchObject({ x: R1.x, y: R1.y, hw: 2.5, hh: 2.5, rotation: 0 });
    }
  });
  it("are at least OUTLINE_MIN_PX on each side, centred", () => {
    const box = facilityBox(R1, map, nodes, 0.5, "symbol");
    expect(box.hw * 2 * 0.5).toBeCloseTo(OUTLINE_MIN_PX, 9);
    expect(box.hh * 2 * 0.5).toBeCloseTo(OUTLINE_MIN_PX, 9);
    expect(box).toMatchObject({ x: R1.x, y: R1.y });
    // 2 px outside the true outline (2.5 px wide there) is inside, 5 px outside is not
    const px = 1 / 0.5;
    expect(hitsFacility(box, { x: R1.x + 2.5 + 2 * px, y: R1.y })).toBe(true);
    expect(hitsFacility(box, { x: R1.x + 2.5 + 5 * px, y: R1.y })).toBe(false);
  });
  it("leave their nodes drawn at true size; the small kinds' nodes are covered", () => {
    const sprites = map.facilities.filter((f) => ["rack", "staging_area", "dock", "buffer"].includes(f.kind));
    const covered = boundToSprite(sprites);
    for (const f of [R1, SA1, D2]) {
      expect(f.nodes.length).toBeGreaterThan(0);
      for (const id of f.nodes) expect(covered.has(id), `${f.id} ${id}`).toBe(false);
    }
    expect(covered.has("B1n")).toBe(true);
  });
});

describe("the signature of the static layer", () => {
  it("holds ids, a rack's merge factor and a dock's size, and none of the slots", () => {
    expect(outlinedSignature([R1, D2, SA1], 2)).toEqual([["R1", 2], ["D2", 13.6, 2.4], ["SA1"]]);
    const big = { ...R1, shape: { ...rack(R1), verticals: 2000, perVertical: new Uint16Array(2000), aisle: [] } } as FacilityItem;
    expect(JSON.stringify(outlinedSignature([big], 8)).length).toBe(JSON.stringify(outlinedSignature([R1], 8)).length);
  });
  it("changes with a dock's size and with an outlined item that enters or leaves", () => {
    const wider = { ...D2, shape: { ...D2.shape, length: 14 } } as FacilityItem;
    expect(outlinedSignature([wider], 8)).not.toEqual(outlinedSignature([D2], 8));
    expect(outlinedSignature([R1], 8)).not.toEqual(outlinedSignature([R1, R2], 8));
  });
});

describe("the frame, drawn into the static layer", () => {
  it("draws R1's two bands, with a cross bar at each boundary and a thicker one at a span boundary", () => {
    const r = new Recorder();
    drawOutlinedFrame(graphics(r), R1, 8, "symbol");
    const bands = r.filled(PALETTE.rackBand);
    expect(bands.map(bounds)).toEqual([
      { x0: -0.625, x1: 4.375, y0: 1.5, y1: 2.5 },
      { x0: -0.625, x1: 4.375, y0: -2.5, y1: -1.5 },
    ]);
    const strokes = r.painted.filter((p) => p.kind === "stroke" && p.style.color === PALETTE.rackFrame && p.lines.length);
    expect(strokes.map((s) => [s.style.width, s.lines.length])).toEqual([
      // boundaries 1 and 3 of five, in both bands; the span boundaries 0, 2 and 4 twice as thick
      [1 / 8, 4],
      [2 / 8, 6],
    ]);
  });

  it("draws no slot outline at symbol level and one stripe per slot at true size", () => {
    const symbol = new Recorder();
    drawOutlinedFrame(graphics(symbol), R1, 8, "symbol");
    expect(symbol.painted.some((p) => p.kind === "stroke" && p.style.alpha === 0.4)).toBe(false);
    const full = new Recorder();
    drawOutlinedFrame(graphics(full), R1, 30, "true");
    const slots = full.painted.find((p) => p.kind === "stroke" && p.style.alpha === 0.4)!;
    expect(slots.polys).toHaveLength(24);
  });

  it("draws SA1's dotted outline and its six empty cells", () => {
    const r = new Recorder();
    drawOutlinedFrame(graphics(r), SA1, 8, "symbol");
    const dashes = r.painted.find((p) => p.style.color === PALETTE.stagingOutline)!;
    expect(dashes.lines.length).toBeGreaterThanOrEqual(18);
    const cells = r.painted.find((p) => p.style.color === PALETTE.stagingCell)!;
    expect(cells.polys).toHaveLength(6);
    const first = bounds(points(cells.polys[0]!));
    expect(first.x1 - first.x0).toBeCloseTo(1.0, 9);
    expect(first.y1 - first.y0).toBeCloseTo(0.6, 9);
  });

  it("draws a bar in place of cells that would be narrower than CELL_MIN_PX", () => {
    const r = new Recorder();
    drawOutlinedFrame(graphics(r), SA1, 4.9, "symbol");
    expect(r.painted.some((p) => p.style.color === PALETTE.stagingCell && p.kind === "stroke")).toBe(false);
    const trough = r.filled(PALETTE.stagingCell);
    expect(trough).toHaveLength(1);
    const box = bounds(trough[0]!);
    expect(box.x1 - box.x0).toBeCloseTo(4.25, 9);
    expect(box.y0).toBeCloseTo(SA1.y - 1.75 / 2, 9);
  });

  it("draws D2's bracket with three sides, and D1's too", () => {
    for (const dock of [D1, D2]) {
      const r = new Recorder();
      drawOutlinedFrame(graphics(r), dock, 8, "symbol", new Map(map.nodes.map((n) => [n.id, n])));
      const bracket = r.painted.find((p) => p.style.color === PALETTE.dockBracket)!;
      expect(bracket.style.width).toBeCloseTo(3 / 8, 9);
      expect(bracket.lines).toHaveLength(1);
      expect(bracket.lines[0]).toHaveLength(8);
    }
  });

  it("draws a box, not the bands, for a rack too small to see", () => {
    const r = new Recorder();
    drawOutlinedFrame(graphics(r), R1, 0.5, "symbol");
    const [band] = r.filled(PALETTE.rackBand);
    expect(r.filled(PALETTE.rackBand)).toHaveLength(1);
    const box = bounds(band!);
    expect((box.x1 - box.x0) * 0.5).toBeCloseTo(OUTLINE_MIN_PX, 9);
  });
});

describe("the fill, drawn each frame", () => {
  it("fills R1's groups at symbol level: vertical 0 to half the depth of each band, vertical 2 to a sixth", () => {
    const r = new Recorder();
    drawOutlinedFill(graphics(r), R1, 8, "symbol");
    const bars = r.filled(PALETTE.pallet).map(bounds);
    expect(bars).toHaveLength(4);
    // left band, from its back edge (y = 2.5) toward the aisle; right band, from y = -2.5
    expect(bars[0]).toMatchObject({ x0: -0.625, x1: 0.625, y1: 2.5 });
    expect(bars[0]!.y0).toBeCloseTo(2.0, 9);
    expect(bars[1]).toMatchObject({ x0: -0.625, x1: 0.625, y0: -2.5 });
    expect(bars[1]!.y1).toBeCloseTo(-2.0, 9);
    expect(bars[2]!.x0).toBeCloseTo(1.875, 9);
    expect(bars[2]!.y1).toBeCloseTo(2.5, 9);
    expect(bars[2]!.y0).toBeCloseTo(2.5 - 1 / 6, 9);
  });

  it("draws each slot of R1 at true size: occupied filled, the reserved one outlined, level 0 by the aisle", () => {
    const r = new Recorder();
    drawOutlinedFill(graphics(r), R1, 30, "true");
    // R1/0, R1/1 and R1/5 (vertical 0), R1/12 (leaving, vertical 2) are occupied; R1/7 (vertical 1) is reserved
    const filled = r.filled(PALETTE.pallet).map(bounds);
    expect(filled).toHaveLength(4);
    const level0 = filled[0]!;
    // R1/0 is vertical 0, left, level 0: next to the aisle (1.5 to 1.833)
    expect(level0.y0).toBeGreaterThan(1.5);
    expect(level0.y1).toBeLessThan(1.5 + 1 / 3);
    const level1 = filled[1]!;
    expect(level1.y0).toBeGreaterThan(1.5 + 1 / 3);
    expect(level1.y1).toBeLessThan(1.5 + 2 / 3);
    const reserved = r.outlined(PALETTE.pallet).map(bounds);
    expect(reserved).toHaveLength(1);
    // R1/7: vertical 1 (x 0.625 to 1.875), right side (7 = 1 * 6 + 1: side 0 level 1), level 1 on the left
    expect(reserved[0]!.x0).toBeGreaterThan(0.625);
    expect(reserved[0]!.x1).toBeLessThan(1.875);
  });

  it("fills SA1's cells: two filled, one outlined", () => {
    const r = new Recorder();
    drawOutlinedFill(graphics(r), SA1, 8, "symbol");
    expect(r.filled(PALETTE.pallet)).toHaveLength(2);
    expect(r.outlined(PALETTE.pallet)).toHaveLength(1);
  });

  it("fills SA1's bar to its share when the cells are too small", () => {
    const r = new Recorder();
    drawOutlinedFill(graphics(r), SA1, 4.9, "symbol");
    const [bar] = r.filled(PALETTE.pallet);
    const box = bounds(bar!);
    expect(box.x1 - box.x0).toBeCloseTo((4.25 * 2) / 6, 9);
  });

  it("draws D2's truck at both levels: a trailer, a cab at the closed end, and its load from the cab; D1 has none", () => {
    const nodes = new Map(map.nodes.map((n) => [n.id, n]));
    // the truck's box is 13.12 m along the frame's x, which D2's placement turns upright
    const box = truckBox(D2),
      length = 2 * box.hw;
    // the cab is 12 % of the truck's length, then a gap of a tenth of the cab
    const cab = 0.12 * length,
      trailer = length - cab * 1.1;
    for (const [scale, detail] of [
      [8, "symbol"],
      [30, "true"],
    ] as const) {
      const r = new Recorder();
      drawOutlinedFill(graphics(r), D2, scale, detail, nodes);
      const [body] = r.filled(PALETTE.truck);
      const t = bounds(body!);
      // the dock's node is above it: the open end is the upper one, the front (the closed end) the lower one
      expect(t.y1 - t.y0).toBeCloseTo(trailer, 9);
      expect(t.x1 - t.x0).toBeCloseTo(1.92, 9);
      expect(t.y1).toBeCloseTo(box.y + box.hw, 9);
      // the trailer's fill is stroked right after it, in the outline's colour
      const i = r.painted.findIndex((p) => p.kind === "fill" && p.style.color === PALETTE.truck);
      expect(r.painted[i + 1]).toMatchObject({ kind: "stroke", style: { color: PALETTE.truckOutline } });
      const [front] = r.filled(PALETTE.truckCab).map(bounds);
      expect(front!.y0).toBeCloseTo(box.y - box.hw, 9);
      expect(front!.y1 - front!.y0).toBeCloseTo(cab, 9);
      expect(front!.x1 - front!.x0).toBeCloseTo(0.8 * 1.92, 9);
      expect(front!.y1).toBeLessThan(t.y0);
      // its windscreen, inside the cab: the cab is 12.6 px long at 8 px per metre
      const [screen] = r.filled(PALETTE.outline).map(bounds);
      expect(screen!.y0).toBeGreaterThan(front!.y0);
      expect(screen!.y1).toBeLessThan(front!.y1);
      const [bar] = r.filled(PALETTE.pallet);
      const b = bounds(bar!);
      expect(b.y1 - b.y0).toBeCloseTo((trailer * 4) / 6, 9);
      expect(b.y0).toBeCloseTo(t.y0, 9);
      const none = new Recorder();
      drawOutlinedFill(graphics(none), D1, scale, detail, nodes);
      expect(none.painted).toEqual([]);
    }
  });

  it("draws an empty truck with no load, and a short one with a cab of at least 7 px, at most 0.35 of it", () => {
    const nodes = new Map(map.nodes.map((n) => [n.id, n]));
    const empty = { ...D2, shape: { ...D2.shape, truck: { ...(D2.shape as DockShape).truck!, fill: null } } } as FacilityItem;
    const r = new Recorder();
    drawOutlinedFill(graphics(r), empty, 8, "symbol", nodes);
    expect(r.filled(PALETTE.truck)).toHaveLength(1);
    expect(r.filled(PALETTE.truckCab)).toHaveLength(1);
    expect(r.filled(PALETTE.pallet)).toEqual([]);
    // at 2 px per metre the truck is 26.24 px long: its cab is its least, 7 px, with a windscreen; at 1 px per metre
    // it is 13.12 px long and its cab 0.35 of that, 4.6 px, too short for a windscreen
    const small = new Recorder();
    drawOutlinedFill(graphics(small), D2, 2, "symbol", nodes);
    const [front] = small.filled(PALETTE.truckCab).map(bounds);
    expect((front!.y1 - front!.y0) * 2).toBeCloseTo(7, 9);
    expect(small.filled(PALETTE.outline)).toHaveLength(1);
    const smaller = new Recorder();
    drawOutlinedFill(graphics(smaller), D2, 1, "symbol", nodes);
    const [least] = smaller.filled(PALETTE.truckCab).map(bounds);
    expect(least!.y1 - least!.y0).toBeCloseTo(0.35 * 13.12, 9);
    expect(smaller.filled(PALETTE.outline)).toEqual([]);
  });

  it("fills a plant's truck by its order's progress, loaded over required, and any other truck by its bed", () => {
    // plant-yard: order-1's truck at dock-D0 holds 4 pallets in a bed of 33, and 4 of the order's 5 are loaded
    const frame = loadFrame("plant-yard");
    /** The share of the trailer's length that the load covers, drawn at true size. */
    const loaded = (f: PreparedFrame): number => {
      const plant = mapOf(f);
      const r = new Recorder();
      drawOutlinedFill(graphics(r), item(plant, "dock-D0"), 30, "true", new Map(plant.nodes.map((n) => [n.id, n])));
      const body = bounds(r.filled(PALETTE.truck)[0]!),
        bar = r.filled(PALETTE.pallet)[0];
      if (!bar) return 0;
      const b = bounds(bar);
      return body.x1 - body.x0 >= body.y1 - body.y0 ? (b.x1 - b.x0) / (body.x1 - body.x0) : (b.y1 - b.y0) / (body.y1 - body.y0);
    };
    const edited = (change: (orders: Record<string, Record<string, unknown>>) => void): PreparedFrame => {
      const state = structuredClone(frame.state);
      change(state["coordinator"]!["orders"] as Record<string, Record<string, unknown>>);
      return { ...frame, state };
    };
    expect(loaded(frame)).toBeCloseTo(4 / 5, 9);
    // a complete order fills the trailer, whatever the bed holds; more than required is clamped
    expect(loaded(edited((orders) => (orders["order-1"]!["loaded"] = 5)))).toBeCloseTo(1, 9);
    expect(loaded(edited((orders) => (orders["order-1"]!["loaded"] = 9)))).toBeCloseTo(1, 9);
    expect(loaded(edited((orders) => (orders["order-1"]!["loaded"] = 0)))).toBe(0);
    // without a recorded quantity (or a quantity of 0), or without an order naming the truck: the bed's share
    expect(loaded(edited((orders) => delete orders["order-1"]!["quantity"]))).toBeCloseTo(4 / 33, 9);
    expect(loaded(edited((orders) => (orders["order-1"]!["quantity"] = 0)))).toBeCloseTo(4 / 33, 9);
    expect(loaded(edited((orders) => delete orders["order-1"]))).toBeCloseTo(4 / 33, 9);
  });

  it("draws the yard's mark as a small truck in outline, 34 by 12 px, its front to the right: no filled block", () => {
    const r = new Recorder(),
      scale = 30;
    expect(YARD_MARK_PX).toMatchObject({ width: 34, height: 12, cab: 8, hitch: 3 });
    drawYardMark(graphics(r), { x: 10, y: 5 }, scale);
    // nothing is filled: a filled cab at the end of a small box reads as a battery's terminal
    expect(r.painted.filter((p) => p.kind === "fill")).toEqual([]);
    expect(new Set(r.painted.map((p) => p.style.color))).toEqual(new Set([PALETTE.truckOutline]));
    const [body, front] = r.outlined(PALETTE.truckOutline).map(bounds);
    // the trailer: from the left end, the mark's full width
    expect((body!.x0 - 10) * scale).toBeCloseTo(-17, 9);
    expect((body!.y1 - body!.y0) * scale).toBeCloseTo(12, 9);
    // the cab: 8 px at the right end, 0.8 of the width, 3 px clear of the trailer
    expect((front!.x1 - 10) * scale).toBeCloseTo(17, 9);
    expect((front!.x1 - front!.x0) * scale).toBeCloseTo(8, 9);
    expect((front!.y1 - front!.y0) * scale).toBeCloseTo(9.6, 9);
    expect((front!.x0 - body!.x1) * scale).toBeCloseTo(3, 9);
    // its windscreen, a line across the cab near its front
    const [screen] = r.painted.flatMap((p) => p.lines).map(points).map(bounds);
    expect(screen!.x0).toBeCloseTo(screen!.x1, 9);
    expect(screen!.x0).toBeGreaterThan(front!.x0 + (front!.x1 - front!.x0) / 2);
    expect(screen!.x0).toBeLessThan(front!.x1);
    expect(screen!.y0).toBeGreaterThan(front!.y0);
    expect(screen!.y1).toBeLessThan(front!.y1);
  });

  it("draws the yard's mark in amber when a truck in the yard is past its appointment", () => {
    const r = new Recorder();
    drawYardMark(graphics(r), { x: 0, y: 0 }, 30, true);
    expect(r.painted.length).toBeGreaterThan(0);
    expect(r.painted.filter((p) => p.kind === "fill")).toEqual([]);
    expect(new Set(r.painted.map((p) => p.style.color))).toEqual(new Set([PALETTE.waiting]));
  });

  it("keeps the windscreen of a cab at its least at every scale (the threshold is compared in metres)", () => {
    // at these scales 7 / scale * scale is 6.999999999999999: compared in pixels, the windscreen would be lost
    for (const scale of [18, 24, 29, 35, 36, 48]) {
      const r = new Recorder();
      drawTruck(graphics(r), { x: 0, y: 0, hw: 12 / scale, hh: 5 / scale, rotation: 0 }, 0, scale);
      expect(r.filled(PALETTE.outline), `${scale}`).toHaveLength(1);
    }
    // a dock's truck at 2.25 and 3 px per metre (29.5 and 39.4 px long) has a cab at its least, 7 px
    const nodes = new Map(map.nodes.map((n) => [n.id, n]));
    for (const scale of [2.25, 3]) {
      const r = new Recorder();
      drawOutlinedFill(graphics(r), D2, scale, "symbol", nodes);
      const [front] = r.filled(PALETTE.truckCab).map(bounds);
      expect((front!.y1 - front!.y0) * scale).toBeCloseTo(7, 9);
      expect(r.filled(PALETTE.outline), `${scale}`).toHaveLength(1);
    }
  });

  it("strokes an empty dock's bracket alone, in the bracket's colour, into the static layer", () => {
    const nodes = new Map(map.nodes.map((n) => [n.id, n]));
    const r = new Recorder();
    drawOutlinedFrame(graphics(r), D1, 8, "symbol", nodes);
    expect(r.painted).toHaveLength(1);
    expect(r.painted[0]).toMatchObject({ kind: "stroke", style: { color: PALETTE.dockBracket } });
    expect(r.painted[0]!.lines[0]).toHaveLength(8);
    expect(PALETTE.dockBracket).not.toBe(PALETTE.truck);
    expect(PALETTE.dockBracket).not.toBe(PALETTE.truckCab);
  });

  it("draws nothing for a fill that is not recorded", () => {
    const r = new Recorder();
    drawOutlinedFill(graphics(r), { ...R1, fill: null }, 8, "symbol");
    expect(r.painted).toEqual([]);
  });
});

describe("stands and production lines as small footprints (design §7)", () => {
  const nodes = new Map(map.nodes.map((n) => [n.id, n]));
  const S1 = item(map, "S1"),
    S2 = item(map, "S2"),
    L1 = item(map, "L1"),
    L2 = item(map, "L2"),
    L3 = item(map, "L3");
  const drawn = (f: FacilityItem, scale: number, detail: "symbol" | "true") => {
    const r = new Recorder();
    drawSmall(graphics(r), f, facilityBox(f, map, nodes, scale, detail), nodes, scale, detail);
    return r;
  };

  it("sizes a stand 12 by 12 px and a line 36 by 18 px at 8 px per metre, 4 px clear of the bay square of their nodes", () => {
    for (const [f, hw, hh] of [
      [S1, 6, 6],
      [L1, 18, 9],
    ] as const) {
      const box = facilityBox(f, map, nodes, 8, "symbol"),
        bay = nodes.get(f.nodes[0]!)!;
      expect(box.hw * 8).toBeCloseTo(hw, 9);
      expect(box.hh * 8).toBeCloseTo(hh, 9);
      expect(box.x).toBe(bay.x);
      // placed 1.5 m (12 px) below its node, moved down until its upper edge is 4 px below the bay square
      expect((bay.y - (box.y + box.hh)) * 8 - BAY_PX / 2).toBeCloseTo(4, 9);
    }
  });
  it("is the footprint at 30 px per metre", () => {
    expect(facilityBox(S1, map, nodes, 30, "true")).toMatchObject({ x: 34, y: -1.5, hw: 0.5, hh: 0.5, rotation: 0 });
    expect(facilityBox(L1, map, nodes, 30, "true")).toMatchObject({ x: 46, y: -1.5, hw: 2, hh: 0.75, rotation: 0 });
  });
  it("puts two stands of one node in a row away from it, 2 px apart", () => {
    const twin = { ...S1, id: "S1b", label: "S1b" };
    const both = { ...map, facilities: [...map.facilities, twin] };
    const a = facilityBox(S1, both, nodes, 8, "symbol"),
      b = facilityBox(twin, both, nodes, 8, "symbol");
    expect(Math.hypot(a.x - b.x, a.y - b.y) * 8).toBeGreaterThanOrEqual(14 - 1e-6);
    const alone = facilityBox(S1, map, nodes, 8, "symbol");
    expect(a).toMatchObject({ x: alone.x, y: alone.y });
  });

  it("draws S1 filled, S2 outlined in the pallet colour, and a free stand with neither", () => {
    for (const [scale, detail] of [[8, "symbol"], [30, "true"]] as const) {
      const full = drawn(S1, scale, detail),
        reserved = drawn(S2, scale, detail),
        free = drawn({ ...S1, fill: { ...S1.fill!, occupied: 0 } }, scale, detail);
      expect(full.filled(PALETTE.pallet)).toHaveLength(1);
      expect(reserved.filled(PALETTE.pallet)).toHaveLength(0);
      expect(reserved.outlined(PALETTE.pallet)).toHaveLength(1);
      expect(free.filled(PALETTE.pallet)).toHaveLength(0);
      expect(free.outlined(PALETTE.pallet)).toHaveLength(0);
      expect(free.outlined(PALETTE.stand)).toHaveLength(1);
      // the bay square on the node
      expect(full.filled(PALETTE.bay)).toHaveLength(1);
    }
  });

  it("reads the mark of a line from its state, as data", () => {
    expect([L1, L2, L3].map(lineMark)).toEqual(["play", "pause", null]);
    const shape = L1.shape as LineShape;
    expect(lineMark({ ...L1, shape: { ...shape, state: "broken" } })).toBeNull();
    expect(lineMark({ ...L1, shape: { ...shape, state: "free" } })).toBeNull();
    expect(lineMark({ ...L1, shape: null })).toBeNull();
    expect(lineMark(S1)).toBeNull();
  });

  it("draws L1 with a play mark, L2 with pause bars, L3 with none, each with three roller lines", () => {
    for (const [scale, detail] of [[8, "symbol"], [30, "true"]] as const) {
      const l1 = drawn(L1, scale, detail),
        l2 = drawn(L2, scale, detail),
        l3 = drawn(L3, scale, detail);
      expect(l1.filled(PALETTE.lineProducing).map((p) => p.length)).toEqual([3]);
      expect(l1.filled(PALETTE.lineAwaiting)).toHaveLength(0);
      expect(l2.filled(PALETTE.lineAwaiting).map((p) => p.length)).toEqual([4, 4]);
      expect(l2.filled(PALETTE.lineProducing)).toHaveLength(0);
      expect(l3.filled(PALETTE.lineProducing)).toHaveLength(0);
      expect(l3.filled(PALETTE.lineAwaiting)).toHaveLength(0);
      for (const r of [l1, l2, l3]) {
        const rollers = r.painted.find((p) => p.kind === "stroke" && p.style.color === PALETTE.lineOutline && p.lines.length > 0);
        expect(rollers!.lines).toHaveLength(3);
        // each roller line crosses the body: it is as long as the body is wide
        const box = facilityBox(r === l1 ? L1 : r === l2 ? L2 : L3, map, nodes, scale, detail);
        for (const [x0, y0, x1, y1] of rollers!.lines) expect(Math.hypot(x1! - x0!, y1! - y0!)).toBeCloseTo(2 * box.hh, 9);
      }
    }
  });

  it("draws a line's output square once, on its node: L2's filled, L1's and L3's empty", () => {
    for (const [scale, detail] of [[8, "symbol"], [30, "true"]] as const) {
      const l2 = drawn(L2, scale, detail),
        side = detail === "true" ? 1 : 12 / scale;
      const [filled] = l2.filled(PALETTE.pallet).map(bounds);
      expect(l2.filled(PALETTE.pallet)).toHaveLength(1);
      expect(filled!.x1 - filled!.x0).toBeCloseTo(side, 9);
      expect((filled!.x0 + filled!.x1) / 2).toBeCloseTo(52, 9);
      expect((filled!.y0 + filled!.y1) / 2).toBeCloseTo(0, 9);
      // no bay square besides: the output square is on the node, and an empty one is the colour of a bay
      expect(l2.filled(PALETTE.bay)).toHaveLength(0);
      for (const l of [L1, L3]) {
        const r = drawn(l, scale, detail);
        expect(r.filled(PALETTE.pallet)).toHaveLength(0);
        expect(r.filled(PALETTE.bay)).toHaveLength(1);
      }
    }
    expect(outputBox(S1, nodes, 8, "symbol")).toBeNull();
  });

  it("draws a bay line from the node of each to its centre", () => {
    for (const f of [S1, L1]) {
      const r = new Recorder();
      drawBayLines(graphics(r), f, facilityBox(f, map, nodes, 8, "symbol"), nodes, 8);
      expect(r.painted).toHaveLength(1);
      expect(r.painted[0]!.lines).toHaveLength(1);
    }
  });

  it("covers the node of each: it is not drawn as a node", () => {
    expect([...boundToSprite([S1, S2, L1, L2, L3])].sort()).toEqual(["L1n", "L2n", "L3n", "S1n", "S2n"]);
  });
});
