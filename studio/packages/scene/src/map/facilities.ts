import type { Point } from "../project";
import { SYMBOL_PX, fanOut, naturalCompare, positionIndex, type FacilityItem, type StaticMap } from "./model";
import { finite, named, object, text, type Fields } from "./read";

/** The kinds drawn as facilities; any other kind (a 0.18.0 `warehouse` among them) is left to the glyphs. */
const KINDS = ["buffer", "parking_area", "charging_station"] as const;
type Kind = (typeof KINDS)[number];

const BOUND = /^(.*):(?:node|(?:input|output)_bays\/\d+)$/;

/**
 * The nodes each facility is bound to: `<id>:node`, `<id>:input_bays/<i>` and `<id>:output_bays/<i>`, by facility id,
 * in binding order, each once. The rest of a key never holds a colon, so the id is all before the last one.
 */
export function indexBindings(bindings: Fields): Map<string, string[]> {
  const index = new Map<string, string[]>();
  for (const [key, value] of Object.entries(bindings)) {
    const id = BOUND.exec(key)?.[1];
    if (id === undefined) continue;
    const endpoint = text(object(value)["endpoint"]);
    if (endpoint === null) continue;
    const nodes = index.get(id) ?? index.set(id, []).get(id)!;
    if (!nodes.includes(endpoint)) nodes.push(endpoint);
  }
  return index;
}

/**
 * A buffer's fill and its pallets per SKU: the keys of its `pallets` that are its own positions `"<id>/<n>"`, `n` a
 * decimal integer below its capacity (any other key is ignored), with the SKU its `skus` records for each. Null for the
 * other kinds and for a buffer without a recorded capacity.
 */
function bufferFill(
  id: string,
  kind: Kind,
  fields: Fields,
): { fill: FacilityItem["fill"]; stock: Record<string, number> | null } {
  const capacity = finite(fields["capacity"]);
  if (kind !== "buffer" || capacity === null || capacity < 0) return { fill: null, stock: null };
  const skus = object(fields["skus"]);
  const stock: Record<string, number> = Object.create(null);
  let occupied = 0;
  for (const key of Object.keys(object(fields["pallets"]))) {
    const n = key.startsWith(`${id}/`) ? positionIndex(key.slice(id.length + 1)) : null;
    if (n === null || n >= capacity) continue;
    occupied++;
    const sku = Object.hasOwn(skus, key) ? text(skus[key]) : null;
    if (sku !== null) stock[sku] = (stock[sku] ?? 0) + 1;
  }
  return { fill: { occupied, capacity }, stock };
}

/** What is shown under the name: the occupancy `<used> / <capacity>`; "" when the capacity is not recorded. */
function countOf(kind: Kind, fields: Fields, fill: FacilityItem["fill"]): string {
  if (kind === "buffer") return fill === null ? "" : `${fill.occupied} / ${fill.capacity}`;
  const capacity = finite(kind === "parking_area" ? fields["capacity"] : fields["slots"]);
  if (capacity === null) return "";
  const used =
    kind === "parking_area"
      ? Array.isArray(fields["parked"])
        ? fields["parked"].length
        : 0
      : (finite(fields["slots_in_use"]) ?? 0);
  return `${used} / ${capacity}`;
}

export interface FacilityInput {
  layout: Fields;
  state: Readonly<Record<string, Fields>>;
  /** Positions of every placed entity. */
  positions: ReadonlyMap<string, Point>;
}

/** Buffers, parking areas and charging stations that have a position, in natural id order. */
export function buildFacilities(input: FacilityInput, cache?: StaticMap): FacilityItem[] {
  const placements = object(object(input.layout["resolved"])["placements"]);
  let bound = cache?.bindings;
  if (!bound) {
    bound = indexBindings(object(input.layout["bindings"]));
    if (cache) cache.bindings = bound;
  }
  const items: Omit<FacilityItem, "offset">[] = [];
  for (const [id, fields] of Object.entries(input.state)) {
    const kind = KINDS.find((k) => k === fields["$kind"]);
    const at = input.positions.get(id);
    if (!kind || !at) continue;
    const place = object(placements[id]),
      footprint = object(place["footprint"]);
    const size = (v: unknown) => {
      const n = finite(v);
      return n !== null && n > 0 ? n : 1;
    };
    const { fill, stock } = bufferFill(id, kind, fields);
    items.push({
      id,
      kind,
      x: at.x,
      y: at.y,
      label: named(object(place["visual"])["label"]) ?? named(fields["label"]) ?? id,
      width: size(footprint["width"]),
      depth: size(footprint["depth"]),
      rotation: ((finite(place["rotation"]) ?? 0) * Math.PI) / 180,
      nodes: [...(bound.get(id) ?? [])],
      count: countOf(kind, fields, fill),
      fill,
      stock,
    });
  }
  items.sort((a, b) => naturalCompare(a.id, b.id));
  const offsets = fanOut(items, SYMBOL_PX.facility);
  return items.map((item) => ({ ...item, offset: offsets.get(item.id)! }));
}
