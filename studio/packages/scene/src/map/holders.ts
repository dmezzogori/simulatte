import type { Point } from "../project";
import { positionIndex, type HolderFills } from "./fill";
import {
  naturalCompare,
  type DockShape,
  type FieldNodes,
  type Fill,
  type LineBatch,
  type LineShape,
  type RackShape,
  type StagingShape,
  type StaticHolder,
  type StaticMap,
  type TruckItem,
} from "./model";
import { finite, named, object, text, type Fields } from "./read";
import { loadedShare, orderOfTruck, type Shipping } from "./shipping";

/** The most verticals, rows and columns taken from a recording: a count beyond it is a malformed one. */
const MAX_COUNT = 65536;
/** The most cells of a staging area (the most positions of a holder). */
const MAX_CELLS = 4_194_304;
/** A cell is this share of the smallest spacing of the cells. */
const CELL_SHARE = 0.8;
/** Metres between cells assumed when the area has no two cells to measure by. */
const LONE_SPACING = 1;

/** A recorded count: an integer from 1 to `MAX_COUNT`, else 0 (not known). */
const count = (v: unknown): number => {
  const n = finite(v);
  return n !== null && Number.isInteger(n) && n >= 1 && n <= MAX_COUNT ? n : 0;
};
/** A recorded length in metres: finite and above 0, else null. */
const metres = (v: unknown): number | null => {
  const n = finite(v);
  return n !== null && n > 0 ? n : null;
};

/** What a holder's builder reads besides its own fields. */
export interface HolderContext {
  id: string;
  fields: Fields;
  state: Readonly<Record<string, Fields>>;
  /** Positions of every placed entity. */
  positions: ReadonlyMap<string, Point>;
  /** The nodes the holder is bound to, by binding field. */
  nodes: FieldNodes | undefined;
  fills: HolderFills;
  fill: Fill | null;
  /** The static geometry cache of the projector's layout. */
  cache: StaticMap | undefined;
  /** The plant's yard and open orders (W100): a dock's truck fills by the order it serves; absent without them. */
  shipping?: Shipping | null;
}

/** The nodes bound under `field`, by index, as points; null where a node is not bound or not placed. */
function boundPoints(ctx: HolderContext, field: string, length: number): (Point | null)[] {
  const bound = ctx.nodes?.get(field);
  const points: (Point | null)[] = [];
  for (let i = 0; i < length; i++) {
    const id = bound?.get(i);
    const at = id === undefined ? undefined : ctx.positions.get(id);
    points.push(at ? { x: at.x, y: at.y } : null);
  }
  return points;
}

/**
 * The geometry of a holder that its layout and the constants of its recorded state decide: kept in the cache while
 * `constants` stay the same, rebuilt otherwise (which counts as a build of the static geometry). Without a cache it is
 * built every time.
 */
function staticOf(ctx: HolderContext, constants: string, build: () => Omit<StaticHolder, "constants">): StaticHolder {
  const known = ctx.cache?.holders?.get(ctx.id);
  if (known && known.constants === constants) return known;
  const built: StaticHolder = { constants, ...build() };
  if (ctx.cache) {
    (ctx.cache.holders ??= new Map()).set(ctx.id, built);
    ctx.cache.generation++;
  }
  return built;
}

export function rackShape(ctx: HolderContext): RackShape {
  const { id, fields } = ctx;
  const verticals = count(fields["verticals"]);
  const sides = (Array.isArray(fields["sides"]) ? fields["sides"] : []).filter(
    (side): side is "left" | "right" => side === "left" || side === "right",
  );
  const levels = (Array.isArray(fields["levels"]) ? fields["levels"] : []).filter(
    (level): level is number => typeof level === "number" && Number.isFinite(level),
  );
  const bayWidth = metres(fields["bay_width"]),
    depth = metres(fields["depth"]),
    aisleWidth = metres(fields["aisle_width"]);
  const placesPerSpan = count(fields["places_per_span"]);
  const geometry = staticOf(ctx, JSON.stringify([verticals, placesPerSpan, sides, levels, bayWidth, depth, aisleWidth]), () => ({
    aisle: boundPoints(ctx, "aisle", verticals),
  }));
  const per = sides.length * levels.length;
  const serving: { vertical: number; agv: string }[] = [];
  if (per > 0)
    for (const [key, value] of Object.entries(object(fields["serving"]))) {
      const n = positionIndex(id, key, ctx.fill?.capacity ?? Infinity),
        agv = named(value);
      if (n !== null && agv !== null) serving.push({ vertical: Math.floor(n / per), agv });
    }
  serving.sort((a, b) => a.vertical - b.vertical || naturalCompare(a.agv, b.agv));
  return {
    kind: "rack",
    verticals,
    placesPerSpan,
    sides,
    levels,
    bayWidth,
    depth,
    aisleWidth,
    aisle: geometry.aisle!,
    perVertical: ctx.fills.rack(id, fields, sides.length, levels.length, verticals),
    serving,
  };
}

/** The smallest distance between the pairs of cells `pairs` names, or null when no pair has both cells. */
function spacing(cells: readonly (Point | null)[], pairs: Iterable<readonly [number, number]>): number | null {
  let smallest: number | null = null;
  for (const [i, j] of pairs) {
    const a = cells[i],
      b = cells[j];
    if (!a || !b) continue;
    const d = Math.hypot(a.x - b.x, a.y - b.y);
    if (smallest === null || d < smallest) smallest = d;
  }
  return smallest;
}

export function stagingShape(ctx: HolderContext): StagingShape {
  const { fields } = ctx;
  let rows = count(fields["rows"]),
    columns = count(fields["columns"]);
  if (rows * columns > MAX_CELLS) rows = columns = 0;
  const geometry = staticOf(ctx, JSON.stringify([rows, columns]), () => {
    const cells = boundPoints(ctx, "positions", rows * columns);
    function* along(): Generator<readonly [number, number]> {
      for (let r = 0; r < rows; r++) for (let c = 0; c + 1 < columns; c++) yield [r * columns + c, r * columns + c + 1];
    }
    function* across(): Generator<readonly [number, number]> {
      for (let r = 0; r + 1 < rows; r++) for (let c = 0; c < columns; c++) yield [r * columns + c, (r + 1) * columns + c];
    }
    const x = spacing(cells, along()),
      y = spacing(cells, across());
    // a side with no two cells to measure takes the other's; an area of one cell has a lone cell's size
    const cell = {
      along: CELL_SHARE * (x ?? y ?? LONE_SPACING),
      across: CELL_SHARE * (y ?? x ?? LONE_SPACING),
    };
    return { cells, cell };
  });
  return {
    kind: "staging_area",
    rows,
    columns,
    dropOff: text(fields["drop_off"]) ?? "",
    pickUp: text(fields["pick_up"]) ?? "",
    cells: geometry.cells!,
    cell: geometry.cell!,
  };
}

/** The entity `id` of a frame when it is its own and of this kind, else null (a trace may name an id that is not there). */
function entityOf(state: Readonly<Record<string, Fields>>, id: unknown, kind: string): Fields | null {
  const name = named(id);
  return name !== null && Object.hasOwn(state, name) && state[name]!["$kind"] === kind ? state[name]! : null;
}

export function dockShape(ctx: HolderContext, width: number, depth: number): DockShape {
  const { fields, state, fills } = ctx;
  const id = named(fields["truck"]);
  const recorded = entityOf(state, id, "truck");
  let truck: TruckItem | null = null;
  if (id !== null && recorded) {
    const capacity = finite(recorded["capacity"]);
    truck = {
      id,
      label: named(recorded["label"]) ?? id,
      capacity: capacity !== null && capacity >= 0 ? capacity : 0,
      inside: named(recorded["inside"]),
      fill: fills.fill(id, recorded),
      progress: null,
    };
    const order = orderOfTruck(ctx.shipping, id);
    if (order) truck.progress = loadedShare(order);
  }
  return { kind: "dock", length: metres(fields["length"]) ?? width, width: metres(fields["width"]) ?? depth, truck };
}

/** A production line's batch; null when the recording does not hold all its fields. */
function batchOf(v: unknown): LineBatch | null {
  const fields = object(v);
  const id = named(fields["id"]),
    sku = named(fields["sku"]),
    order = text(fields["order"]),
    quantity = finite(fields["quantity"]),
    produced = finite(fields["produced"]);
  return id !== null && sku !== null && order !== null && quantity !== null && produced !== null
    ? { id, order, sku, quantity, produced }
    : null;
}

/** The id of the stand a production line names, when that entity is a stand of the frame. */
export function standOf(state: Readonly<Record<string, Fields>>, line: Fields): string | null {
  const id = named(line["stand"]);
  return entityOf(state, id, "stand") ? id : null;
}

export function lineShape(ctx: HolderContext): LineShape {
  const { fields, state, fills } = ctx;
  const stand = standOf(state, fields);
  return {
    kind: "production_line",
    state: text(fields["state"]) ?? "",
    batch: batchOf(fields["batch"]),
    since: finite(fields["since"]),
    until: finite(fields["until"]),
    stand,
    output: stand === null ? null : fills.fill(stand, state[stand]!),
  };
}
