import {
  holderOf,
  nameOf,
  naturalCompare,
  routeIndex,
  underWay,
  type FacilityItem,
  type MapModel,
  type VehicleItem,
} from "./model";
import { finite, strings, type Fields } from "./read";

/** One line of the click detail; `refs` are the ids named in it that can be selected, in order of appearance. */
export interface DetailLine {
  text: string;
  refs?: readonly string[];
}

/** The strings of a recorded list; null when the field is not a list (the line is then left out). */
const listed = (v: unknown): string[] | null => (Array.isArray(v) ? strings(v) : null);
const one = (n: number): string => n.toFixed(1);
const joined = (names: readonly string[], none: string): string => (names.length ? names.join(", ") : none);
const quantities = (load: Readonly<Record<string, number>>): string =>
  Object.entries(load)
    .map(([sku, n]) => `${n} ${sku}`)
    .join(", ");
const degrees = (radians: number): number => (((Math.round((radians * 180) / Math.PI) % 360) + 360) % 360) % 360;

/** Every id of the model that can be selected, built once per model object (the player asks on every frame). */
const selectables = new WeakMap<MapModel, ReadonlySet<string>>();
function selectableOf(model: MapModel): ReadonlySet<string> {
  let ids = selectables.get(model);
  if (!ids) {
    ids = new Set<string>([
      ...model.vehicles.map((v) => v.id),
      ...model.facilities.map((f) => f.id),
      // a truck is part of its dock (P8), and the stand of a production line part of the line (P11)
      ...model.facilities.flatMap((f) => (f.shape?.kind === "dock" && f.shape.truck ? [f.shape.truck.id] : [])),
      ...model.parts.map((part) => part.id),
      ...model.nodes.map((n) => n.id),
      ...model.strips.map((s) => s.id),
      ...Object.keys(model.zones),
    ]);
    selectables.set(model, ids);
  }
  return ids;
}

/**
 * The readable description of an element (spec section 5.7), from the map model and, for what the model does
 * not carry, the frame's state. Null for an id of a kind it does not cover.
 */
export function describe(model: MapModel, state: Readonly<Record<string, Fields>>, id: string): readonly DetailLine[] | null {
  const fields = Object.hasOwn(state, id) ? state[id]! : null;
  const kind = fields?.["$kind"];
  const selectable = selectableOf(model);
  /** A line, with a ref for each of its ids that is in the model, once each. */
  const make = (text: string, named: readonly string[] = []): DetailLine => {
    const refs = [...new Set(named.filter((name) => selectable.has(name)))];
    return refs.length ? { text, refs } : { text };
  };

  const vehicle = model.vehicles.find((v) => v.id === id);
  if (vehicle && kind === "agv") return vehicleLines(model, vehicle, make);
  const facility = model.facilities.find((f) => f.id === id);
  if (facility && fields) return facilityLines(model, facility, fields, make);
  if (fields && kind === "node" && model.nodes.some((n) => n.id === id)) return nodeLines(model, id, fields, make);
  if (fields && kind === "segment" && model.strips.some((s) => s.id === id)) return segmentLines(model, id, fields, make);
  if (fields && kind === "zone" && Object.hasOwn(model.zones, id)) return zoneLines(model, id, fields, make);
  return null;
}

type Make = (text: string, named?: readonly string[]) => DetailLine;
/** The names of ids as the line prints them (`nameOf`); the refs stay the ids. */
const namesOf = (model: MapModel, ids: readonly string[]): string[] => ids.map((id) => nameOf(model, id));

function vehicleLines(model: MapModel, v: VehicleItem, make: Make): DetailLine[] {
  const lines: DetailLine[] = [make([v.label, ...(v.fleet !== null ? [`fleet ${v.fleet}`] : []), v.state].join(" · "))];

  // what it carries (a 0.18.0 recording: its load) and its mission, with refs to the two holders in the model
  const carried = v.pallet !== null ? `Pallet ${v.pallet}` : v.loaded ? `Load ${quantities(v.load)}` : "Empty";
  const m = v.mission;
  lines.push(
    m === null
      ? make(carried)
      : make(`${carried} · mission ${m.id} (${m.state}), ${m.origin} → ${m.destination}`, [
          holderOf(m.origin),
          holderOf(m.destination),
        ]),
  );

  // where it is
  const where: string[] = [];
  const at: string[] = [];
  if (v.arc) {
    where.push(`On ${v.arc.from} → ${v.arc.to}`);
    at.push(v.arc.from, v.arc.to);
  } else if (v.node !== null) {
    where.push(`At node ${v.node}`);
    at.push(v.node);
  }
  if (v.headingKnown) where.push(`heading ${degrees(v.heading)}°`);
  if (v.speed !== null) where.push(`speed ${one(v.speed)} m/s`);
  // a line never starts with a lowercase fragment
  if (where.length) lines.push(make(where.join(" · ").replace(/^./, (c) => c.toUpperCase()), at));

  if (v.battery !== null) {
    const percent = v.batteryCapacity !== null && v.batteryCapacity > 0 ? ` (${Math.round((100 * v.battery) / v.batteryCapacity)} %)` : "";
    lines.push(make(`Battery ${one(v.battery)}${percent}`));
  }

  if (v.route) {
    const nodes = [...v.route.nodes];
    if (nodes[nodes.length - 1] !== v.route.destination) nodes.push(v.route.destination);
    const next = nextNode(nodes.length, v);
    lines.push(make(`Route ${nodes.map((n, i) => (i === next ? `[${n}]` : n)).join(" → ")}`, nodes));
  }

  // a stranded vehicle keeps its last wait: the map shows it as stranded, so the detail does not call it waiting
  // how long is the model's own `waited`; without a recorded start neither how long nor since when is known
  if (v.wait && v.shown === "waiting") {
    const how = v.waited !== null ? ` ${v.waited} s` : "";
    const since = v.wait.since !== null ? ` (since ${one(v.wait.since)})` : "";
    lines.push(make(`Waiting${how}${since}${v.wait.node !== "" ? ` to enter ${v.wait.node}` : ""}`, [v.wait.node]));
    if (v.wait.resources.length) lines.push(make(`Needs ${v.wait.resources.join(", ")}`, v.wait.resources));
    if (v.wait.blockers.length)
      lines.push(make(`Blocked by ${namesOf(model, v.wait.blockers).join(", ")}`, v.wait.blockers));
  }

  if (v.holds.length) lines.push(make(`Holds ${v.holds.join(", ")}`, v.holds));
  if (v.size) lines.push(make(`Size ${one(v.size.length)} × ${one(v.size.width)} m`));
  return lines;
}

/**
 * The index of the next node of the route, among `length` nodes (the route's, with its destination appended when it
 * is not the last): its arc's `to`, or the one after the node it stands on (`routeIndex`).
 */
function nextNode(length: number, v: VehicleItem): number {
  const i = routeIndex(v);
  if (v.arc) return i;
  return i >= 0 && i + 1 < length ? i + 1 : -1;
}

function facilityLines(model: MapModel, f: FacilityItem, fields: Fields, make: Make): DetailLine[] {
  const lines = [make(`${f.label} · ${f.kind.replace("_", " ")}`)];
  const slots = finite(fields["slots_in_use"]);
  if (f.kind === "buffer") {
    if (f.fill !== null) {
      const stock = Object.entries(f.stock ?? {}).sort(([a], [b]) => naturalCompare(a, b));
      lines.push(make(`Pallets ${f.fill.occupied} of ${f.fill.capacity}`));
      lines.push(make(`By SKU: ${joined(stock.map(([sku, n]) => `${sku} ${n}`), "none")}`));
    }
  } else if (f.kind === "parking_area") {
    const parked = strings(fields["parked"]);
    const capacity = finite(fields["capacity"]);
    lines.push(
      make(
        `Parked ${parked.length}${capacity !== null ? ` of ${capacity}` : ""}${parked.length ? `: ${namesOf(model, parked).join(", ")}` : ""}`,
        parked,
      ),
    );
  } else if (slots !== null) {
    const total = finite(fields["slots"]);
    lines.push(make(`Slots in use ${slots}${total !== null ? ` of ${total}` : ""}`));
  }
  if (f.nodes.length) {
    lines.push(make(`${f.nodes.length > 1 ? "Nodes" : "Node"} ${f.nodes.join(", ")}`, f.nodes));
    // a vehicle under way keeps the node it left as its recorded node: it is not at it
    const here = model.vehicles.filter((v) => v.arc === null && v.node !== null && f.nodes.includes(v.node)).map((v) => v.id);
    lines.push(make(`Vehicles at it: ${joined(namesOf(model, here), "none")}`, here));
  }
  if (f.kind === "buffer") {
    // the missions under way, by the holder of their origin and of their destination, in mission id order
    const bound = model.vehicles
      .filter((v) => underWay(v.mission))
      .sort((a, b) => naturalCompare(a.mission!.id, b.mission!.id) || naturalCompare(a.id, b.id));
    for (const [label, end] of [
      ["Missions from it", "origin"],
      ["Missions to it", "destination"],
    ] as const) {
      const ofIt = bound.filter((v) => holderOf(v.mission![end]) === f.id);
      lines.push(
        make(
          `${label}: ${joined(ofIt.map((v) => `${v.mission!.id} (${v.label})`), "none")}`,
          ofIt.map((v) => v.id),
        ),
      );
    }
  }
  return lines;
}

function nodeLines(model: MapModel, id: string, fields: Fields, make: Make): DetailLine[] {
  const lines = [make(`Node ${id}`)];
  const standing = listed(fields["agvs"]);
  if (standing) lines.push(make(`Vehicles on it: ${joined(namesOf(model, standing), "none")}`, standing));
  const holders = listed(fields["reserved_by"]);
  if (holders) lines.push(make(`Held by: ${joined(namesOf(model, holders), "nobody")}`, holders));
  const capacity = finite(fields["capacity"]);
  if (capacity !== null) lines.push(make(`Capacity ${capacity}`));
  for (const f of model.facilities) if (f.nodes.includes(id)) lines.push(make(`Bound to ${f.label}`, [f.id]));
  return lines;
}

function segmentLines(model: MapModel, id: string, fields: Fields, make: Make): DetailLine[] {
  const lines = [make(`Segment ${id}`)];
  const source = typeof fields["source"] === "string" ? fields["source"] : null;
  const target = typeof fields["target"] === "string" ? fields["target"] : null;
  if (source !== null && target !== null) lines.push(make(`Between ${source} and ${target}`, [source, target]));
  const length = finite(fields["length"]);
  if (length !== null) lines.push(make(`Length ${one(length)} m`));
  if (source !== null && target !== null)
    for (const [from, to, holders] of [
      [source, target, listed(fields["forward"])],
      [target, source, listed(fields["backward"])],
    ] as const)
      if (holders) lines.push(make(`Held ${from} → ${to} by: ${joined(namesOf(model, holders), "nobody")}`, holders));
  return lines;
}

function zoneLines(model: MapModel, id: string, fields: Fields, make: Make): DetailLine[] {
  const lines = [make(`Zone ${id}`)];
  if (typeof fields["rule"] === "string") lines.push(make(`Rule ${fields["rule"]}`));
  const capacity = finite(fields["capacity"]);
  if (capacity !== null) lines.push(make(`Capacity ${capacity}`));
  const members = listed(fields["members"]);
  if (members) lines.push(make(`Members: ${joined(members, "none")}`, members));
  const holders = listed(fields["reserved_by"]);
  if (holders) lines.push(make(`Held by: ${joined(namesOf(model, holders), "nobody")}`, holders));
  if (typeof fields["orientation"] === "string") lines.push(make(`Orientation ${fields["orientation"]}`));
  return lines;
}
