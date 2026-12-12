import type { Graphics } from "pixi.js";
import type { Point } from "../project";
import {
  OUTLINED,
  SYMBOL_PX,
  naturalCompare,
  type Detail,
  type FacilityItem,
  type FacilityKind,
  type Fill,
  type LineShape,
  type MapModel,
  type MapNode,
  type Shown,
} from "../map/model";
import { dashedPolygon, footprintBox } from "./holders";
import { PALETTE } from "./palette";
import { bolt } from "./vehicle";

/**
 * The kinds that have a sprite. Any other kind keeps the plain glyph of a kind the map does not know: the scene and
 * `pickMap` draw and pick the items of those as glyphs, since `drawFacility` would draw them as a charging station.
 * The outlined kinds (`OUTLINED`) are drawn by `holders.ts`, not by `drawFacility`.
 */
export const DRAWN: ReadonlySet<FacilityKind> = new Set<FacilityKind>([
  "buffer",
  "parking_area",
  "charging_station",
  "rack",
  "staging_area",
  "dock",
  "stand",
  "production_line",
]);

/**
 * The nodes that a facility sprite covers: those of the small kinds (a buffer's or stand's bay square, a line's
 * output square, the inside of a parking area or charging station). The nodes of an outlined kind stay drawn at true size.
 */
export const boundToSprite = (sprites: readonly FacilityItem[]): Set<string> =>
  new Set(sprites.filter((f) => !OUTLINED.has(f.kind)).flatMap((f) => f.nodes));

/** Pixels of the white square drawn on the node a buffer or stand is bound to. */
export const BAY_PX = 10;
/** Pixels kept between a small symbol (buffer, stand, production line) and the bay square of its node. */
const CLEAR_PX = 4;
/** Pixels kept between the symbols of two small kinds bound to one node, and the rounding error allowed in it. */
const SMALL_GAP_PX = 2;
const TOUCH_PX = 1e-6;
/** Pixels of the height of an empty parking or charging symbol. */
const HOLDER_PX = 30;
/** Pixels between the vehicles standing on a parking or charging symbol and its outline, along the row. */
const HOLDER_PAD_PX = 4;
/** Pixels from the node to the bottom of such a symbol with vehicles on it, and of the row of its mark. */
const HOLDER_REACH_PX = 14;
const MARK_ROW_PX = 18;
/** Metres of the output square of a production line at true-size level (the footprint of a stand's default). */
const OUTPUT_M = 1;
/** Pixels between a box and its texts, and of a line of text. */
const TEXT_GAP_PX = 2;
const LINE_PX = 14;

/** A rectangle in metres: `2 hw` by `2 hh` centred on (x, y), turned by `rotation`. */
export interface Rect extends Point {
  hw: number;
  hh: number;
  rotation: number;
}
/** Where a facility is drawn, in metres. */
export interface FacilityBox extends Rect {
  /** The centre of the "P" or the bolt, and its height. */
  mark: Point;
  markSize: number;
  /** Symbol level: vehicles fanned out on the facility's position stand in the symbol, below its mark. */
  holds: boolean;
}

/**
 * The half sides in pixels of the symbol of a small kind (design §7): a buffer, a stand or a production line, which
 * stand beside their node, clear of its bay square, with their fan-out offset; null for any other kind.
 */
export function smallHalf(kind: FacilityKind): { hw: number; hh: number } | null {
  if (kind === "buffer") return { hw: SYMBOL_PX.buffer / 2, hh: SYMBOL_PX.buffer / 2 };
  if (kind === "stand") return { hw: SYMBOL_PX.stand / 2, hh: SYMBOL_PX.stand / 2 };
  if (kind === "production_line") return { hw: SYMBOL_PX.line / 2, hh: SYMBOL_PX.line / 4 };
  return null;
}

/** The shown states of a vehicle standing at a parking area or charging station rather than passing it. */
const AT_REST = new Set<Shown>(["idle", "charging", "resting", "working"]);

const key = (p: Point): string => `${p.x.toFixed(6)}|${p.y.toFixed(6)}`;

/** The nodes of the map a facility is bound to, in binding order. */
export const boundNodes = (facility: FacilityItem, nodes: ReadonlyMap<string, MapNode>): MapNode[] =>
  facility.nodes.flatMap((id) => {
    const node = nodes.get(id);
    return node ? [node] : [];
  });

/** The facilities whose symbols or texts would meet, as indexes of one model. */
interface Groups {
  /** The small kinds bound to each node (their first), in natural id order. */
  byNode: Map<string, FacilityItem[]>;
  /**
   * The group of each facility, itself included: those sharing its position and, for a small kind, the small kinds
   * bound to its node; by fan-out offset, then natural id.
   */
  texts: Map<string, FacilityItem[]>;
}
/** The groups of a model, built once per model object: the scene asks for every facility on every frame. */
const groupsOf = new WeakMap<MapModel, Groups>();
function groups(map: MapModel): Groups {
  let found = groupsOf.get(map);
  if (found) return found;
  const byKey = new Map<string, FacilityItem[]>(),
    byNode = new Map<string, FacilityItem[]>();
  const add = (index: Map<string, FacilityItem[]>, k: string, f: FacilityItem) =>
    (index.get(k) ?? index.set(k, []).get(k)!).push(f);
  for (const f of map.facilities) {
    add(byKey, key(f), f);
    if (smallHalf(f.kind) && f.nodes[0] !== undefined) add(byNode, f.nodes[0], f);
  }
  for (const members of byNode.values()) members.sort((a, b) => naturalCompare(a.id, b.id));
  const texts = new Map<string, FacilityItem[]>();
  for (const f of map.facilities) {
    const members = new Set(byKey.get(key(f)));
    if (smallHalf(f.kind) && f.nodes[0] !== undefined)
      for (const other of byNode.get(f.nodes[0])!) members.add(other);
    texts.set(f.id, [...members].sort((a, b) => a.offset.x - b.offset.x || naturalCompare(a.id, b.id)));
  }
  found = { byNode, texts };
  groupsOf.set(map, found);
  return found;
}

/**
 * The centre of a small kind's symbol in pixels, x right and y up, relative to its position (design §7): its position
 * plus its fan-out offset, moved along the direction from its node until it is `CLEAR_PX` clear of the node's bay
 * square; then moved on in that direction until it is `SMALL_GAP_PX` clear of the symbols of the small kinds bound to
 * the same node before it in natural id order, so that those of one node form a row away from it.
 */
function smallCentre(
  facility: FacilityItem,
  map: MapModel,
  nodes: ReadonlyMap<string, MapNode>,
  scale: number,
): Point {
  const first = facility.nodes[0];
  const bay = first === undefined ? undefined : nodes.get(first);
  const origin = bay ?? facility;
  const group = (first === undefined ? undefined : groups(map).byNode.get(first)) ?? [facility];
  const placed: (Point & { hw: number; hh: number })[] = [];
  let own: Point = { x: 0, y: 0 };
  for (const item of group) {
    const { hw, hh } = smallHalf(item.kind)!;
    // pixels, relative to the node
    let c = { x: (item.x - origin.x) * scale + item.offset.x, y: (item.y - origin.y) * scale - item.offset.y };
    const length = Math.hypot(c.x, c.y);
    const d = length > 0 ? { x: c.x / length, y: c.y / length } : { x: 0, y: 1 };
    // moves along `d` from a point until the symbol is clear by `dx` across and `dy` up, the first axis to be so
    const out = (from: Point, dx: number, dy: number): Point => {
      const t = Math.min(d.x ? dx / Math.abs(d.x) : Infinity, d.y ? dy / Math.abs(d.y) : Infinity);
      return { x: from.x + d.x * t, y: from.y + d.y * t };
    };
    const reachX = hw + BAY_PX / 2 + CLEAR_PX,
      reachY = hh + BAY_PX / 2 + CLEAR_PX;
    if (bay && Math.abs(c.x) < reachX && Math.abs(c.y) < reachY) c = out({ x: 0, y: 0 }, reachX, reachY);
    // A move puts the symbol `SMALL_GAP_PX` beyond the one it met, along its own direction from the node; a symbol it
    // then meets is met on a later pass. Closer than that by more than a rounding error counts as meeting, so that a
    // symbol just moved is not met again by its own rounding (which would leave the later ones untested).
    const apartOf = (p: { hw: number; hh: number }) => ({
      x: hw + p.hw + SMALL_GAP_PX,
      y: hh + p.hh + SMALL_GAP_PX,
    });
    const meets = (p: Point & { hw: number; hh: number }) => {
      const apart = apartOf(p);
      return Math.abs(c.x - p.x) < apart.x - TOUCH_PX && Math.abs(c.y - p.y) < apart.y - TOUCH_PX;
    };
    for (let pass = 0; pass < 4 * (placed.length + 1); pass++) {
      const hit = placed.find(meets);
      if (!hit) break;
      const apart = apartOf(hit);
      c = out(hit, apart.x, apart.y);
    }
    placed.push({ ...c, hw, hh });
    if (item.id === facility.id) own = c;
  }
  return { x: own.x - (facility.x - origin.x) * scale, y: own.y - (facility.y - origin.y) * scale };
}

/**
 * The rectangle a facility is drawn in. An outlined kind (rack, staging area, dock): its footprint at both levels, each
 * side at least `OUTLINE_MIN_PX` pixels (P2). Otherwise, true-size level: its footprint. Symbol level: a symbol of fixed pixel
 * size at its position plus its fan-out offset; that of a small kind (buffer, stand, production line) is placed by
 * `smallCentre`; a parking area or charging
 * station that is not fanned out grows to hold the vehicles fanned out on its position, its mark in a row above them.
 */
export function facilityBox(
  facility: FacilityItem,
  map: MapModel,
  nodes: ReadonlyMap<string, MapNode>,
  scale: number,
  detail: Detail,
): FacilityBox {
  if (OUTLINED.has(facility.kind)) return footprintBox(facility, scale);
  if (detail === "true") {
    const size = Math.min(facility.width, facility.depth) * 0.25,
      c = Math.cos(facility.rotation),
      s = Math.sin(facility.rotation),
      a = -facility.width / 2 + size * 0.7,
      b = -facility.depth / 2 + size * 0.7;
    return {
      x: facility.x,
      y: facility.y,
      hw: facility.width / 2,
      hh: facility.depth / 2,
      rotation: facility.rotation,
      mark: { x: facility.x + a * c - b * s, y: facility.y + a * s + b * c },
      markSize: size,
      holds: false,
    };
  }
  const px = 1 / scale;
  // the centre in pixels, x right and y up, relative to the true position
  let cx = facility.offset.x,
    cy = -facility.offset.y,
    hw: number,
    hh: number,
    markY = 0,
    markSize = 16,
    holds = false;
  const small = smallHalf(facility.kind);
  if (small) {
    ({ x: cx, y: cy } = smallCentre(facility, map, nodes, scale));
    ({ hw, hh } = small);
  } else {
    const here = facility.offset.x === 0 && facility.offset.y === 0 ? key(facility) : null;
    // only vehicles at rest there: one passing through or waiting to cross does not resize the symbol
    const spread = map.vehicles
      .filter((v) => here !== null && AT_REST.has(v.shown) && key(v) === here)
      .reduce((m, v) => Math.max(m, Math.abs(v.offset.x) + SYMBOL_PX.vehicle / 2 + HOLDER_PAD_PX), 0);
    if (spread > 0) {
      // the vehicles in a row across the node, the mark in a row above them
      holds = true;
      hw = Math.max(spread, SYMBOL_PX.facility / 2);
      hh = HOLDER_REACH_PX + MARK_ROW_PX / 2;
      cy += MARK_ROW_PX / 2;
      markY = HOLDER_REACH_PX + MARK_ROW_PX / 2;
      markSize = MARK_ROW_PX - 4;
    } else {
      hw = SYMBOL_PX.facility / 2;
      hh = HOLDER_PX / 2;
    }
  }
  return {
    x: facility.x + cx * px,
    y: facility.y + cy * px,
    hw: hw * px,
    hh: hh * px,
    rotation: 0,
    mark: { x: facility.x + facility.offset.x * px, y: facility.y + (markY - facility.offset.y) * px },
    markSize: markSize * px,
    holds,
  };
}

/** Where a facility's name and count go, in metres; `anchorY` 1 puts a text above its point, 0 below. */
export interface FacilityLabels {
  name: Point & { anchorY: number };
  count: Point & { anchorY: number };
}

/**
 * The name above the box and the count below it; both on the side away from a buffer's node when the node is
 * above or below the box, and both above a symbol that holds vehicles (their short labels are below). Of the
 * facilities of a group (those sharing a position, and the small kinds bound to one node), every second one moves its
 * texts out by a line, so that their names do not overlap; the small kinds of one node in a row above or below it put
 * their texts beyond the end of the row, two lines each in natural id order, so that no text lies on another buffer
 * of the row.
 */
export function facilityLabels(
  facility: FacilityItem,
  box: FacilityBox,
  map: MapModel,
  nodes: ReadonlyMap<string, MapNode>,
  scale: number,
  detail: Detail = "symbol",
): FacilityLabels {
  const px = 1 / scale;
  let { top, bottom } = boxExtent(box);
  const bay = smallHalf(facility.kind) ? boundNodes(facility, nodes)[0] : undefined;
  const side = box.holds
    ? "above"
    : bay && Math.abs(box.y - bay.y) > Math.abs(box.x - bay.x)
      ? box.y > bay.y
        ? "above"
        : "below"
      : "split";
  const group = groups(map).texts.get(facility.id) ?? [facility];
  const index = group.findIndex((f) => f.id === facility.id);
  let out = (index % 2) * LINE_PX;
  if (smallHalf(facility.kind) && side !== "split" && group.length > 1) {
    for (const other of group) {
      if (other.id === facility.id) continue;
      const extent = boxExtent(facilityBox(other, map, nodes, scale, detail));
      top = Math.max(top, extent.top);
      bottom = Math.min(bottom, extent.bottom);
    }
    out = 2 * index * LINE_PX;
  }
  const above = top + TEXT_GAP_PX * px,
    below = bottom - TEXT_GAP_PX * px;
  const place = (y: number, anchorY: number) => ({ x: box.x, y, anchorY });
  if (side === "above") return { count: place(above + out * px, 1), name: place(above + (out + LINE_PX) * px, 1) };
  if (side === "below") return { name: place(below - out * px, 0), count: place(below - (out + LINE_PX) * px, 0) };
  return { name: place(above + out * px, 1), count: place(below - out * px, 0) };
}

/** A text's point in metres: `anchorY` 1 puts the text above it, 0 below. */
export type TextAnchor = Point & { anchorY: number };

/**
 * Where a facility's name and count may go, in metres, in the order the label placer tries them (`labels.ts`). The
 * name: where `facilityLabels` puts it, then a line further out, then on the other side of the box. The count: where
 * `facilityLabels` puts it, then a line further out; the placer tries beside the name last.
 */
export function facilityLabelCandidates(
  labels: FacilityLabels,
  box: Rect,
  scale: number,
): { name: TextAnchor[]; count: TextAnchor[] } {
  const px = 1 / scale;
  const further = (t: TextAnchor): TextAnchor => ({ ...t, y: t.y + (t.anchorY === 1 ? LINE_PX : -LINE_PX) * px });
  const { top, bottom } = boxExtent(box);
  const opposite: TextAnchor =
    labels.name.anchorY === 1
      ? { x: box.x, y: bottom - TEXT_GAP_PX * px, anchorY: 0 }
      : { x: box.x, y: top + TEXT_GAP_PX * px, anchorY: 1 };
  return { name: [labels.name, further(labels.name), opposite], count: [labels.count, further(labels.count)] };
}

/** The point lies inside the drawn rectangle. */
export function hitsFacility(box: Rect, point: Point): boolean {
  const dx = point.x - box.x,
    dy = point.y - box.y,
    c = Math.cos(box.rotation),
    s = Math.sin(box.rotation);
  return Math.abs(dx * c + dy * s) <= box.hw && Math.abs(-dx * s + dy * c) <= box.hh;
}

/** A point of the box's frame, `a` along its width and `b` along its depth from its centre. */
const local = (box: Rect, a: number, b: number): Point => {
  const c = Math.cos(box.rotation),
    s = Math.sin(box.rotation);
  return { x: box.x + a * c - b * s, y: box.y + a * s + b * c };
};
const corners = (box: Rect): number[] =>
  [
    [-1, -1],
    [1, -1],
    [1, 1],
    [-1, 1],
  ].flatMap(([a, b]) => {
    const p = local(box, a! * box.hw, b! * box.hh);
    return [p.x, p.y];
  });

/** The highest and lowest y of the box and its top-right corner. */
export function boxExtent(box: Rect): { top: number; bottom: number; corner: Point } {
  const ys = corners(box).filter((_, i) => i % 2 === 1);
  return { top: Math.max(...ys), bottom: Math.min(...ys), corner: local(box, box.hw, box.hh) };
}

/**
 * The bar of a buffer (design §7): the lower part of its box, filled to `occupied / capacity` from its lower edge;
 * null when it holds nothing or its fill is not known.
 */
export function bufferBar(facility: { fill: Pick<Fill, "occupied" | "capacity"> | null }, box: Rect): Rect | null {
  const fill = facility.fill;
  if (fill === null || !(fill.capacity > 0) || !(fill.occupied > 0)) return null;
  const hh = box.hh * Math.min(1, fill.occupied / fill.capacity),
    centre = local(box, 0, hh - box.hh);
  return { x: centre.x, y: centre.y, hw: box.hw, hh, rotation: box.rotation };
}

/** What a stand's square shows: `occupied` when a pallet stands on it, `reserved` when a mission holds it. */
const squareOf = (fill: Fill | null): "occupied" | "reserved" | "free" =>
  fill !== null && fill.occupied > 0 ? "occupied" : fill !== null && fill.reserved > 0 ? "reserved" : "free";

/**
 * A stand's square (design §7), also the output square of a production line: filled with the pallet colour when a
 * pallet stands on it, outlined in the pallet colour when a mission holds it, empty when free.
 */
function drawSquare(g: Graphics, flat: number[], fill: Fill | null, px: number): void {
  const state = squareOf(fill);
  g.poly(flat).fill(state === "occupied" ? PALETTE.pallet : PALETTE.bay);
  outlined(g, flat, state === "reserved" ? PALETTE.pallet : PALETTE.stand, px, state === "reserved" ? 2.5 : 1.5);
}

/** The output square of a production line: a stand's square on the line's first node (the line's centre without one). */
export function outputBox(
  item: FacilityItem,
  nodes: ReadonlyMap<string, MapNode>,
  scale: number,
  detail: Detail,
): Rect | null {
  if (item.shape?.kind !== "production_line") return null;
  const at = boundNodes(item, nodes)[0] ?? item,
    half = detail === "true" ? OUTPUT_M / 2 : SYMBOL_PX.stand / 2 / scale;
  return { x: at.x, y: at.y, hw: half, hh: half, rotation: 0 };
}

/**
 * The mark of a production line (design §7): `play` while it produces, `pause` while a pallet awaits pickup, none when
 * it is free, in a state this map does not know, or for any other item.
 */
export function lineMark(item: FacilityItem): "play" | "pause" | null {
  if (item.shape?.kind !== "production_line") return null;
  return item.shape.state === "producing" ? "play" : item.shape.state === "awaiting_pickup" ? "pause" : null;
}

/**
 * The body of a production line: three roller lines across it, at the end away from its mark, and the mark of its
 * state (`lineMark`) at the other, in the frame of its box whose longer side is its length.
 */
function drawLineBody(g: Graphics, item: FacilityItem, box: FacilityBox, px: number): void {
  const long = box.hw >= box.hh,
    length = long ? box.hw : box.hh,
    width = long ? box.hh : box.hw;
  // a point `u` along the length and `v` across it, from the centre, in metres
  const at = (u: number, v: number): Point => (long ? local(box, u, v) : local(box, v, u));
  g.poly(corners(box)).fill(PALETTE.line);
  for (const u of [-0.7, -0.45, -0.2]) {
    const from = at(u * length, -width),
      to = at(u * length, width);
    g.moveTo(from.x, from.y).lineTo(to.x, to.y);
  }
  g.stroke({ color: PALETTE.lineOutline, width: 1 * px });
  const mark = lineMark(item),
    s = width * 0.55,
    c = length * 0.5;
  if (mark === "play")
    g.poly(flatOf([at(c - 0.6 * s, -s), at(c + s, 0), at(c - 0.6 * s, s)])).fill(PALETTE.lineProducing);
  if (mark === "pause")
    for (const side of [-1, 1]) {
      const left = c + side * 0.7 * s - 0.25 * s,
        right = c + side * 0.7 * s + 0.25 * s;
      g.poly(flatOf([at(left, -s), at(right, -s), at(right, s), at(left, s)])).fill(PALETTE.lineAwaiting);
    }
  outlined(g, corners(box), PALETTE.lineOutline, px);
}
const flatOf = (points: readonly Point[]): number[] => points.flatMap((p) => [p.x, p.y]);

/**
 * A small footprint (design §7): a buffer as its box with the bar of its pallets in `PALETTE.pallet` and the bay
 * square on its node; a stand as a square (`drawSquare`) with the bay square; a production line as its body with the
 * output square on its node, where a bay square would be. Text is the caller's.
 */
export function drawSmall(
  g: Graphics,
  item: FacilityItem,
  box: FacilityBox,
  nodes: ReadonlyMap<string, MapNode>,
  scale: number,
  detail: Detail = "symbol",
): void {
  const px = 1 / scale;
  if (item.kind === "production_line") {
    drawLineBody(g, item, box, px);
    const output = outputBox(item, nodes, scale, detail),
      shape = item.shape as LineShape;
    if (output && boundNodes(item, nodes).length > 0) drawSquare(g, corners(output), shape.output, px);
  } else if (item.kind === "stand") drawSquare(g, corners(box), item.fill, px);
  else {
    g.poly(corners(box)).fill(PALETTE.buffer);
    const bar = bufferBar(item, box);
    if (bar) g.poly(corners(bar)).fill(PALETTE.pallet);
    outlined(g, corners(box), PALETTE.bufferOutline, px);
  }
  // the first node of a line carries its output square, not a bay square
  for (const bay of boundNodes(item, nodes).slice(item.kind === "production_line" ? 1 : 0))
    g.rect(bay.x - (BAY_PX / 2) * px, bay.y - (BAY_PX / 2) * px, BAY_PX * px, BAY_PX * px)
      .fill(PALETTE.bay)
      .stroke({ color: item.kind === "buffer" ? PALETTE.bufferOutline : PALETTE.stand, width: 2 * px });
}

/**
 * A facility (spec section 5.4): a buffer, a stand or a production line as a small footprint (`drawSmall`); a parking
 * area as a dashed outline with a "P"; a charging station as a filled outline with a bolt. Text is the caller's.
 */
export function drawFacility(
  g: Graphics,
  facility: FacilityItem,
  box: FacilityBox,
  nodes: ReadonlyMap<string, MapNode>,
  scale: number,
  detail: Detail = "symbol",
): void {
  const px = 1 / scale;
  if (smallHalf(facility.kind)) {
    drawSmall(g, facility, box, nodes, scale, detail);
    return;
  }
  if (facility.kind === "parking_area") {
    g.poly(corners(box))
      .fill({ color: PALETTE.bay, alpha: 0.6 })
      .stroke({ color: PALETTE.outline, width: 3.5 * px });
    dashedPolygon(g, corners(box), 4 * px, 3 * px);
    g.stroke({ color: PALETTE.parking, width: 1.5 * px });
    drawP(g, box.mark, box.markSize, Math.max(2.5 * px, box.markSize * 0.17));
    return;
  }
  g.poly(corners(box)).fill(PALETTE.chargingStation);
  outlined(g, corners(box), PALETTE.chargingOutline, px);
  g.poly(bolt(box.mark, box.markSize)).fill(PALETTE.chargingOutline);
}

/**
 * A thin line from the bay square of a small kind to its centre, drawn below every facility: the box and the bay
 * square (the output square of a line) cover its ends, so only the part where they do not touch shows.
 */
export function drawBayLines(
  g: Graphics,
  facility: FacilityItem,
  box: FacilityBox,
  nodes: ReadonlyMap<string, MapNode>,
  scale: number,
): void {
  if (!smallHalf(facility.kind)) return;
  const bays = boundNodes(facility, nodes);
  for (const bay of bays) g.moveTo(bay.x, bay.y).lineTo(box.x, box.y);
  if (bays.length) g.stroke({ color: facility.kind === "buffer" ? PALETTE.bufferOutline : PALETTE.stand, width: 1.5 / scale });
}

/** A coloured outline over a wider white one: the light outline every sprite carries. */
function outlined(g: Graphics, flat: number[], color: number, px: number, width = 1.5): void {
  g.poly(flat)
    .stroke({ color: PALETTE.outline, width: 3.5 * px })
    .poly(flat)
    .stroke({ color, width: width * px });
}

/** A bold "P" drawn with lines, `height` metres tall, centred on `at`. */
function drawP(g: Graphics, at: Point, height: number, stroke: number): void {
  const h = height / 2,
    left = at.x - h * 0.45,
    bowl = h / 2;
  g.moveTo(left, at.y - h)
    .lineTo(left, at.y + h)
    .lineTo(at.x + h * 0.05, at.y + h)
    .arc(at.x + h * 0.05, at.y + h - bowl, bowl, Math.PI / 2, -Math.PI / 2, true)
    .lineTo(left, at.y)
    .stroke({ color: PALETTE.parking, width: stroke, cap: "butt", join: "round" });
}
