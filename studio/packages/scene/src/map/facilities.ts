import type { Point } from "../project";
import { HolderFills } from "./fill";
import { dockShape, lineShape, rackShape, standOf, stagingShape, type HolderContext } from "./holders";
import {
  SYMBOL_PX,
  fanOut,
  naturalCompare,
  type FacilityItem,
  type FacilityKind,
  type FieldNodes,
  type Fill,
  type Shape,
  type StaticMap,
} from "./model";
import { clipLabel, finite, named, object, strings, text, type Fields } from "./read";
import { heldOrder, orderOfTruck, type Shipping } from "./shipping";

/**
 * The kinds drawn as facilities; any other kind is left to the glyphs, but for the kinds a map skips (`UNPLACEABLE` in
 * `draw/pick.ts`, a 0.18.0 `warehouse` among them), which are neither drawn, labelled nor picked.
 */
const KINDS: readonly FacilityKind[] = [
  "buffer",
  "stand",
  "production_line",
  "rack",
  "staging_area",
  "dock",
  "parking_area",
  "charging_station",
];
/** The kinds that hold pallets in positions of their own, and so have a fill. */
const HOLDERS: ReadonlySet<FacilityKind> = new Set<FacilityKind>(["buffer", "stand", "rack", "staging_area"]);

/** The binding fields that bind a facility to nodes, in the order `FacilityItem.nodes` lists them. */
const FIELDS = ["node", "aisle", "positions", "access", "input_bays", "output_bays"] as const;
const BOUND = /^(.*):(node|aisle|positions|access|input_bays|output_bays)(?:\/(0|[1-9]\d*))?$/;

/**
 * The nodes each facility is bound to: `<id>:<field>` and `<id>:<field>/<i>` for the fields above, by facility id and
 * field, with the node ids by index (a field without an index is index 0; the first binding of an index wins). The
 * rest of a key never holds a colon, so the id is all before the last one.
 */
export function indexBindings(bindings: Fields): Map<string, FieldNodes> {
  const index = new Map<string, Map<string, Map<number, string>>>();
  for (const [key, value] of Object.entries(bindings)) {
    const match = BOUND.exec(key);
    if (!match) continue;
    const endpoint = text(object(value)["endpoint"]);
    if (endpoint === null) continue;
    const [, id, field, i] = match as unknown as [string, string, string, string | undefined];
    const fields = index.get(id) ?? index.set(id, new Map()).get(id)!;
    const nodes = fields.get(field) ?? fields.set(field, new Map()).get(field)!;
    const at = i === undefined ? 0 : Number(i);
    if (!nodes.has(at)) nodes.set(at, endpoint);
  }
  return index;
}

/** The nodes of a facility's bindings in the order of `FIELDS`, each by index, each once. */
function nodesOf(fields: FieldNodes): readonly string[] {
  const nodes = new Set<string>();
  for (const field of FIELDS)
    for (const [, node] of [...(fields.get(field) ?? [])].sort(([a], [b]) => a - b)) nodes.add(node);
  return [...nodes];
}

/**
 * What is shown under the name: the occupancy `<used> / <capacity>`; "" when it is not recorded. A parking area and a
 * charging station count the places held, taken or reserved: a vehicle on its way holds its place (I6). A dock with a
 * truck names what the truck serves: the order whose truck it is when `shipping` records one (W100), with its progress
 * `<loaded> / <quantity>` (`order-1 · 4 / 5`, the loaded count alone without a quantity), else the truck's label with
 * the bed's `<loaded> / <capacity>` (`T1 · 4 / 6`); the name is clipped as a label (`clipLabel`); "" without a truck.
 */
function countOf(
  kind: FacilityKind,
  fields: Fields,
  fill: Fill | null,
  shape: Shape | null,
  shipping: Shipping | null,
): string {
  if (HOLDERS.has(kind) && kind !== "stand") return fill === null ? "" : `${fill.occupied} / ${fill.capacity}`;
  if (shape?.kind === "dock") {
    const truck = shape.truck;
    if (!truck) return "";
    const order = orderOfTruck(shipping, truck.id);
    if (order)
      return `${clipLabel(order.id)} · ${order.quantity !== null ? `${order.loaded} / ${order.quantity}` : order.loaded}`;
    const name = clipLabel(truck.label);
    return truck.fill ? `${name} · ${truck.fill.occupied} / ${truck.capacity}` : name;
  }
  if (kind !== "parking_area" && kind !== "charging_station") return "";
  const capacity = finite(kind === "parking_area" ? fields["capacity"] : fields["slots"]);
  if (capacity === null) return "";
  const taken =
    kind === "parking_area"
      ? Array.isArray(fields["parked"])
        ? fields["parked"].length
        : 0
      : (finite(fields["slots_in_use"]) ?? 0);
  return `${taken + strings(fields["reserved"]).length} / ${capacity}`;
}

/**
 * The order the count of a dock or staging area is about is past its deadline (`FacilityItem.late`): the order of the
 * dock's truck, as its count names it, or the order the area holds.
 */
function lateOf(id: string, kind: FacilityKind, shape: Shape | null, shipping: Shipping | null): boolean {
  if (!shipping) return false;
  if (shape?.kind === "dock") return shape.truck !== null && orderOfTruck(shipping, shape.truck.id)?.late === true;
  if (kind === "staging_area") return heldOrder(shipping, id)?.late === true;
  return false;
}

export interface FacilityInput {
  layout: Fields;
  state: Readonly<Record<string, Fields>>;
  /** Positions of every placed entity. */
  positions: ReadonlyMap<string, Point>;
  /** The fill cache of the projector; a fresh one (no reuse) without it. */
  fills?: HolderFills;
  /** The plant's yard and open orders (W100), which name the order of a dock's truck in its count; absent without them. */
  shipping?: Shipping | null;
}

/** The facilities of a frame, and the ids that are part of one of them with their owner (P11). */
export interface Facilities {
  items: FacilityItem[];
  parts: { id: string; of: string }[];
}

/**
 * The facilities that have a position, in natural id order: buffers, stands, production lines, racks, staging areas,
 * docks, parking areas and charging stations. A truck is part of its dock's shape, and a stand that a placed production
 * line names is part of that line and no item of its own (`parts`).
 */
export function buildFacilities(input: FacilityInput, cache?: StaticMap): Facilities {
  const placements = object(object(input.layout["resolved"])["placements"]);
  let bound = cache?.bindings,
    lists = cache?.nodeLists;
  if (!bound || !lists) {
    bound = indexBindings(object(input.layout["bindings"]));
    lists = new Map([...bound].map(([id, fields]) => [id, nodesOf(fields)]));
    if (cache) {
      cache.bindings = bound;
      cache.nodeLists = lists;
    }
  }
  const fills = input.fills ?? new HolderFills();
  const placed: { id: string; kind: FacilityKind; fields: Fields; at: Point }[] = [];
  for (const [id, fields] of Object.entries(input.state)) {
    const kind = KINDS.find((k) => k === fields["$kind"]);
    const at = input.positions.get(id);
    if (kind && at) placed.push({ id, kind, fields, at });
  }
  placed.sort((a, b) => naturalCompare(a.id, b.id));
  // the stand of a production line is part of the line; two lines naming one stand: the first in id order has it
  const owners = new Map<string, string>();
  for (const { id, kind, fields } of placed) {
    const stand = kind === "production_line" ? standOf(input.state, fields) : null;
    if (stand !== null && stand !== id && !owners.has(stand)) owners.set(stand, id);
  }
  const items: Omit<FacilityItem, "offset">[] = [];
  for (const { id, kind, fields, at } of placed) {
    if (kind === "stand" && owners.has(id)) continue;
    const place = object(placements[id]),
      footprint = object(place["footprint"]);
    const size = (v: unknown) => {
      const n = finite(v);
      return n !== null && n > 0 ? n : 1;
    };
    const width = size(footprint["width"]),
      depth = size(footprint["depth"]);
    const fill = HOLDERS.has(kind) ? fills.fill(id, fields) : null;
    const context: HolderContext = {
      id,
      fields,
      state: input.state,
      positions: input.positions,
      nodes: bound.get(id),
      fills,
      fill,
      cache,
      shipping: input.shipping ?? null,
    };
    const shape: Shape | null =
      kind === "rack"
        ? rackShape(context)
        : kind === "staging_area"
          ? stagingShape(context)
          : kind === "dock"
            ? dockShape(context, width, depth)
            : kind === "production_line"
              ? lineShape(context)
              : null;
    items.push({
      id,
      kind,
      x: at.x,
      y: at.y,
      label: named(object(place["visual"])["label"]) ?? named(fields["label"]) ?? id,
      width,
      depth,
      rotation: ((finite(place["rotation"]) ?? 0) * Math.PI) / 180,
      nodes: lists.get(id) ?? [],
      count: countOf(kind, fields, fill, shape, input.shipping ?? null),
      late: lateOf(id, kind, shape, input.shipping ?? null),
      fill,
      shape,
      stock: fill?.skus ?? null,
    });
  }
  const offsets = fanOut(items, SYMBOL_PX.facility);
  return {
    items: items.map((item) => ({ ...item, offset: offsets.get(item.id)! })),
    parts: [...owners].map(([id, of]) => ({ id, of })).sort((a, b) => naturalCompare(a.id, b.id)),
  };
}
