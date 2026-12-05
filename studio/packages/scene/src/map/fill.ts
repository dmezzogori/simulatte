import type { Fill } from "./model";
import { object, text, type Fields } from "./read";

/** The most positions a fill holds: a recorded capacity beyond it is taken as not known (a malformed recording). */
const MAX_POSITIONS = 4_194_304;

/**
 * The index of `position` among the positions of `holder`: `"<holder>/<n>"` with `n` a decimal integer (no sign and no
 * leading zero) below `capacity`; null for anything else.
 */
export function positionIndex(holder: string, position: string, capacity: number): number | null {
  if (position.length <= holder.length + 1 || !position.startsWith(holder) || position[holder.length] !== "/") return null;
  const digits = position.slice(holder.length + 1);
  if (!/^(?:0|[1-9]\d*)$/.test(digits)) return null;
  const n = Number(digits);
  return n < capacity ? n : null;
}

/** The most slots of a vertical that a `Uint16Array` count holds. */
const MAX_PER_VERTICAL = 65535;

/** What a fill was computed from: its maps are replaced, never edited, when a position changes (P3). */
interface Entry {
  pallets: unknown;
  reserved: unknown;
  exits: unknown;
  skus: unknown;
  capacity: unknown;
  fill: Fill;
  /** Occupied slots per vertical, for the rack shape that last asked for them. */
  rack?: { key: string; counts: Uint16Array };
}

/**
 * The fill of every holder, cached by entity id (P3). An entry is kept while the `pallets`, `reserved`, `exits`,
 * `skus` and `capacity` of the entity are the objects (or values) it was computed from: the trace's delta reader
 * replaces a map on every change, and the incremental replay keeps untouched entities by reference, so the objects of
 * a holder that did not change are the same ones. A seek, or a forward step into another chunk, gives new objects and
 * so recomputes; equal content in a new object recomputes too, which is correct and only slower. Nothing here is
 * invalidated by hand.
 */
export class HolderFills {
  readonly #entries = new Map<string, Entry>();
  #computed = 0;

  /** Fills computed so far, for tests. */
  get computed(): number {
    return this.#computed;
  }

  #entry(id: string, fields: Fields): Entry | null {
    const capacity = fields["capacity"];
    if (typeof capacity !== "number" || !Number.isInteger(capacity) || capacity < 1 || capacity > MAX_POSITIONS) {
      this.#entries.delete(id);
      return null;
    }
    const known = this.#entries.get(id);
    if (
      known &&
      known.pallets === fields["pallets"] &&
      known.reserved === fields["reserved"] &&
      known.exits === fields["exits"] &&
      known.skus === fields["skus"] &&
      known.capacity === capacity
    )
      return known;
    this.#computed++;
    const entry: Entry = {
      pallets: fields["pallets"],
      reserved: fields["reserved"],
      exits: fields["exits"],
      skus: fields["skus"],
      capacity,
      fill: compute(id, fields, capacity),
    };
    this.#entries.set(id, entry);
    return entry;
  }

  /**
   * The fill of a holder from its recorded fields: `occupied` counts the keys of `pallets` that are its positions
   * (`"<id>/<n>"`, `n` below the capacity; any other key is ignored), `reserved` those of `reserved` that are not
   * occupied, `leaving` those of `exits` that are occupied, `skus` the SKUs its `skus` records for the occupied ones.
   * Null when `capacity` is not a positive integer.
   */
  fill(id: string, fields: Fields): Fill | null {
    return this.#entry(id, fields)?.fill ?? null;
  }

  /**
   * The occupied slots of each vertical of a rack (`verticals` of them, `sides` and `levels` per vertical, the slot
   * index `(vertical * sides + side) * levels + level`), over all its levels and sides (P4). All zero without a fill,
   * and for a vertical of more than 65,535 slots.
   */
  rack(id: string, fields: Fields, sides: number, levels: number, verticals: number): Uint16Array {
    const entry = this.#entry(id, fields);
    const per = sides * levels;
    // a vertical of more than 65,535 slots would wrap its count: such a shape is taken as not recorded
    if (!entry || sides < 1 || levels < 1 || per > MAX_PER_VERTICAL) return new Uint16Array(verticals);
    const key = `${sides}|${levels}|${verticals}`;
    if (entry.rack?.key === key) return entry.rack.counts;
    const counts = new Uint16Array(verticals),
      slots = entry.fill.slots;
    for (let i = 0; i < slots.length; i++) {
      const vertical = Math.floor(i / per);
      if (vertical >= verticals) break;
      if (slots[i] === 1 || slots[i] === 3) counts[vertical]!++;
    }
    entry.rack = { key, counts };
    return counts;
  }

  /** Drops the entry of every id that is not in `ids`. */
  retain(ids: ReadonlySet<string>): void {
    for (const id of this.#entries.keys()) if (!ids.has(id)) this.#entries.delete(id);
  }
}

function compute(id: string, fields: Fields, capacity: number): Fill {
  const slots = new Uint8Array(capacity);
  const skus: Record<string, number> = Object.create(null);
  const recorded = object(fields["skus"]);
  let occupied = 0,
    reserved = 0,
    leaving = 0;
  const pallets = object(fields["pallets"]);
  for (const key of Object.keys(pallets)) {
    const n = positionIndex(id, key, capacity);
    if (n === null) continue;
    slots[n] = 1;
    occupied++;
    const sku = Object.hasOwn(recorded, key) ? text(recorded[key]) : null;
    if (sku !== null) skus[sku] = (skus[sku] ?? 0) + 1;
  }
  for (const key of Object.keys(object(fields["reserved"]))) {
    const n = positionIndex(id, key, capacity);
    if (n === null || slots[n] !== 0) continue;
    slots[n] = 2;
    reserved++;
  }
  for (const key of Object.keys(object(fields["exits"]))) {
    const n = positionIndex(id, key, capacity);
    if (n === null || slots[n] !== 1) continue;
    slots[n] = 3;
    leaving++;
  }
  return { capacity, occupied, reserved, leaving, slots, skus };
}
