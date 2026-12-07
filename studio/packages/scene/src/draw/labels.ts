/**
 * The label placer of the map: pure, in screen pixels (x right, y down), with no dependency on Pixi.
 *
 * Requests are placed greedily in the order given. A request takes the first of its candidates whose rectangle
 * overlaps no label placed before it and, unless it ignores obstacles, no obstacle other than its owner's; a request
 * with no such candidate is hidden, or, when forced, takes its first candidate anyway. Collisions are looked up in a
 * uniform grid over the canvas and a margin around it, so the cost is linear in the labels and obstacles on screen.
 */

/** A rectangle in screen pixels. Two rectangles that only touch, up to `OVERLAP_EPS`, do not overlap. */
export interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

/** A rectangle that labels must not cover (a facility's footprint or symbol), and the id of what it belongs to. */
export interface Obstacle extends Box {
  owner: string;
}

/** A point a label may be centred on horizontally; `anchorY` 0 puts its top on `y`, 1 its bottom. */
export interface Anchor {
  x: number;
  y: number;
  anchorY: number;
}

/** Beside a label placed before: on its line, `gap` pixels right of it. Skipped when that label is hidden. */
export interface Beside {
  beside: string;
  gap: number;
}

export type Candidate = Anchor | Beside;

export interface LabelRequest {
  /** Unique among the requests. */
  key: string;
  content: string;
  bold: boolean;
  /** The font size in pixels. */
  size: number;
  /** The id whose obstacles the label may cover (its own facility), or null. */
  owner: string | null;
  /** Tried in order; the first must be an `Anchor`, which decides whether the request enters at all. */
  candidates: readonly Candidate[];
  /** False: only labels placed before it are tested, not obstacles (a node's id, drawn inside what holds it). */
  obstacles: boolean;
  /** Shown even when no candidate fits, at its first. */
  force: boolean;
}

/** A placed label: its anchor and its rectangle, `LABEL_PAD_PX` wider on each side than its text. */
export interface Placed extends Anchor, Box {
  key: string;
  /** The index of the candidate taken. */
  candidate: number;
}

/** The width in pixels of a text of one line: in the scene Pixi's measure, cached; in tests an estimator. */
export type Measure = (content: string, bold: boolean, size: number) => number;

export interface PlaceOptions {
  measure: Measure;
  /** The canvas, in pixels. */
  width: number;
  height: number;
  /** Pixels around the canvas in which a request's first anchor may lie for it to enter (default 128). */
  margin?: number;
  /** Pixels of a cell of the grid (default 64). */
  cell?: number;
}

/** Pixels added on each side of a label along its line: two ids that would only touch stay apart. */
export const LABEL_PAD_PX = 2;

/** The height of a line of text of `size` pixels, as the map spaces its lines. */
export const lineHeight = (size: number): number => size + 2;

/** Pixels by which two rectangles must overlap to count: texts placed a line apart only touch, up to rounding. */
const OVERLAP_EPS = 1e-6;

export const overlaps = (a: Box, b: Box): boolean =>
  a.left < b.right - OVERLAP_EPS &&
  b.left < a.right - OVERLAP_EPS &&
  a.top < b.bottom - OVERLAP_EPS &&
  b.top < a.bottom - OVERLAP_EPS;

/** The part of `box` inside `region`. */
export const clip = (box: Box, region: Box): Box => ({
  left: Math.max(box.left, region.left),
  top: Math.max(box.top, region.top),
  right: Math.min(box.right, region.right),
  bottom: Math.min(box.bottom, region.bottom),
});

/**
 * A uniform grid of rectangles over a region. Rectangles are compared by their parts inside the region: what lies
 * outside it is never seen. `query` and `hits` see the rectangles that overlap a box there.
 */
export class RectGrid<T extends Box = Box> {
  readonly items: T[] = [];
  readonly #cells: (number[] | undefined)[];
  readonly #clipped: Box[] = [];
  readonly #cols: number;
  readonly #rows: number;
  #stamp: number[] = [];
  #round = 0;
  constructor(
    readonly region: Box,
    readonly cell = 64,
  ) {
    this.#cols = Math.max(1, Math.ceil((region.right - region.left) / cell));
    this.#rows = Math.max(1, Math.ceil((region.bottom - region.top) / cell));
    this.#cells = new Array(this.#cols * this.#rows);
  }
  /** The cells a box covers, clipped to the region; null when it lies outside it. */
  #span(box: Box): [number, number, number, number] | null {
    const r = this.region;
    if (!(box.left < r.right && box.right > r.left && box.top < r.bottom && box.bottom > r.top)) return null;
    const c0 = Math.max(0, Math.floor((box.left - r.left) / this.cell)),
      c1 = Math.min(this.#cols - 1, Math.floor((box.right - r.left) / this.cell)),
      r0 = Math.max(0, Math.floor((box.top - r.top) / this.cell)),
      r1 = Math.min(this.#rows - 1, Math.floor((box.bottom - r.top) / this.cell));
    return [c0, c1, r0, r1];
  }
  insert(item: T): void {
    const span = this.#span(item);
    if (!span) return;
    const index = this.items.push(item) - 1;
    this.#clipped.push(clip(item, this.region));
    this.#stamp.push(0);
    const [c0, c1, r0, r1] = span;
    for (let row = r0; row <= r1; row++)
      for (let col = c0; col <= c1; col++) {
        const at = row * this.#cols + col;
        (this.#cells[at] ??= []).push(index);
      }
  }
  /** Calls `visit` once for each rectangle overlapping `box` until it returns true; true if one did. */
  #each(box: Box, visit: (item: T, index: number) => boolean): boolean {
    const span = this.#span(box);
    if (!span) return false;
    const round = ++this.#round,
      clipped = clip(box, this.region);
    const [c0, c1, r0, r1] = span;
    for (let row = r0; row <= r1; row++)
      for (let col = c0; col <= c1; col++) {
        const cell = this.#cells[row * this.#cols + col];
        if (!cell) continue;
        for (const index of cell) {
          if (this.#stamp[index] === round) continue;
          this.#stamp[index] = round;
          const item = this.items[index]!;
          if (overlaps(this.#clipped[index]!, clipped) && visit(item, index)) return true;
        }
      }
    return false;
  }
  /** The indexes in `items` of the rectangles overlapping `box`, ascending. */
  query(box: Box): number[] {
    const found: number[] = [];
    this.#each(box, (_, index) => {
      found.push(index);
      return false;
    });
    return found.sort((a, b) => a - b);
  }
  /** Some rectangle overlapping `box` passes `test`. */
  hits(box: Box, test: (item: T) => boolean): boolean {
    return this.#each(box, (item) => test(item));
  }
}

interface Entry extends Box {
  /** null for a placed label. */
  owner: string | null;
}

/** Places `requests` in their order around `obstacles` (module comment); the placed labels in request order. */
export function placeLabels(
  requests: readonly LabelRequest[],
  obstacles: readonly Obstacle[],
  options: PlaceOptions,
): Placed[] {
  const margin = options.margin ?? 128,
    { width, height, measure } = options;
  // the region of the grid reaches beyond that of the anchors by the widest label likely: half of 32 characters
  const reach = margin + 256;
  const grid = new RectGrid<Entry>(
    { left: -reach, top: -reach, right: width + reach, bottom: height + reach },
    options.cell ?? 64,
  );
  for (const o of obstacles) grid.insert({ left: o.left, top: o.top, right: o.right, bottom: o.bottom, owner: o.owner });
  const placed: Placed[] = [],
    byKey = new Map<string, Placed>();
  for (const request of requests) {
    const first = request.candidates[0];
    if (!first || "beside" in first) continue;
    if (first.x < -margin || first.x > width + margin || first.y < -margin || first.y > height + margin) continue;
    const w = measure(request.content, request.bold, request.size) + 2 * LABEL_PAD_PX,
      h = lineHeight(request.size) * (request.content.split("\n").length);
    const rectOf = (candidate: Candidate): (Anchor & Box) | null => {
      if ("beside" in candidate) {
        const other = byKey.get(candidate.beside);
        if (!other) return null;
        const left = other.right + candidate.gap;
        return { x: left + w / 2, y: other.y, anchorY: other.anchorY, left, right: left + w, top: other.top, bottom: other.top + h };
      }
      const top = candidate.y - candidate.anchorY * h;
      return { ...candidate, left: candidate.x - w / 2, right: candidate.x + w / 2, top, bottom: top + h };
    };
    const blocked = (box: Box): boolean =>
      grid.hits(box, (e) => e.owner === null || (request.obstacles && e.owner !== request.owner));
    let taken: Placed | null = null;
    for (const [index, candidate] of request.candidates.entries()) {
      const box = rectOf(candidate);
      if (box && !blocked(box)) {
        taken = { key: request.key, candidate: index, ...box };
        break;
      }
    }
    if (!taken && request.force) taken = { key: request.key, candidate: 0, ...rectOf(first)! };
    if (!taken) continue;
    placed.push(taken);
    byKey.set(request.key, taken);
    grid.insert({ left: taken.left, top: taken.top, right: taken.right, bottom: taken.bottom, owner: null });
  }
  return placed;
}

/** A deterministic width for tests and for a scene without a canvas: 0.6 of the size per character, 0.65 bold. */
export const estimateWidth: Measure = (content, bold, size) =>
  Math.max(...content.split("\n").map((line) => [...line].length)) * size * (bold ? 0.65 : 0.6);
