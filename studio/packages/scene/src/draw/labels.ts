/**
 * The label placer of the map: pure, in pixels (x right, y down) of any origin, with no dependency on Pixi.
 *
 * Requests are placed greedily in the order given. A request takes the first of its candidates whose rectangle
 * overlaps no label placed before it and, unless it ignores obstacles, no obstacle other than its owner's or one that
 * holds its `inside` point; a request with no such candidate is hidden, or, when forced, takes its first candidate
 * anyway. Labels are placed into a `LabelField`, which may lie over a base field that it avoids and never changes.
 * Every request is placed: the placement does not depend on what a canvas shows, so the scene places a whole map once
 * in pixels relative to the world's origin and only culls what it draws. Collisions are looked up in a hashed uniform grid, so the cost is
 * linear in the labels and obstacles, except for rectangles of more than 64 cells, which every query scans (none in
 * today's models; quadratic in their number).
 */

/** A rectangle in pixels. Two rectangles that only touch, up to `OVERLAP_EPS`, do not overlap. */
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
  /** Pixels reserved left of the text, inside the label's rectangle, for a mark drawn with it (the yard's truck). */
  lead?: number;
  /** The id whose obstacles the label may cover (its own facility), or null. */
  owner: string | null;
  /** Tried in order; the first must be an `Anchor`, else the request is not placed. */
  candidates: readonly Candidate[];
  /** False: only labels placed before it are tested, not obstacles (a node's id, drawn inside what holds it). */
  obstacles: boolean;
  /**
   * Shown even when no candidate fits: at the first that meets no label with `clearOfLabels`, else at `prefer` when it
   * is set, else at its first.
   */
  force: boolean;
  /**
   * Forced and with no candidate free: the candidate that meets no placed label, obstacles aside (`prefer` first, then
   * in order), before the last resort (a vehicle's label over a footprint rather than over a text).
   */
  clearOfLabels?: boolean;
  /**
   * The index of a candidate tried before the others (the place a vehicle's label held on the previous frame): kept
   * while it is free; else the candidates are tried in order. With `clearOfLabels` it is also tried first among the
   * candidates that meet no label, and a forced request falls back to it rather than to its first. `Placed.candidate`
   * is an index into `candidates`.
   */
  prefer?: number;
  /**
   * A point: the label may cover the obstacles that hold it more than `INSIDE_PX` inside their edges (what a vehicle
   * stands in; a vehicle on an edge, at a dock's mouth, stands outside).
   */
  inside?: { x: number; y: number };
}

/** A placed label: its anchor and its rectangle, `LABEL_PAD_PX` wider on each side than its text and its `lead`. */
export interface Placed extends Anchor, Box {
  key: string;
  /** The index of the candidate taken. */
  candidate: number;
}

/** The width in pixels of a text of one line: in the scene Pixi's measure, cached; in tests an estimator. */
export type Measure = (content: string, bold: boolean, size: number) => number;

export interface PlaceOptions {
  measure: Measure;
  /** Pixels of a cell of the grid (default 64). */
  cell?: number;
}

/** Pixels by which two rectangles must overlap to count: texts placed a line apart only touch, up to rounding. */
const OVERLAP_EPS = 1e-6;

/** Pixels by which an obstacle must hold a request's `inside` point for the label to cover it. */
export const INSIDE_PX = 1;

/** Pixels added on each side of a label along its line: two ids that would only touch stay apart. */
export const LABEL_PAD_PX = 2;

/** The height of a line of text of `size` pixels, as the map spaces its lines. */
export const lineHeight = (size: number): number => size + 2;

export const overlaps = (a: Box, b: Box): boolean =>
  a.left < b.right - OVERLAP_EPS &&
  b.left < a.right - OVERLAP_EPS &&
  a.top < b.bottom - OVERLAP_EPS &&
  b.top < a.bottom - OVERLAP_EPS;

/** Rectangles that cover more cells than this are kept in a list scanned by every query, not in the cells. */
const LARGE_CELLS = 64;
/** Cell coordinates are offset by this to make a non-negative key; a map is far smaller than 2^25 cells across. */
const OFFSET = 2 ** 25;

/**
 * A hashed uniform grid of rectangles over the plane. A rectangle covering more than `LARGE_CELLS` cells (the footprint
 * of a long rack at a high zoom) is kept aside and tested by every query, so that no insertion costs more than
 * `LARGE_CELLS` cells. `hits` visits each rectangle that overlaps a box once.
 */
export class RectGrid<T extends Box = Box> {
  readonly items: T[] = [];
  readonly #cells = new Map<number, number[]>();
  readonly #large: number[] = [];
  #stamp: number[] = [];
  #round = 0;
  constructor(readonly cell = 64) {}
  #span(box: Box): [number, number, number, number] {
    return [
      Math.floor(box.left / this.cell),
      Math.floor(box.right / this.cell),
      Math.floor(box.top / this.cell),
      Math.floor(box.bottom / this.cell),
    ];
  }
  insert(item: T): void {
    if (![item.left, item.top, item.right, item.bottom].every(Number.isFinite)) return;
    const index = this.items.push(item) - 1;
    this.#stamp.push(0);
    const [c0, c1, r0, r1] = this.#span(item);
    if ((c1 - c0 + 1) * (r1 - r0 + 1) > LARGE_CELLS) {
      this.#large.push(index);
      return;
    }
    for (let row = r0; row <= r1; row++)
      for (let col = c0; col <= c1; col++) {
        const key = (col + OFFSET) * 2 ** 26 + (row + OFFSET);
        const cell = this.#cells.get(key);
        if (cell) cell.push(index);
        else this.#cells.set(key, [index]);
      }
  }
  /** Calls `test` once for each rectangle overlapping `box` until it returns true; true if one did. */
  hits(box: Box, test: (item: T) => boolean): boolean {
    if (![box.left, box.top, box.right, box.bottom].every(Number.isFinite)) return false;
    const round = ++this.#round;
    const visit = (index: number): boolean => {
      if (this.#stamp[index] === round) return false;
      this.#stamp[index] = round;
      const item = this.items[index]!;
      return overlaps(item, box) && test(item);
    };
    for (const index of this.#large) if (visit(index)) return true;
    const [c0, c1, r0, r1] = this.#span(box);
    for (let row = r0; row <= r1; row++)
      for (let col = c0; col <= c1; col++) {
        const cell = this.#cells.get((col + OFFSET) * 2 ** 26 + (row + OFFSET));
        if (cell) for (const index of cell) if (visit(index)) return true;
      }
    return false;
  }
}

interface Entry extends Box {
  /** null for a placed label. */
  owner: string | null;
}

/** What a field answers to the fields over it: whether a box is blocked for a request. Nothing can be added through it. */
export interface LabelObstacles {
  blocks(box: Box, request: Pick<LabelRequest, "owner" | "obstacles" | "inside">): boolean;
}

/**
 * The obstacles and the labels placed so far, against which further requests are placed. A field may lie over a
 * `base`, which its requests avoid as well but which it never changes: the scene keeps the field of a map's placement
 * and places the vehicle labels of each frame in a fresh field over a read-only view of it (`view`).
 */
export class LabelField implements LabelObstacles {
  readonly #grid: RectGrid<Entry>;
  /** A view of this field that answers `blocks` only. */
  readonly view: LabelObstacles = { blocks: (box, request) => this.blocks(box, request) };
  constructor(
    obstacles: readonly Obstacle[] = [],
    readonly base: LabelObstacles | null = null,
    cell = 64,
  ) {
    this.#grid = new RectGrid<Entry>(cell);
    this.add(obstacles);
  }
  /** Adds obstacles; labels placed before are not moved. */
  add(obstacles: readonly Obstacle[]): void {
    for (const o of obstacles) this.#grid.insert({ left: o.left, top: o.top, right: o.right, bottom: o.bottom, owner: o.owner });
  }
  /**
   * The box meets a placed label, or, unless `request` ignores obstacles, an obstacle that is not its owner's and does
   * not hold its `inside` point (`LabelRequest.inside`).
   */
  blocks(box: Box, request: Pick<LabelRequest, "owner" | "obstacles" | "inside">): boolean {
    const { inside } = request;
    const holds = (e: Box): boolean =>
      inside !== undefined &&
      e.left + INSIDE_PX < inside.x &&
      inside.x < e.right - INSIDE_PX &&
      e.top + INSIDE_PX < inside.y &&
      inside.y < e.bottom - INSIDE_PX;
    return (
      this.#grid.hits(box, (e) => e.owner === null || (request.obstacles && e.owner !== request.owner && !holds(e))) ||
      (this.base?.blocks(box, request) ?? false)
    );
  }
  /** Places `requests` in their order (module comment) and adds them to this field; the placed labels in order. */
  place(requests: readonly LabelRequest[], measure: Measure): Placed[] {
    const placed: Placed[] = [],
      byKey = new Map<string, Placed>();
    for (const request of requests) {
      const first = request.candidates[0];
      if (!first || "beside" in first) continue;
      const w = measure(request.content, request.bold, request.size) + 2 * LABEL_PAD_PX + (request.lead ?? 0),
        h = lineHeight(request.size) * request.content.split("\n").length;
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
      const free = (index: number, test: Pick<LabelRequest, "owner" | "obstacles" | "inside">): Placed | null => {
        const candidate = request.candidates[index];
        const box = candidate === undefined ? null : rectOf(candidate);
        return box && !this.blocks(box, test) ? { key: request.key, candidate: index, ...box } : null;
      };
      const n = request.candidates.length,
        prefer = request.prefer;
      let taken: Placed | null = prefer === undefined ? null : free(prefer, request);
      for (let index = 0; !taken && index < n; index++) taken = free(index, request);
      if (request.force && request.clearOfLabels) {
        const labelsOnly = { owner: request.owner, obstacles: false };
        if (!taken && prefer !== undefined) taken = free(prefer, labelsOnly);
        for (let index = 0; !taken && index < n; index++) taken = free(index, labelsOnly);
      }
      if (!taken && request.force) {
        // the last resort: the preferred candidate when it has a place, else the first
        const held = prefer === undefined ? undefined : request.candidates[prefer],
          box = held === undefined ? null : rectOf(held);
        taken = box ? { key: request.key, candidate: prefer!, ...box } : { key: request.key, candidate: 0, ...rectOf(first)! };
      }
      if (!taken) continue;
      placed.push(taken);
      byKey.set(request.key, taken);
      this.#grid.insert({ left: taken.left, top: taken.top, right: taken.right, bottom: taken.bottom, owner: null });
    }
    return placed;
  }
}

/** Places `requests` in their order around `obstacles` (module comment); the placed labels in request order. */
export function placeLabels(
  requests: readonly LabelRequest[],
  obstacles: readonly Obstacle[],
  options: PlaceOptions,
): Placed[] {
  return new LabelField(obstacles, null, options.cell ?? 64).place(requests, options.measure);
}

/** A deterministic width, for the tests: 0.6 of the size per character, 0.65 bold. */
export const estimateWidth: Measure = (content, bold, size) =>
  Math.max(...content.split("\n").map((line) => [...line].length)) * size * (bold ? 0.65 : 0.6);
