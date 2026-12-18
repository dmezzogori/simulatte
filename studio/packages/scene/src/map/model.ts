import type { Point } from "../project";
import { positionIndex } from "./fill";
import type { Drawn } from "./lanes";
import type { Shipping } from "./shipping";

/** How the scene draws vehicles and facilities: a symbol of fixed pixel size, or the true footprint. */
export type Detail = "symbol" | "true";

/** One lane of the floor: the arcs between two nodes. A one-way strip runs from `a` to `b`. */
export interface Strip {
  id: string;
  a: Point;
  b: Point;
  /** Nominal width in metres. */
  width: number;
  oneWay: boolean;
  passing: boolean;
  /** A reservation holds it; not part of the static layer. */
  held: boolean;
}
export interface MapNode extends Point {
  id: string;
  held: boolean;
}

/** The state a vehicle is drawn in: the first row of `shownOf` in `vehicles.ts` that applies. */
export type Shown =
  | "stranded"
  | "waiting"
  | "moving"
  | "working"
  | "idle"
  | "charging"
  | "resting"
  | "unknown";
/** A vehicle's recorded wait. */
export interface Wait {
  /** When the wait began; null when it is not recorded. */
  since: number | null;
  node: string;
  resources: readonly string[];
  blockers: readonly string[];
}
/** A vehicle's recorded route. */
export interface Route {
  nodes: readonly string[];
  destination: string;
  reason: string;
}
/** A vehicle's recorded `mission`: positions are `"<holder id>/<index>"`. */
export interface MissionRef {
  id: string;
  pallet: string;
  origin: string;
  destination: string;
  state: string;
}
export interface VehicleItem extends Point {
  id: string;
  label: string;
  /** The label when it has at most four characters, else the trailing digits of the id, else "". */
  short: string;
  /** Radians, counter-clockwise from east, in the plane of the layout. */
  heading: number;
  /** Metres along the heading. */
  length: number;
  /** Metres across it. */
  width: number;
  /**
   * The type's size from the layout target's `size`: length along the heading, width across; null
   * when unknown. `length` and `width` are the placement's footprint, which is this size unless an explicit placement
   * footprint wins.
   */
  size: { length: number; width: number } | null;
  /** The heading is known: an arc under way fixes it, else a recorded finite `heading` (else `heading` is 0). */
  headingKnown: boolean;
  shown: Shown;
  /** The recorded state. */
  state: string;
  /** The recorded `load` of an older recording, per SKU; empty otherwise. */
  load: Readonly<Record<string, number>>;
  /** The recorded `pallet`; null when empty or not recorded. */
  pallet: string | null;
  /** The recorded `mission`; null without one or when a field is missing. */
  mission: MissionRef | null;
  /** It carries a pallet, or (an older recording) its `load` is not empty. */
  loaded: boolean;
  fleet: string | null;
  /** Index in `MapModel.fleets`; null with fewer than two fleets. */
  fleetIndex: number | null;
  /** The recorded node the vehicle is at; null when none is recorded. */
  node: string | null;
  /** The arc under way, by node id; null without a motion. */
  arc: { from: string; to: string } | null;
  wait: Wait | null;
  /** Whole seconds waited so far, at least 0; null without a wait or without its `since`. */
  waited: number | null;
  route: Route | null;
  /**
   * Where it is going: with a mission, the label of the holder of its origin (before the pick-up) or of its
   * destination (after it); otherwise the label of the facility bound to the route's destination, else that node id;
   * else null.
   */
  goal: string | null;
  /** Ids of the nodes, segments and zones whose holder lists contain the vehicle. */
  holds: readonly string[];
  /** Metres per second, evaluated from the recorded motion; null when there is none or it cannot be. */
  speed: number | null;
  battery: number | null;
  batteryCapacity: number | null;
  /** Pixels: the fan-out of vehicles sharing a position, at symbol level. */
  offset: Point;
  /**
   * Where and how it is drawn at true size: in the right-hand lane of a passing strip, else `x`, `y` and `heading`.
   * Symbol level does not read it.
   */
  drawn: Drawn;
  /** What the vehicle is doing, in words. */
  doing: string;
  /** The map label at true-size level. */
  line: string;
}
/** The kinds of the map's facilities (a `warehouse` of an older recording is not one: a map skips it, `UNPLACEABLE` in `draw/pick.ts`). */
export type FacilityKind =
  | "buffer"
  | "stand"
  | "production_line"
  | "rack"
  | "staging_area"
  | "dock"
  | "parking_area"
  | "charging_station";
/** The kinds drawn at their true footprint at both levels of detail: their outline is part of the layout. */
export const OUTLINED: ReadonlySet<FacilityKind> = new Set<FacilityKind>(["rack", "staging_area", "dock"]);

/** The positions of a holder, as its recorded `pallets`, `reserved` and `exits` maps say (`HolderFills`). */
export interface Fill {
  capacity: number;
  /** Positions that hold a pallet. */
  occupied: number;
  /** Positions reserved and not occupied. */
  reserved: number;
  /** Occupied positions with an exit reservation. */
  leaving: number;
  /** By position index: 0 free, 1 occupied, 2 reserved, 3 leaving (occupied with an exit). */
  slots: Uint8Array;
  /** Pallets held per SKU, in a map without a prototype: an SKU may be named `__proto__`. */
  skus: Readonly<Record<string, number>>;
}
export interface RackShape {
  kind: "rack";
  verticals: number;
  placesPerSpan: number;
  sides: readonly ("left" | "right")[];
  levels: readonly number[];
  /** Metres; null when the recording does not hold them (the rack is then drawn as its outline). */
  bayWidth: number | null;
  depth: number | null;
  aisleWidth: number | null;
  /** The position of the aisle node of each vertical; null where it is not bound or not placed. */
  aisle: readonly (Point | null)[];
  /** Occupied slots per vertical, over its levels and sides. */
  perVertical: Uint16Array;
  /** The vehicles serving a vertical (a `service_lock` is held), by vertical. */
  serving: readonly { vertical: number; agv: string }[];
}
export interface StagingShape {
  kind: "staging_area";
  rows: number;
  columns: number;
  dropOff: string;
  pickUp: string;
  /** The position of the node of each position, by index. */
  cells: readonly (Point | null)[];
  /** Metres: 0.8 of the smallest spacing of the cells along the rows and across them. */
  cell: { along: number; across: number };
}
export interface TruckItem {
  id: string;
  label: string;
  capacity: number;
  /** The vehicle inside the truck; null when none is. */
  inside: string | null;
  fill: Fill | null;
  /**
   * The share of the pallets of the order it serves that are loaded in it (`loadedShare`), by which its trailer
   * fills; null without such an order or without its quantity, when the trailer fills by its bed (`fill`).
   */
  progress: number | null;
}
export interface DockShape {
  kind: "dock";
  /** Metres. */
  length: number;
  width: number;
  /** The truck at the dock; null without one, or when the recorded one is not in the frame. */
  truck: TruckItem | null;
}
/** The batch a production line works on. */
export interface LineBatch {
  id: string;
  order: string;
  sku: string;
  quantity: number;
  produced: number;
}
export interface LineShape {
  kind: "production_line";
  /** As recorded (`free`, `producing` or `awaiting_pickup`); "" when it is not recorded. */
  state: string;
  batch: LineBatch | null;
  since: number | null;
  until: number | null;
  /** The id of the line's stand, when that entity is a stand of the frame. */
  stand: string | null;
  /** The fill of that stand. */
  output: Fill | null;
}
export type Shape = RackShape | StagingShape | DockShape | LineShape;

export interface FacilityItem extends Point {
  id: string;
  kind: FacilityKind;
  label: string;
  /** Metres. */
  width: number;
  depth: number;
  /** Radians. */
  rotation: number;
  /** The nodes it is bound to: its `node`, `aisle`, `positions`, `access`, `input_bays` and `output_bays`, each by index, each once. */
  nodes: readonly string[];
  /**
   * Occupancy as shown under the name: `<occupied> / <capacity>` for a rack, staging area and buffer; for a dock with a
   * truck, the order the truck serves and its progress `<loaded> / <quantity>` (`order-1 · 4 / 5`), else the
   * truck's label and the bed's `<loaded> / <capacity>` (`T1 · 4 / 6`), the name clipped as a label; "" for the other
   * kinds and when it is not recorded.
   */
  count: string;
  /**
   * The order its count is about is past its deadline at the frame's time: the order a dock's truck serves, or
   * the order a staging area holds (assigned to it and not freed). False for the other kinds and without orders.
   */
  late: boolean;
  /**
   * The positions of a buffer, stand, rack or staging area: the keys of its recorded `pallets`, `reserved` and `exits`
   * that are positions `"<id>/<n>"` with `n` a decimal integer below the capacity; null for the other kinds, and
   * without a recorded capacity that is a positive integer.
   */
  fill: Fill | null;
  /** What the kind adds to the plain item; null for the kinds without a shape. */
  shape: Shape | null;
  /** The pallets per SKU, equal to `fill.skus`; null with `fill`. */
  stock: Readonly<Record<string, number>> | null;
  /** Pixels: the fan-out of facilities sharing a position, at symbol level. */
  offset: Point;
}
/** A vehicle's dashed line to the first of its blockers that is in the frame. */
export interface WaitLine {
  agv: string;
  blocker: string;
  from: Point;
  to: Point;
}
export interface TrafficSummary {
  /** Vehicles shown as waiting; a stranded vehicle with a stale wait is not counted. */
  waiting: number;
  /** The longest of their waits so far, in whole seconds (their `waited`). */
  longestWait: number;
  /** Counters summed over the fleets; null when no fleet records them. */
  waits: number | null;
  stuckWaits: number | null;
  deadlocks: number | null;
}

export interface MapModel {
  time: number;
  /** Metres, nominal. */
  laneWidth: number;
  /** Pixels per metre at which true size begins. */
  threshold: number;
  strips: readonly Strip[];
  nodes: readonly MapNode[];
  /** The members (node and segment ids) of every zone of the frame, held or not, by zone id. */
  zones: Readonly<Record<string, readonly string[]>>;
  vehicles: readonly VehicleItem[];
  facilities: readonly FacilityItem[];
  waitLines: readonly WaitLine[];
  /** The distinct `fleet` values of the vehicles of the initial state, sorted. */
  fleets: readonly string[];
  traffic: TrafficSummary;
  /**
   * The open transport requests: the ids the coordinators record in `requests`, once each, in natural order.
   * A request a vehicle took is closed and no longer recorded. Empty without a coordinator (an older recording).
   */
  requests: readonly string[];
  /** The ids that are part of another item, with their owner: the stand of a production line. */
  parts: readonly { id: string; of: string }[];
  /** The plant's yard and open orders; null for a recording without them. */
  shipping: Shipping | null;
}

/** The strips of a floor without what a frame decides (`held`). */
export type StaticStrip = Omit<Strip, "held">;
/** The nodes a facility is bound to: its binding fields, each with its node ids by index. */
export type FieldNodes = ReadonlyMap<string, ReadonlyMap<number, string>>;
/**
 * The geometry of a rack or staging area that the layout and the constants of its recorded state decide, built once
 * and kept while the constants stay the same (`constants` is what it was built from).
 */
export interface StaticHolder {
  constants: string;
  /** A rack's aisle node of each vertical. */
  aisle?: readonly (Point | null)[];
  /** A staging area's cell nodes by position index, and the size of a cell. */
  cells?: readonly (Point | null)[];
  cell?: { along: number; across: number };
}
/**
 * What the map model takes from the layout alone, computed on first use and reused while the layout object stays
 * the same: the floor's geometry (strips, nodes, lane width, threshold), the index of the bindings by facility and the
 * geometry of the racks and staging areas. A `Projector` keeps one for its current layout; a frame's state never
 * enters it.
 */
export interface StaticMap {
  readonly layout: object;
  /**
   * The count of builds of the static geometry of the `Projector` this belongs to, this one included: a new layout
   * object, or constants that differ. It reaches the scene through `staticGeneration`, outside the compared model.
   */
  generation: number;
  floor?: {
    laneWidth: number;
    threshold: number;
    strips: readonly StaticStrip[];
    nodes: readonly Omit<MapNode, "held">[];
  };
  /** Facility id to its binding fields and their nodes. */
  bindings?: ReadonlyMap<string, FieldNodes>;
  /** Facility id to the nodes it is bound to in `FacilityItem.nodes` order, built with `bindings`. */
  nodeLists?: ReadonlyMap<string, readonly string[]>;
  /** Facility id to the geometry of its kind. */
  holders?: Map<string, StaticHolder>;
}

/** The generation of the static geometry each model was built with; `project` fills it. */
const generations = new WeakMap<MapModel, number>();
/** Records the generation a model was built with (`Projector.project`). */
export const setStaticGeneration = (model: MapModel, generation: number): void => void generations.set(model, generation);
/**
 * The count of builds of the static geometry of the `Projector` that made the model: it grows when the layout object
 * changes or the constants of a rack or staging area differ, so that equal models of two projectors compare equal while
 * the scene can still tell whether its static layer is out of date. 0 for a model that was not made by a projector.
 */
export const staticGeneration = (model: MapModel): number => generations.get(model) ?? 0;

/** Pixel sizes of the symbols and the thinnest strip at symbol level. */
export const SYMBOL_PX = { vehicle: 22, facility: 36, buffer: 20, stand: 12, line: 36, strip: 10 } as const;

/** The most slots of a rack drawn one by one at true size; a larger rack keeps its grouped fill at every zoom. */
export const RACK_STRIPES_MAX = 200_000;
/**
 * The map draws the rack as a narrow band on each side of its aisle that has slots: its dimensions (`bay_width`,
 * `depth`, `aisle_width`) are recorded and it has a side. Otherwise it is drawn as its outline, filled as a whole.
 */
export const rackBanded = (shape: RackShape): boolean =>
  shape.bayWidth !== null && shape.depth !== null && shape.aisleWidth !== null && shape.sides.length > 0;
/** At true size the map draws each slot of the rack on its own, its levels as the rows of its bands. */
export const rackStriped = (shape: RackShape): boolean =>
  rackBanded(shape) && shape.verticals * shape.sides.length * shape.levels.length <= RACK_STRIPES_MAX;

/** True size begins at the threshold, so a symbol never jumps in size at the switch. */
export const detailAt = (model: MapModel, scale: number): Detail =>
  scale >= model.threshold ? "true" : "symbol";

/**
 * Whether the floor carries its reading aids: the id of every node and the direction marks of two-way strips. They
 * need room around them, which depends on the length of a metre on the screen and not on the length of the vehicles,
 * so they begin at true size and with a metre at least as long as a vehicle symbol: with vehicles of 2 m, true size
 * begins at half that scale and the aids wait for the other.
 */
export const floorMarksAt = (model: MapModel, scale: number): boolean =>
  scale >= Math.max(model.threshold, SYMBOL_PX.vehicle);

/** The labels of a model by id, built once per model object (the panel asks for hundreds of names per refresh). */
const labels = new WeakMap<MapModel, ReadonlyMap<string, string>>();
/** The label of the vehicle or facility with that id, else the id: every name the panel and the detail print. */
export function nameOf(model: MapModel, id: string): string {
  let names = labels.get(model);
  if (!names) {
    const built = new Map<string, string>();
    for (const f of model.facilities) built.set(f.id, f.label);
    // a vehicle wins over a facility of the same id
    for (const v of model.vehicles) built.set(v.id, v.label);
    labels.set(model, (names = built));
  }
  return names.get(id) ?? id;
}

/** A mission that is not over: a vehicle may record a `concluded` or `revoked` one until its next change. */
export const underWay = (mission: MissionRef | null): mission is MissionRef =>
  mission !== null && mission.state !== "concluded" && mission.state !== "revoked";

/** The holder of a position: everything before the last "/" (`"R1/12"` is a position of `"R1"`); else the id. */
export function holderOf(position: string): string {
  const slash = position.lastIndexOf("/");
  return slash < 0 ? position : position.slice(0, slash);
}

/** The point at `along` metres along a direction and `across` to its left, from `origin`; `rotation` in radians. */
const offsetFrom = (origin: Point, rotation: number, along: number, across: number): Point => ({
  x: origin.x + along * Math.cos(rotation) - across * Math.sin(rotation),
  y: origin.y + along * Math.sin(rotation) + across * Math.cos(rotation),
});

/** Where a slot of a rack is: the centre of its vertical's cell on its side (see `positionPoint`). */
function rackPoint(item: FacilityItem, shape: RackShape, n: number): Point {
  const here = { x: item.x, y: item.y };
  const { depth, aisleWidth } = shape;
  const per = shape.sides.length * shape.levels.length;
  if (depth === null || aisleWidth === null || per === 0) return here;
  const vertical = Math.floor(n / per),
    side = shape.sides[Math.floor(n / shape.levels.length) % shape.sides.length]!,
    aisle = shape.aisle[vertical];
  if (!aisle) return here;
  // The aisle line is the centre line of a rack with both sides, and `depth / 2` from it toward the side without
  // slots for a rack with one. A vertical is at the aisle node's place along it.
  const line = shape.sides.length === 1 ? (shape.sides[0] === "left" ? -depth / 2 : depth / 2) : 0;
  const along = (aisle.x - item.x) * Math.cos(item.rotation) + (aisle.y - item.y) * Math.sin(item.rotation);
  const across = (side === "left" ? 1 : -1) * (aisleWidth / 2 + depth / 2);
  return offsetFrom(here, item.rotation, along, line + across);
}

/**
 * Where a position is on the map. A position `"<id>/<n>"`, `n` a decimal integer below the capacity when that is
 * recorded, of: a buffer or a stand, the item's centre; a rack, the centre of its vertical's cell on its side, measured
 * from the aisle line (the line through the aisle nodes along the placement's rotation; left is the rotation turned by
 * +90 degrees): along the aisle node, across at `aisle_width / 2 + depth / 2` on the left, the negative of it on the
 * right (the item's centre when the rack does not record its geometry); a staging area, its node; a truck, its dock's
 * centre; a production line's stand, the centre of its output square (the line's first node, else the line's centre).
 * Null for any other id or index.
 */
export function positionPoint(model: MapModel, position: string): Point | null {
  const holder = holderOf(position);
  if (holder === position) return null;
  const facility = model.facilities.find((f) => f.id === holder);
  if (facility) {
    const shape = facility.shape;
    const n = positionIndex(holder, position, facility.fill?.capacity ?? Infinity);
    if (n === null) return null;
    if (shape?.kind === "rack") return rackPoint(facility, shape, n);
    if (shape?.kind === "staging_area") return shape.cells[n] ?? null;
    return facility.kind === "buffer" || facility.kind === "stand" ? { x: facility.x, y: facility.y } : null;
  }
  const dock = model.facilities.find((f) => f.shape?.kind === "dock" && f.shape.truck?.id === holder);
  if (dock) {
    const truck = (dock.shape as DockShape).truck!;
    return positionIndex(holder, position, truck.capacity) === null ? null : { x: dock.x, y: dock.y };
  }
  const part = model.parts.find((p) => p.id === holder);
  const line = part && model.facilities.find((f) => f.id === part.of);
  // the stand of a line is part of it: its output square is drawn on the line's node
  const output = line?.shape?.kind === "production_line" ? line.shape.output : null;
  if (!line || positionIndex(holder, position, output?.capacity ?? Infinity) === null) return null;
  const node = line.nodes[0] === undefined ? undefined : model.nodes.find((n) => n.id === line.nodes[0]);
  return node ? { x: node.x, y: node.y } : { x: line.x, y: line.y };
}

/**
 * Where a vehicle is on its route: the index in `route.nodes` of the node it stands on or heads to, -1 when it is not
 * on its route. Of a node that occurs twice, the occurrence that follows the arc's `from` is taken, else the first.
 */
export function routeIndex(vehicle: Pick<VehicleItem, "route" | "arc" | "node">): number {
  const nodes = vehicle.route?.nodes ?? [];
  const arc = vehicle.arc;
  if (arc) {
    for (let i = 1; i < nodes.length; i++) if (nodes[i] === arc.to && nodes[i - 1] === arc.from) return i;
    return nodes.indexOf(arc.to);
  }
  return vehicle.node === null ? -1 : nodes.indexOf(vehicle.node);
}

/** Code-unit order with digit runs compared as numbers, so `AGV-2` comes before `AGV-10`. */
export function naturalCompare(a: string, b: string): number {
  const x = a.match(/\d+|\D+/g) ?? [],
    y = b.match(/\d+|\D+/g) ?? [];
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    const p = x[i]!,
      q = y[i]!;
    if (p === q) continue;
    if (/^\d/.test(p) && /^\d/.test(q)) {
      const m = p.replace(/^0+(?=\d)/, ""),
        n = q.replace(/^0+(?=\d)/, "");
      if (m.length !== n.length) return m.length - n.length;
      if (m !== n) return m < n ? -1 : 1;
    } else return p < q ? -1 : 1;
  }
  return x.length - y.length || (a < b ? -1 : a > b ? 1 : 0);
}

/** The key of a place: the places that are the same to six decimals have the same key. */
export const placeKey = (p: Point): string => `${p.x.toFixed(6)}|${p.y.toFixed(6)}`;

/**
 * Items sharing a position are spread along x, in natural id order and centred, by `symbolPx` plus 2 px
 *. Returns the pixel offset of each id.
 */
export function fanOut(
  items: readonly { id: string; x: number; y: number }[],
  symbolPx: number,
): Map<string, Point> {
  const groups = new Map<string, string[]>();
  for (const item of items) {
    const key = placeKey(item);
    (groups.get(key) ?? groups.set(key, []).get(key)!).push(item.id);
  }
  const offsets = new Map<string, Point>();
  for (const group of groups.values()) {
    group.sort(naturalCompare);
    group.forEach((id, i) => offsets.set(id, { x: (i - (group.length - 1) / 2) * (symbolPx + 2), y: 0 }));
  }
  return offsets;
}
