import type { Graphics } from "pixi.js";
import type { Point } from "../project";
import {
  rackBanded,
  rackStriped,
  type Detail,
  type DockShape,
  type FacilityItem,
  type Fill,
  type MapNode,
  type RackShape,
  type StagingShape,
} from "../map/model";
import type { FacilityBox, Rect } from "./facility";
import { PALETTE } from "./palette";

/** Pixels: each side of the box of a rack, staging area or dock is at least this long. */
export const OUTLINE_MIN_PX = 8;
/** Pixels: no cell drawn at symbol level is narrower than this; the cells of a rack merge until it holds. */
export const CELL_MIN_PX = 3;

/** Pixels of the dashes and gaps of a staging area's outline, of a dock's bracket, and of a thin line. */
const DASH_PX = 2;
const GAP_PX = 3;
const BRACKET_PX = 3;
const LINE_PX = 1;
/** Pixels of a cross bar of a rack, and of the one at a span boundary. */
const CROSS_PX = 1;
const SPAN_PX = 2;
/** Pixels of the bar along the lower edge of an area whose cells are too small to draw, and of the box's outline. */
const BAR_PX = 4;
const EDGE_PX = 1.5;
/** The share of a truck's bed width that is kept clear on every side of it, and of its width left beside its load bar. */
const TRUCK_INSET = 0.1;
const LOAD_INSET = 0.15;
/**
 * A truck's cab (`drawTruck`): its share of the truck's length, at least `CAB_MIN_PX` pixels and at most
 * `CAB_MAX_SHARE` of the length; its share of the trailer's width; the gap before the trailer, a tenth of the cab and
 * at least a pixel; and the least cab in pixels that carries a windscreen.
 */
const CAB_SHARE = 0.12;
const CAB_MIN_PX = 7;
const CAB_MAX_SHARE = 0.35;
const CAB_WIDTH = 0.8;
const CAB_GAP = 0.1;
const WINDSCREEN_MIN_PX = 7;
/** A verticals' range of a rack at symbol level: `[from, to)`, with its occupied slots and all of them. */
export interface RackGroup {
  from: number;
  to: number;
  occupied: number;
  total: number;
}

/** A frame of the world: a point and a rotation, with their cosine and sine. */
interface Origin extends Point {
  c: number;
  s: number;
}
const originOf = (p: Point & { rotation: number }): Origin => ({
  x: p.x,
  y: p.y,
  c: Math.cos(p.rotation),
  s: Math.sin(p.rotation),
});
/** The point `a` along the frame's x and `b` along its y. */
const at = (o: Origin, a: number, b: number): Point => ({ x: o.x + a * o.c - b * o.s, y: o.y + a * o.s + b * o.c });
/** The rectangle `[a0, a1] x [b0, b1]` of the frame, as four corners. */
const quad = (o: Origin, a0: number, a1: number, b0: number, b1: number): Point[] => [
  at(o, a0, b0),
  at(o, a1, b0),
  at(o, a1, b1),
  at(o, a0, b1),
];
const flat = (points: readonly Point[]): number[] => points.flatMap((p) => [p.x, p.y]);

/**
 * The box of an outlined item: its footprint at both levels of detail, each side at least `OUTLINE_MIN_PX`
 * pixels, centred, with no fan-out offset.
 */
export function footprintBox(item: FacilityItem, scale: number): FacilityBox {
  const least = OUTLINE_MIN_PX / 2 / scale;
  return {
    x: item.x,
    y: item.y,
    hw: Math.max(item.width / 2, least),
    hh: Math.max(item.depth / 2, least),
    rotation: item.rotation,
    mark: { x: item.x, y: item.y },
    markSize: 0,
    holds: false,
  };
}

/** The footprint is smaller than the least box on a side: it is drawn as its box. */
const tiny = (item: FacilityItem, scale: number): boolean =>
  item.width * scale < OUTLINE_MIN_PX || item.depth * scale < OUTLINE_MIN_PX;

/** The smallest gap of each list of aisle nodes, kept while the list is the same object (built once per layout). */
const GAPS = new WeakMap<readonly (Point | null)[], number | null>();

/**
 * The smallest gap between two consecutive placed aisle nodes of a rack, or null when it has no such pair. It is
 * computed once per list of aisle nodes, which the static geometry builds once per layout object, so the static
 * signature's merge factor stays constant in time per rack.
 */
function smallestGap(shape: RackShape): number | null {
  const kept = GAPS.get(shape.aisle);
  if (kept !== undefined) return kept;
  let smallest = Infinity,
    last: Point | null = null;
  for (const p of shape.aisle) {
    if (p && last) smallest = Math.min(smallest, Math.hypot(p.x - last.x, p.y - last.y));
    if (p) last = p;
  }
  const gap = smallest > 0 && Number.isFinite(smallest) ? smallest : null;
  GAPS.set(shape.aisle, gap);
  return gap;
}

/** Metres of a rack's bay: its bay width, else the smallest gap between two placed aisle nodes, else 1. */
function pitchOf(shape: RackShape): number {
  return shape.bayWidth ?? smallestGap(shape) ?? 1;
}

/**
 * How many consecutive verticals of a rack are drawn as one at symbol level: `ceil(CELL_MIN_PX / (w * scale))` with
 * `w` the narrowest cell, the bay width or the smallest gap between two aisle nodes when that is less (verticals
 * closer than a bay, as in the plant), 1 when that is at most 1, and never more than the verticals.
 */
export function mergeFactor(shape: RackShape, scale: number): number {
  // a gap counts only when it is clearly shorter than the bay: an ulp below it (nodes on coordinates that are not
  // exact in binary) keeps the bay, so a rack whose verticals stand a bay apart merges as before
  const pitch = pitchOf(shape),
    gap = smallestGap(shape);
  const wide = (gap !== null && gap < pitch * (1 - 1e-9) ? gap : pitch) * scale;
  if (!(wide > 0)) return Math.max(1, shape.verticals);
  const k = Math.ceil(CELL_MIN_PX / wide);
  return k > 1 ? Math.min(k, Math.max(1, shape.verticals)) : 1;
}

/** The verticals of a rack in groups of `mergeFactor`, the last shorter, each with its fill. */
export function rackGroups(shape: RackShape, scale: number): RackGroup[] {
  const k = mergeFactor(shape, scale),
    per = shape.sides.length * shape.levels.length,
    groups: RackGroup[] = [];
  for (let from = 0; from < shape.verticals; from += k) {
    const to = Math.min(from + k, shape.verticals);
    let occupied = 0;
    for (let v = from; v < to; v++) occupied += shape.perVertical[v] ?? 0;
    groups.push({ from, to, occupied, total: (to - from) * per });
  }
  return groups;
}

/** A band of a rack in the frame of its placement: along its length, across from `b0` to `b1`. */
interface Band {
  side: "left" | "right";
  b0: number;
  b1: number;
  /** The edge on the aisle, and the sign of the way out from it. */
  edge: number;
  outward: 1 | -1;
}
interface RackLocal {
  /** The rack's dimensions (`bay_width`, `depth`, `aisle_width`) are recorded: the bands are narrow, the cells are those of a vertical's bay. */
  known: boolean;
  half: number;
  bands: Band[];
}

/**
 * The bands of a rack in its placement's frame. The aisle line is the placement's centre line for a rack with both
 * sides and `depth / 2` from it toward the side without slots for a rack with one; a band spans `aisle_width / 2`
 * to `aisle_width / 2 + depth` from it. Without the rack's recorded dimensions, one band that is the whole outline.
 */
function rackLocal(item: FacilityItem, shape: RackShape): RackLocal {
  const { bayWidth, depth, aisleWidth, sides } = shape;
  const half = item.width / 2;
  if (!rackBanded(shape) || bayWidth === null || depth === null || aisleWidth === null)
    return {
      known: false,
      half,
      bands: [{ side: sides[0] ?? "left", b0: -item.depth / 2, b1: item.depth / 2, edge: 0, outward: 1 }],
    };
  const line = sides.length === 1 ? (sides[0] === "left" ? -depth / 2 : depth / 2) : 0;
  return {
    known: true,
    half,
    bands: sides.map((side) =>
      side === "left"
        ? { side, b0: line + aisleWidth / 2, b1: line + aisleWidth / 2 + depth, edge: line + aisleWidth / 2, outward: 1 }
        : { side, b0: line - aisleWidth / 2 - depth, b1: line - aisleWidth / 2, edge: line - aisleWidth / 2, outward: -1 },
    ),
  };
}

/** The bands of a rack in the world: one per side present, each as four corners. */
export function rackBands(item: FacilityItem): { side: "left" | "right"; corners: readonly Point[] }[] {
  const shape = item.shape;
  if (shape?.kind !== "rack") return [];
  const o = originOf(item),
    local = rackLocal(item, shape);
  return local.bands.map((band) => ({ side: band.side, corners: quad(o, -local.half, local.half, band.b0, band.b1) }));
}

/**
 * The along-range of each vertical's cell, in metres from the placement's centre; null where it has no aisle node. A
 * cell is a bay centred on its aisle node, cut at the midpoint to a neighbouring vertical that is closer than a bay
 * (the plant places the verticals of a span closer than its bay width, which pads the outline at the ends), so that
 * cells never overlap; at the ends of the rack it reaches half a bay, the outline's edge.
 */
export function cellsAlong(item: FacilityItem, shape: RackShape): ({ a0: number; a1: number } | null)[] {
  const o = originOf(item),
    half = pitchOf(shape) / 2;
  const along = shape.aisle
    .slice(0, shape.verticals)
    .map((p) => (p ? (p.x - o.x) * o.c + (p.y - o.y) * o.s : null));
  // the nearest placed vertical on each side by index, so that a vertical with no node between two does not let
  // their cells overlap
  const placed = (from: number, step: 1 | -1): number | null => {
    for (let i = from; i >= 0 && i < along.length; i += step) {
      const n = along[i];
      if (n !== null && n !== undefined) return n;
    }
    return null;
  };
  const cells: ({ a0: number; a1: number } | null)[] = [];
  for (let v = 0; v < shape.verticals; v++) {
    const a = along[v];
    if (a === null || a === undefined) {
      cells.push(null);
      continue;
    }
    let a0 = a - half,
      a1 = a + half;
    for (const n of [placed(v - 1, -1), placed(v + 1, 1)]) {
      if (n === null || n === undefined || n === a) continue;
      const middle = (a + n) / 2;
      if (n < a) a0 = Math.max(a0, middle);
      else a1 = Math.min(a1, middle);
    }
    cells.push({ a0, a1 });
  }
  return cells;
}

/** The truck of a dock: its footprint inset by a tenth of the bed's width on every side. A truck has no mark or holds. */
export function truckBox(item: FacilityItem): Rect {
  const shape = item.shape;
  const bed = shape?.kind === "dock" ? shape.width : item.depth,
    inset = TRUCK_INSET * bed;
  return {
    x: item.x,
    y: item.y,
    hw: Math.max(item.width / 2 - inset, 0),
    hh: Math.max(item.depth / 2 - inset, 0),
    rotation: item.rotation,
  };
}

/**
 * The bracket of a dock: three sides of a rectangle, open on the side nearest its node (the short end at the start
 * of the footprint's x without a node). `open` is the missing side, `path` the three drawn ones as a polyline.
 */
export function dockBracket(item: FacilityItem, node?: Point | null, box?: Rect): { open: readonly [Point, Point]; path: Point[] } {
  const rect = box ?? { x: item.x, y: item.y, hw: item.width / 2, hh: item.depth / 2, rotation: item.rotation };
  const o = originOf(rect);
  const corners = [at(o, -rect.hw, -rect.hh), at(o, rect.hw, -rect.hh), at(o, rect.hw, rect.hh), at(o, -rect.hw, rect.hh)];
  // the sides in order: below (-y), end (+x), above (+y), start (-x), as the corners go round
  let k = 3;
  if (node) {
    const a = (node.x - o.x) * o.c + (node.y - o.y) * o.s,
      b = -(node.x - o.x) * o.s + (node.y - o.y) * o.c;
    const middles: [number, number][] = [
      [0, -rect.hh],
      [rect.hw, 0],
      [0, rect.hh],
      [-rect.hw, 0],
    ];
    let best = Infinity;
    middles.forEach(([x, y], i) => {
      const d = Math.hypot(a - x, b - y);
      if (d < best) {
        best = d;
        k = i;
      }
    });
  }
  return {
    open: [corners[k]!, corners[(k + 1) % 4]!],
    path: [corners[(k + 1) % 4]!, corners[(k + 2) % 4]!, corners[(k + 3) % 4]!, corners[k]!],
  };
}

/**
 * A truck in `rect` (metres), its length along the rectangle's x and its front at the end of that x, as a truck at a
 * dock is drawn (the yard's mark is drawn in outline, `drawYardMark`): a trailer filled with `PALETTE.truck` and
 * outlined in `truckOutline`, a gap, and a cab in `truckCab`, `CAB_WIDTH` of the trailer's width, with a windscreen in
 * `outline` when it is at least `WINDSCREEN_MIN_PX` long; `loaded` (0 to 1) of the trailer's length is filled with the
 * pallet colour from its front. A legend can draw it at any size with `scale` its pixels per metre.
 */
export function drawTruck(g: Graphics, rect: Rect, loaded: number, scale: number): void {
  const px = 1 / scale,
    { hw, hh } = rect,
    length = 2 * hw;
  if (!(length > 0) || !(hh > 0)) return;
  const o = originOf(rect),
    cab = Math.min(Math.max(CAB_SHARE * length, CAB_MIN_PX * px), CAB_MAX_SHARE * length),
    gap = Math.min(Math.max(CAB_GAP * cab, px), CAB_GAP * length),
    // the trailer's front, in the rectangle's frame: it runs from -hw to here
    front = hw - cab - gap;
  g.poly(flat(quad(o, -hw, front, -hh, hh)))
    .fill(PALETTE.truck)
    .stroke({ color: PALETTE.truckOutline, width: EDGE_PX * px });
  const across = hh * CAB_WIDTH;
  g.poly(flat(quad(o, hw - cab, hw, -across, across))).fill(PALETTE.truckCab);
  // in the clamp's units: a cab at its least is exactly `CAB_MIN_PX * px` (not so once multiplied back by `scale`)
  if (cab >= WINDSCREEN_MIN_PX * px)
    g.poly(flat(quad(o, hw - 0.35 * cab, hw - 0.15 * cab, -0.75 * across, 0.75 * across))).fill(PALETTE.outline);
  const part = Math.min(1, Math.max(0, loaded));
  if (!(part > 0)) return;
  const clear = hh * LOAD_INSET;
  g.poly(flat(quad(o, front - (front + hw) * part, front, -hh + clear, hh - clear))).fill(PALETTE.pallet);
}

/**
 * Pixels of the yard's truck mark (`drawYardMark`): its length and width, its cab's length and the gap between its
 * trailer and its cab; and the gap between the mark and the yard's text.
 */
export const YARD_MARK_PX = { width: 34, height: 12, cab: 8, hitch: 3, gap: 4 } as const;

/**
 * The yard's mark at true-size level: a truck seen from above as at a dock, of fixed pixel size, its front to
 * the right, centred on `centre` in metres, drawn in outline: a long trailer, a clear gap, and a cab `CAB_WIDTH` of
 * the trailer's width with a windscreen line near its front. Nothing is filled: a filled cab at the end of a small box
 * reads as a battery's terminal. In `truckOutline`, or in the amber of waits (`PALETTE.waiting`) when `late`: a
 * truck in the yard serves a late order.
 */
export function drawYardMark(g: Graphics, centre: Point, scale: number, late = false): void {
  const px = 1 / scale,
    hw = (YARD_MARK_PX.width / 2) * px,
    hh = (YARD_MARK_PX.height / 2) * px,
    cab = YARD_MARK_PX.cab * px,
    front = hw - cab - YARD_MARK_PX.hitch * px,
    across = hh * CAB_WIDTH,
    screen = hw - 0.3 * cab,
    o = originOf({ x: centre.x, y: centre.y, rotation: 0 });
  const a = at(o, screen, -0.6 * across),
    b = at(o, screen, 0.6 * across);
  g.poly(flat(quad(o, -hw, front, -hh, hh)))
    .poly(flat(quad(o, hw - cab, hw, -across, across)))
    .moveTo(a.x, a.y)
    .lineTo(b.x, b.y)
    .stroke({ color: late ? PALETTE.waiting : PALETTE.truckOutline, width: EDGE_PX * px });
}

/**
 * The outside of a dock: the middle of its closed end (the side of its bracket opposite the open one) and the unit
 * vector from its centre toward it, in metres. Where a dock's trucks come from: the yard lies beyond it.
 */
export function dockOutside(item: FacilityItem, nodes: ReadonlyMap<string, MapNode> | undefined, box?: Rect): { end: Point; out: Point } {
  const rect = box ?? { x: item.x, y: item.y, hw: item.width / 2, hh: item.depth / 2, rotation: item.rotation };
  const path = dockBracket(item, nodeOf(item, nodes), rect).path;
  const end = { x: (path[1]!.x + path[2]!.x) / 2, y: (path[1]!.y + path[2]!.y) / 2 };
  const dx = end.x - rect.x,
    dy = end.y - rect.y,
    length = Math.hypot(dx, dy);
  return { end, out: length > 0 ? { x: dx / length, y: dy / length } : { x: 1, y: 0 } };
}

/**
 * What of the outlined items the static layer's signature holds beside `staticGeneration`: their ids (an item that
 * enters or leaves the state under one layout), a dock's length and width, and the merge factor of each rack. Never
 * the geometry of their frames: it costs the same for 2,000 slots as for none.
 */
export const outlinedSignature = (items: readonly FacilityItem[], scale: number): (string | number)[][] =>
  items.map((f) =>
    f.shape?.kind === "rack"
      ? [f.id, mergeFactor(f.shape, scale)]
      : f.shape?.kind === "dock"
        ? [f.id, f.shape.length, f.shape.width]
        : [f.id],
  );

/** The bound node of an item as a point, when it is in the map. */
const nodeOf = (item: FacilityItem, nodes: ReadonlyMap<string, MapNode> | undefined): MapNode | null => {
  const id = item.nodes[0];
  return (id === undefined ? undefined : nodes?.get(id)) ?? null;
};

/** The share of a fill that holds a pallet, 0 when it is not known. */
const share = (fill: Fill | null): number => (fill && fill.capacity > 0 ? Math.min(1, fill.occupied / fill.capacity) : 0);

/** Dashes along a closed polygon, `dash` long and `gap` apart, in one path; the caller strokes them. */
export function dashedPolygon(g: Graphics, flatPoints: readonly number[], dash: number, gap: number): void {
  const n = flatPoints.length / 2,
    period = dash + gap;
  // where the walk is within the current dash and gap; dashes continue across corners
  let phase = 0;
  for (let i = 0; i < n; i++) {
    const ax = flatPoints[2 * i]!,
      ay = flatPoints[2 * i + 1]!,
      bx = flatPoints[(2 * i + 2) % flatPoints.length]!,
      by = flatPoints[(2 * i + 3) % flatPoints.length]!,
      length = Math.hypot(bx - ax, by - ay);
    if (!(length > 0) || !(period > 0)) continue;
    let d = 0;
    // at most two steps per period, plus one: a bound that rounding cannot break
    for (let steps = Math.ceil((2 * length) / period) + 2; steps > 0 && d < length; steps--) {
      const on = phase < dash,
        run = Math.min((on ? dash : period) - phase, length - d);
      if (on)
        g.moveTo(ax + ((bx - ax) * d) / length, ay + ((by - ay) * d) / length).lineTo(
          ax + ((bx - ax) * (d + run)) / length,
          ay + ((by - ay) * (d + run)) / length,
        );
      d += run;
      phase += run;
      if (phase >= period - 1e-9 * period) phase = 0;
    }
  }
}

/** The bar along the lower edge of a rectangle of the frame, `fraction` of its length filled from the start. */
const barQuad = (o: Origin, hw: number, hh: number, px: number, fraction: number): Point[] =>
  quad(o, -hw, -hw + 2 * hw * fraction, -hh, -hh + Math.min(BAR_PX * px, 2 * hh));

/** The slot index of a rack: `(vertical * sides + side) * levels + level`. */
const slotOf = (shape: RackShape, vertical: number, side: number, level: number): number =>
  (vertical * shape.sides.length + side) * shape.levels.length + level;

/** Rack slots are drawn one by one at true size, unless there are more than `RACK_STRIPES_MAX` (`rackStriped`). */
const stripesOf = (shape: RackShape, detail: Detail): boolean => detail === "true" && rackStriped(shape);

/** The rectangle of a slot's stripe in the frame: along its cell, across its level's share of the band. */
function stripe(band: Band, depth: number, levels: number, level: number, cell: { a0: number; a1: number }) {
  const step = depth / levels,
    from = band.edge + band.outward * level * step,
    to = from + band.outward * step;
  return { a0: cell.a0, a1: cell.a1, b0: Math.min(from, to), b1: Math.max(from, to) };
}

/** The bounds of a group's cells, or null when none of its verticals has an aisle node. */
function groupRange(cells: readonly ({ a0: number; a1: number } | null)[], from: number, to: number) {
  let a0 = Infinity,
    a1 = -Infinity;
  for (let v = from; v < to; v++) {
    const cell = cells[v];
    if (cell) {
      a0 = Math.min(a0, cell.a0);
      a1 = Math.max(a1, cell.a1);
    }
  }
  return a0 <= a1 ? { a0, a1 } : null;
}

/**
 * What of an outlined item does not change with the frame, drawn into the static layer after the floor: a rack's
 * bands, cross bars and empty slots, a staging area's outline and empty cells, a dock's bracket. `nodes` gives a
 * dock the side of its node.
 */
export function drawOutlinedFrame(
  g: Graphics,
  item: FacilityItem,
  scale: number,
  detail: Detail,
  nodes?: ReadonlyMap<string, MapNode>,
): void {
  const shape = item.shape,
    px = 1 / scale;
  if (!shape) return;
  if (shape.kind === "dock") {
    const box = footprintBox(item, scale);
    drawBracket(g, dockBracket(item, nodeOf(item, nodes), tiny(item, scale) ? box : undefined).path, scale);
    return;
  }
  if (tiny(item, scale)) {
    const box = footprintBox(item, scale),
      o = originOf(box),
      corners = quad(o, -box.hw, box.hw, -box.hh, box.hh);
    if (shape.kind === "rack") g.poly(flat(corners)).fill(PALETTE.rackBand).stroke({ color: PALETTE.rackFrame, width: EDGE_PX * px });
    else if (shape.kind === "staging_area") {
      dashedPolygon(g, flat(corners), DASH_PX * px, GAP_PX * px);
      g.stroke({ color: PALETTE.stagingOutline, width: EDGE_PX * px });
    }
    g.poly(flat(barQuad(o, box.hw, box.hh, px, 1))).fill({ color: PALETTE.stagingCell, alpha: 0.6 });
    return;
  }
  if (shape.kind === "rack") frameRack(g, item, shape, scale, detail);
  else if (shape.kind === "staging_area") frameStaging(g, item, shape, scale, detail);
}

/** A dock's bracket: its three sides (`dockBracket(...).path`, in metres) stroked in `PALETTE.dockBracket`. An empty dock is this alone. */
export function drawBracket(g: Graphics, path: readonly Point[], scale: number): void {
  if (!path.length) return;
  g.moveTo(path[0]!.x, path[0]!.y);
  for (const p of path.slice(1)) g.lineTo(p.x, p.y);
  g.stroke({ color: PALETTE.dockBracket, width: BRACKET_PX / scale, join: "miter", cap: "butt" });
}

function frameRack(g: Graphics, item: FacilityItem, shape: RackShape, scale: number, detail: Detail): void {
  const px = 1 / scale,
    o = originOf(item),
    local = rackLocal(item, shape),
    cells = cellsAlong(item, shape),
    stripes = stripesOf(shape, detail);
  for (const band of local.bands)
    g.poly(flat(quad(o, -local.half, local.half, band.b0, band.b1)))
      .fill(PALETTE.rackBand)
      .stroke({ color: PALETTE.rackFrame, width: LINE_PX * px });
  // the boundaries: every vertical's at true size, those of the groups at symbol level; thicker at a span boundary
  const marks: { vertical: number; along: number }[] = [];
  if (stripes) {
    for (let v = 0; v < shape.verticals; v++) if (cells[v]) marks.push({ vertical: v, along: cells[v]!.a0 });
    const last = cells.findLastIndex((c) => c !== null);
    if (last >= 0) marks.push({ vertical: last + 1, along: cells[last]!.a1 });
  } else {
    let end: { vertical: number; along: number } | null = null;
    for (const group of rackGroups(shape, scale)) {
      const range = groupRange(cells, group.from, group.to);
      if (!range) continue;
      marks.push({ vertical: group.from, along: range.a0 });
      end = { vertical: group.to, along: range.a1 };
    }
    if (end) marks.push(end);
  }
  const span = shape.placesPerSpan;
  for (const [thick, width] of [
    [false, CROSS_PX],
    [true, SPAN_PX],
  ] as const) {
    let any = false;
    for (const mark of marks) {
      if ((span > 0 && mark.vertical % span === 0) !== thick) continue;
      for (const band of local.bands) {
        const a = at(o, mark.along, band.b0),
          b = at(o, mark.along, band.b1);
        g.moveTo(a.x, a.y).lineTo(b.x, b.y);
        any = true;
      }
    }
    if (any) g.stroke({ color: PALETTE.rackFrame, width: width * px });
  }
  if (!stripes || !local.known) return;
  // the empty slots: one stripe per level in each cell of each band
  const depth = shape.depth!,
    levels = shape.levels.length;
  for (const cell of cells)
    if (cell)
      for (const band of local.bands)
        for (let level = 0; level < levels; level++) {
          const s = stripe(band, depth, levels, level, cell);
          g.poly(flat(quad(o, s.a0, s.a1, s.b0, s.b1)));
        }
  g.stroke({ color: PALETTE.rackFrame, width: LINE_PX * px, alpha: 0.4 });
}

/** The cells of a staging area are drawn: at true size always, at symbol level when each is `CELL_MIN_PX` wide. */
const cellsShown = (shape: StagingShape, scale: number, detail: Detail): boolean =>
  shape.cells.some((c) => c !== null) &&
  (detail === "true" || Math.min(shape.cell.along, shape.cell.across) * scale >= CELL_MIN_PX);

function frameStaging(g: Graphics, item: FacilityItem, shape: StagingShape, scale: number, detail: Detail): void {
  const px = 1 / scale,
    o = originOf(item),
    hw = item.width / 2,
    hh = item.depth / 2;
  dashedPolygon(g, flat(quad(o, -hw, hw, -hh, hh)), DASH_PX * px, GAP_PX * px);
  g.stroke({ color: PALETTE.stagingOutline, width: EDGE_PX * px });
  if (!cellsShown(shape, scale, detail)) {
    g.poly(flat(barQuad(o, hw, hh, px, 1))).fill({ color: PALETTE.stagingCell, alpha: 0.6 });
    return;
  }
  for (const p of shape.cells)
    if (p) g.poly(flat(quad({ ...o, x: p.x, y: p.y }, -shape.cell.along / 2, shape.cell.along / 2, -shape.cell.across / 2, shape.cell.across / 2)));
  g.stroke({ color: PALETTE.stagingCell, width: LINE_PX * px });
}

/**
 * What changes with the frame, drawn above the static layer: a rack's occupied and reserved slots (grouped bars at
 * symbol level), a staging area's cells, a dock's truck with its cab and load (`drawTruck`). A slot that is occupied
 * or leaving is filled with the pallet colour, a reserved one outlined in it.
 */
export function drawOutlinedFill(
  g: Graphics,
  item: FacilityItem,
  scale: number,
  detail: Detail,
  nodes?: ReadonlyMap<string, MapNode>,
): void {
  const shape = item.shape,
    px = 1 / scale;
  if (!shape) return;
  if (shape.kind === "dock") return fillDock(g, item, shape, scale, nodes);
  const fill = item.fill;
  if (!fill) return;
  if (tiny(item, scale)) {
    const box = footprintBox(item, scale);
    if (fill.occupied > 0)
      g.poly(flat(barQuad(originOf(box), box.hw, box.hh, px, share(fill)))).fill(PALETTE.pallet);
    return;
  }
  if (shape.kind === "rack") fillRack(g, item, shape, fill, scale, detail);
  else if (shape.kind === "staging_area") fillStaging(g, item, shape, fill, scale, detail);
}

/** Fills the slots of a cell list: occupied (and leaving) filled, reserved outlined; both in one path each. */
function paint(g: Graphics, filled: Point[][], outlinedCells: Point[][], px: number): void {
  if (filled.length) {
    for (const cell of filled) g.poly(flat(cell));
    g.fill(PALETTE.pallet);
  }
  if (outlinedCells.length) {
    for (const cell of outlinedCells) g.poly(flat(cell));
    g.stroke({ color: PALETTE.pallet, width: EDGE_PX * px });
  }
}

function fillRack(g: Graphics, item: FacilityItem, shape: RackShape, fill: Fill, scale: number, detail: Detail): void {
  const px = 1 / scale,
    o = originOf(item),
    local = rackLocal(item, shape),
    cells = cellsAlong(item, shape);
  if (stripesOf(shape, detail) && local.known) {
    const depth = shape.depth!,
      levels = shape.levels.length,
      filled: Point[][] = [],
      reserved: Point[][] = [];
    for (let v = 0; v < shape.verticals; v++) {
      const cell = cells[v];
      if (!cell) continue;
      for (let side = 0; side < local.bands.length; side++)
        for (let level = 0; level < levels; level++) {
          const state = fill.slots[slotOf(shape, v, side, level)] ?? 0;
          if (state === 0) continue;
          const s = stripe(local.bands[side]!, depth, levels, level, cell),
            inset = Math.min(px, (s.b1 - s.b0) / 4, (s.a1 - s.a0) / 4);
          (state === 2 ? reserved : filled).push(quad(o, s.a0 + inset, s.a1 - inset, s.b0 + inset, s.b1 - inset));
        }
    }
    paint(g, filled, reserved, px);
    return;
  }
  // grouped: each group's bar in both bands to its share of the band's depth, from the back edge toward the aisle
  const filled: Point[][] = [];
  for (const group of rackGroups(shape, scale)) {
    if (group.occupied === 0 || group.total === 0) continue;
    const range = groupRange(cells, group.from, group.to);
    if (!range) continue;
    const part = Math.min(1, group.occupied / group.total);
    for (const band of local.bands) {
      const depth = band.b1 - band.b0,
        reach = depth * part;
      filled.push(
        band.outward === 1
          ? quad(o, range.a0, range.a1, band.b1 - reach, band.b1)
          : quad(o, range.a0, range.a1, band.b0, band.b0 + reach),
      );
    }
  }
  paint(g, filled, [], px);
}

function fillStaging(g: Graphics, item: FacilityItem, shape: StagingShape, fill: Fill, scale: number, detail: Detail): void {
  const px = 1 / scale,
    o = originOf(item);
  if (!cellsShown(shape, scale, detail)) {
    if (fill.occupied > 0)
      g.poly(flat(barQuad(o, item.width / 2, item.depth / 2, px, share(fill)))).fill(PALETTE.pallet);
    return;
  }
  const filled: Point[][] = [],
    reserved: Point[][] = [],
    inset = Math.min(px, shape.cell.along / 4, shape.cell.across / 4);
  shape.cells.forEach((p, n) => {
    const state = fill.slots[n] ?? 0;
    if (!p || state === 0) return;
    const cell = quad(
      { ...o, x: p.x, y: p.y },
      -shape.cell.along / 2 + inset,
      shape.cell.along / 2 - inset,
      -shape.cell.across / 2 + inset,
      shape.cell.across / 2 - inset,
    );
    (state === 2 ? reserved : filled).push(cell);
  });
  paint(g, filled, reserved, px);
}

/**
 * The truck of a dock as `drawTruck` draws it: `truckBox`, turned so that its x runs along the truck's length toward
 * its front, the dock's closed end (the side opposite the bracket's open one, where the yard lies).
 */
export function truckFrame(item: FacilityItem, scale: number, nodes?: ReadonlyMap<string, MapNode>): Rect {
  const box = truckBox(item),
    o = originOf(box);
  const open = dockBracket(item, nodeOf(item, nodes), tiny(item, scale) ? footprintBox(item, scale) : undefined).open;
  const mid = { x: (open[0].x + open[1].x) / 2, y: (open[0].y + open[1].y) / 2 },
    a = (mid.x - o.x) * o.c + (mid.y - o.y) * o.s,
    b = -(mid.x - o.x) * o.s + (mid.y - o.y) * o.c;
  // the open side is an end of the box's x or of its y; the front is the other end of that axis
  const along = Math.abs(a) >= Math.abs(b),
    turn = along ? (a > 0 ? Math.PI : 0) : b > 0 ? -Math.PI / 2 : Math.PI / 2;
  return {
    x: box.x,
    y: box.y,
    hw: along ? box.hw : box.hh,
    hh: along ? box.hh : box.hw,
    rotation: box.rotation + turn,
  };
}

/**
 * The truck of a dock (`drawTruck` in `truckFrame`), loaded to its order's progress, `loaded / quantity`, when the
 * order it serves is recorded with its quantity (so that a truck whose order is complete looks full), else to its bed's
 * `loaded / capacity`; nothing for an empty dock.
 */
function fillDock(
  g: Graphics,
  item: FacilityItem,
  shape: DockShape,
  scale: number,
  nodes: ReadonlyMap<string, MapNode> | undefined,
): void {
  const truck = shape.truck;
  if (!truck) return;
  drawTruck(g, truckFrame(item, scale, nodes), truck.progress ?? share(truck.fill), scale);
}
