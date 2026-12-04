import type { Point } from "../project";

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
  /** A reservation holds it (spec section 5.5); not part of the static layer. */
  held: boolean;
}
export interface MapNode extends Point {
  id: string;
  held: boolean;
}

/** The state a vehicle is drawn in: the first row of the table of spec section 5.4 that applies. */
export type Shown =
  | "stranded"
  | "waiting"
  | "moving"
  | "working"
  | "idle"
  | "charging"
  | "resting"
  | "unknown";
/** A vehicle's recorded wait (spec section 6.2). */
export interface Wait {
  /** When the wait began; null when it is not recorded. */
  since: number | null;
  node: string;
  resources: readonly string[];
  blockers: readonly string[];
}
/** A vehicle's recorded route (spec section 6.2). */
export interface Route {
  nodes: readonly string[];
  destination: string;
  reason: string;
}
/** A vehicle's recorded `mission` (design §5.9): positions are `"<holder id>/<index>"`. */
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
   * The type's size from the layout target's `size` (spec section 6.1): length along the heading, width across; null
   * when unknown. `length` and `width` are the placement's footprint, which is this size unless an explicit placement
   * footprint wins.
   */
  size: { length: number; width: number } | null;
  /** The heading is known: an arc under way fixes it, else a recorded finite `heading` (else `heading` is 0). */
  headingKnown: boolean;
  shown: Shown;
  /** The recorded state. */
  state: string;
  /** The recorded `load` of a 0.18.0 recording, per SKU; empty otherwise. */
  load: Readonly<Record<string, number>>;
  /** The recorded `pallet`; null when empty or not recorded. */
  pallet: string | null;
  /** The recorded `mission`; null without one or when a field is missing. */
  mission: MissionRef | null;
  /** It carries a pallet, or (a 0.18.0 recording) its `load` is not empty. */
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
  /** What the vehicle is doing, in words. */
  doing: string;
  /** The map label at true-size level. */
  line: string;
}
export interface FacilityItem extends Point {
  id: string;
  kind: "buffer" | "parking_area" | "charging_station";
  label: string;
  /** Metres. */
  width: number;
  depth: number;
  /** Radians. */
  rotation: number;
  /** The nodes it is bound to, in binding order, each once. */
  nodes: readonly string[];
  /** Occupancy as shown under the name, `<occupied> / <capacity>`; "" when not recorded. */
  count: string;
  /**
   * A buffer's held positions and its capacity: the keys of its recorded `pallets` that are positions `"<id>/<n>"`
   * with `n` a decimal integer below the capacity; null for the other kinds and without a recorded capacity.
   */
  fill: { occupied: number; capacity: number } | null;
  /**
   * The pallets of a buffer per SKU, over the positions `fill` counts (in a map without a prototype: an SKU may be
   * named `__proto__`); null for the other kinds and for a buffer whose `fill` is null.
   */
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
  /** Metres, nominal (spec section 5.3). */
  laneWidth: number;
  /** Pixels per metre at which true size begins (spec section 5.2). */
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
   * The open transport requests (W64): the ids the coordinators record in `requests`, once each, in natural order.
   * A request a vehicle took is closed and no longer recorded. Empty without a coordinator (a 0.18.0 recording).
   */
  requests: readonly string[];
}

/** The strips of a floor without what a frame decides (`held`). */
export type StaticStrip = Omit<Strip, "held">;
/**
 * What the map model takes from the layout alone, computed on first use and reused while the layout object stays
 * the same: the floor's geometry (strips, nodes, lane width, threshold) and the index of the bindings by facility.
 * A `Projector` keeps one for its current layout; a frame's state never enters it.
 */
export interface StaticMap {
  readonly layout: object;
  floor?: {
    laneWidth: number;
    threshold: number;
    strips: readonly StaticStrip[];
    nodes: readonly Omit<MapNode, "held">[];
  };
  /** Facility id to the nodes it is bound to, in binding order, each once. */
  bindings?: ReadonlyMap<string, readonly string[]>;
}

/** Pixel sizes of the symbols and the thinnest strip at symbol level. */
export const SYMBOL_PX = { vehicle: 22, facility: 36, buffer: 20, strip: 10 } as const;

/** True size begins at the threshold, so a symbol never jumps in size at the switch. */
export const detailAt = (model: MapModel, scale: number): Detail =>
  scale >= model.threshold ? "true" : "symbol";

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

/** A position index as recorded: a decimal integer, without a sign or a leading zero. */
export const positionIndex = (text: string): number | null => (/^(?:0|[1-9]\d*)$/.test(text) ? Number(text) : null);

/**
 * Where a position is on the map: for a position of a buffer of the model (`"<id>/<n>"`, `n` a decimal integer below
 * its capacity when that is recorded), the buffer's centre; null otherwise.
 */
export function positionPoint(model: MapModel, position: string): Point | null {
  const holder = holderOf(position);
  if (holder === position) return null;
  const n = positionIndex(position.slice(holder.length + 1));
  const facility = model.facilities.find((f) => f.id === holder && f.kind === "buffer");
  if (!facility || n === null || (facility.fill !== null && n >= facility.fill.capacity)) return null;
  return { x: facility.x, y: facility.y };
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

/**
 * Items sharing a position are spread along x, in natural id order and centred, by `symbolPx` plus 2 px
 * (spec section 5.2). Returns the pixel offset of each id.
 */
export function fanOut(
  items: readonly { id: string; x: number; y: number }[],
  symbolPx: number,
): Map<string, Point> {
  const groups = new Map<string, string[]>();
  for (const item of items) {
    const key = `${item.x.toFixed(6)}|${item.y.toFixed(6)}`;
    (groups.get(key) ?? groups.set(key, []).get(key)!).push(item.id);
  }
  const offsets = new Map<string, Point>();
  for (const group of groups.values()) {
    group.sort(naturalCompare);
    group.forEach((id, i) => offsets.set(id, { x: (i - (group.length - 1) / 2) * (symbolPx + 2), y: 0 }));
  }
  return offsets;
}
