import {
  holderOf,
  nameOf,
  naturalCompare,
  rackBanded,
  rackStriped,
  routeIndex,
  underWay,
  type DockShape,
  type FacilityItem,
  type Fill,
  type LineShape,
  type MapModel,
  type RackShape,
  type TruckItem,
  type VehicleItem,
} from "./model";
import { finite, named, object, strings, type Fields } from "./read";
import { orderAtDock, orderBrief, orderOfArea, ordersOfDock } from "./shipping";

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
  if (facility && fields) return facilityLines(model, state, facility, fields, make);
  const dock = model.facilities.find((f) => f.shape?.kind === "dock" && f.shape.truck?.id === id);
  if (dock && fields) return truckLines(model, dock, (dock.shape as DockShape).truck!, make);
  // the stand of a production line is part of it (P11), and its detail is the stand's own
  if (fields && kind === "stand" && model.parts.some((part) => part.id === id)) return standLines(state, id, fields, make);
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

/** What a one-position holder (a stand) holds, from its recorded maps: the pallet and its SKU (null when not recorded). */
export function standHolds(state: Readonly<Record<string, Fields>>, id: string): { pallet: string; sku: string | null } | null {
  const fields = Object.hasOwn(state, id) ? state[id]! : null;
  if (!fields) return null;
  const at = `${id}/0`;
  const pallets = object(fields["pallets"]),
    skus = object(fields["skus"]);
  const pallet = Object.hasOwn(pallets, at) ? named(pallets[at]) : null;
  return pallet === null ? null : { pallet, sku: Object.hasOwn(skus, at) ? named(skus[at]) : null };
}
/** `<pallet> (<sku>)`, or the pallet alone without an SKU. */
export const palletText = (held: { pallet: string; sku: string | null }): string =>
  held.sku !== null ? `${held.pallet} (${held.sku})` : held.pallet;
/** The missions that reserve a position of a holder (a reservation on an occupied position is not one), in position order. */
function reservations(state: Readonly<Record<string, Fields>>, id: string): string[] {
  const fields = Object.hasOwn(state, id) ? state[id]! : null;
  if (!fields) return [];
  const pallets = object(fields["pallets"]),
    reserved = object(fields["reserved"]);
  const found: string[] = [];
  for (const [position, mission] of Object.entries(reserved)) {
    const mine = named(mission);
    if (mine !== null && !Object.hasOwn(pallets, position) && !found.includes(mine)) found.push(mine);
  }
  return found;
}

/** `Occupied <o> of <c> · reserved <r> · leaving <e>`: the line of a rack and of a staging area. */
const occupancy = (fill: Fill): string =>
  `Occupied ${fill.occupied} of ${fill.capacity} · reserved ${fill.reserved} · leaving ${fill.leaving}`;
/** The vehicles standing at a node of the facility, not under way (a vehicle under way keeps the node it left). */
const vehiclesAt = (model: MapModel, nodes: readonly string[], make: Make): DetailLine => {
  const here = model.vehicles.filter((v) => v.arc === null && v.node !== null && nodes.includes(v.node)).map((v) => v.id);
  return make(`Vehicles at it: ${joined(namesOf(model, here), "none")}`, here);
};
/** The most aisle nodes a rack's detail names. */
const NODES_SHOWN = 6;

/** The faces of a rack as the map draws them: one band on each side of its aisle that has slots; null when it is not drawn in bands. */
function rackFaces(shape: RackShape): string | null {
  // a rack without its constants is drawn as its outline, not as bands
  if (!rackBanded(shape)) return null;
  if (shape.sides.length >= 2) return "One rack, two faces: its slots left and right of one aisle, drawn as a band on each side of it";
  if (shape.sides.length === 1) return `One face: its slots ${shape.sides[0]} of its aisle, drawn as one band beside it`;
  return null;
}

/** The rows of a rack's band as the map draws them at true size: its levels, level 0 by the aisle; null when its slots are not drawn one by one. */
function rackRows(shape: RackShape): string | null {
  const levels = shape.levels,
    last = levels.length - 1;
  // only a rack whose slots are drawn one by one shows its levels as rows
  if (levels.length === 0 || !rackStriped(shape)) return null;
  if (levels.length === 1) return `At true size a band is its one level, ${one(levels[0]!)} m`;
  return `At true size a band's rows are its levels seen from above: level 0 (${one(levels[0]!)} m) by the aisle, level ${last} (${one(levels[last]!)} m) furthest out`;
}

function rackLines(model: MapModel, f: FacilityItem, make: Make): DetailLine[] {
  const lines: DetailLine[] = [];
  const fill = f.fill,
    shape = f.shape?.kind === "rack" ? f.shape : null;
  if (fill) lines.push(make(occupancy(fill)));
  if (shape) {
    // a fact that the entity does not record (a count of 0, an empty list) is left out of the line
    const spans = shape.placesPerSpan > 0 ? Math.ceil(shape.verticals / shape.placesPerSpan) : 0;
    const facts = [
      ...(shape.verticals > 0 ? [`${shape.verticals} verticals`] : []),
      ...(spans > 0 ? [`${spans} spans of ${shape.placesPerSpan}`] : []),
      ...(shape.sides.length > 0 ? [`sides ${shape.sides.join(", ")}`] : []),
      ...(shape.levels.length > 0 ? [`levels ${shape.levels.map(one).join(", ")} m`] : []),
    ];
    if (facts.length > 0) lines.push(make(facts.join(" · ")));
    // how the map draws it (D1): one rack is the faces of one aisle, and a band's rows are its levels
    const face = rackFaces(shape);
    if (face) lines.push(make(face));
    const rows = rackRows(shape);
    if (rows) lines.push(make(rows));
    if (fill && shape.levels.length > 0) {
      // the slot of a vertical, a side and a level is `(vertical * sides + side) * levels + level`
      const per = shape.verticals * shape.sides.length;
      const occupied = shape.levels.map(() => 0);
      for (let i = 0; i < fill.slots.length; i++) if (fill.slots[i] === 1 || fill.slots[i] === 3) occupied[i % shape.levels.length]!++;
      lines.push(make(`By level: ${shape.levels.map((h, i) => `${one(h)} m ${occupied[i]} of ${per}`).join(" · ")}`));
    }
    const serving = shape.serving.map(({ vertical, agv }) => `vertical ${vertical} by ${nameOf(model, agv)}`);
    lines.push(make(`Serving: ${joined(serving, "nobody")}`, shape.serving.map((s) => s.agv)));
  }
  if (f.nodes.length) {
    const shown = f.nodes.slice(0, NODES_SHOWN),
      more = f.nodes.length - shown.length;
    lines.push(make(`Aisle nodes ${shown.join(", ")}${more > 0 ? ` and ${more} more` : ""}`, shown));
    lines.push(vehiclesAt(model, f.nodes, make));
  }
  return lines;
}

function stagingLines(model: MapModel, f: FacilityItem, make: Make): DetailLine[] {
  const lines: DetailLine[] = [];
  const fill = f.fill,
    shape = f.shape?.kind === "staging_area" ? f.shape : null;
  if (fill) lines.push(make(occupancy(fill)));
  if (model.shipping) {
    // the order the area holds (W100): assigned to it and its area not freed
    const held = orderOfArea(model, f.id);
    lines.push(make(`Order: ${held ? orderBrief(held) : "none"}`));
  }
  if (shape) {
    const facts = [
      ...(shape.rows > 0 && shape.columns > 0 ? [`${shape.rows} rows × ${shape.columns} columns`] : []),
      ...(shape.dropOff ? [`drop-off from ${shape.dropOff}`] : []),
      ...(shape.pickUp ? [`pick-up from ${shape.pickUp}`] : []),
    ];
    if (facts.length > 0) lines.push(make(facts.join(" · ")));
    if (fill && shape.columns > 0)
      for (let row = 0; row < shape.rows; row++) {
        let occupied = 0,
          reserved = 0;
        for (let i = row * shape.columns; i < Math.min((row + 1) * shape.columns, fill.slots.length); i++) {
          if (fill.slots[i] === 1 || fill.slots[i] === 3) occupied++;
          else if (fill.slots[i] === 2) reserved++;
        }
        const parts = [...(occupied ? [`${occupied} occupied`] : []), ...(reserved ? [`${reserved} reserved`] : [])];
        lines.push(make(`Row ${row}: ${parts.length ? parts.join(", ") : "empty"}`));
      }
  }
  if (f.nodes.length) lines.push(vehiclesAt(model, f.nodes, make));
  return lines;
}

function dockLines(model: MapModel, f: FacilityItem, make: Make): DetailLine[] {
  const shape = f.shape?.kind === "dock" ? f.shape : null;
  const lines: DetailLine[] = [];
  if (shape) {
    lines.push(make(`Bed ${one(shape.length)} × ${one(shape.width)} m`));
    const truck = shape.truck;
    lines.push(
      truck
        ? make(`Truck ${truck.label}: ${truck.fill?.occupied ?? 0} of ${truck.capacity} loaded`, [truck.id])
        : make("No truck"),
    );
    lines.push(
      truck?.inside ? make(`Inside: ${nameOf(model, truck.inside)}`, [truck.inside]) : make("Inside: nobody"),
    );
  }
  if (model.shipping) {
    // the order whose truck is at the dock, and the orders assigned to its areas (W100), freed areas included
    const at = orderAtDock(model, f.id);
    lines.push(make(`Order at it: ${at ? orderBrief(at) : "none"}`));
    const assigned = ordersOfDock(model, f.id);
    const where = assigned.map((o) => `${o.id} (${nameOf(model, o.area!)}${o.areaFreed ? ", freed" : ""})`);
    lines.push(make(`Orders of its areas: ${joined(where, "none")}`, assigned.map((o) => o.area!)));
  }
  if (f.nodes.length) {
    lines.push(make(`${f.nodes.length > 1 ? "Nodes" : "Node"} ${f.nodes.join(", ")}`, f.nodes));
    lines.push(vehiclesAt(model, f.nodes, make));
  }
  return lines;
}

function truckLines(model: MapModel, dock: FacilityItem, truck: TruckItem, make: Make): DetailLine[] {
  const lines = [make(`${truck.label} · truck at ${dock.label}`, [dock.id])];
  // the order the truck serves (W100): the order whose truck it is
  if (model.shipping) {
    const order = model.shipping.orders.find((o) => o.truck === truck.id);
    lines.push(make(`Order: ${order ? orderBrief(order) : "none"}`));
  }
  const fill = truck.fill;
  const loaded = Object.entries(fill?.skus ?? {}).sort(([a], [b]) => naturalCompare(a, b));
  lines.push(make(`Loaded ${fill?.occupied ?? 0} of ${truck.capacity}: ${joined(loaded.map(([sku, n]) => `${sku} ${n}`), "none")}`));
  lines.push(truck.inside ? make(`Inside: ${nameOf(model, truck.inside)}`, [truck.inside]) : make("Inside: nobody"));
  lines.push(make(`Reserved ${fill?.reserved ?? 0}`));
  return lines;
}

/** `Holds <pallet> (<sku>)` or `Free`, and `Reserved by mission <id>` when a mission reserves the position. */
function standHoldLines(state: Readonly<Record<string, Fields>>, stand: string, make: Make): DetailLine[] {
  const held = standHolds(state, stand);
  const lines = [make(held ? `Holds ${palletText(held)}` : "Free")];
  const by = reservations(state, stand);
  if (by.length) lines.push(make(`Reserved by mission ${by.join(", ")}`));
  return lines;
}

/** A stand that is part of a production line: the same lines as any stand. */
function standLines(state: Readonly<Record<string, Fields>>, id: string, fields: Fields, make: Make): DetailLine[] {
  const label = named(fields["label"]) ?? id;
  return [make(`${label} · stand`), ...standHoldLines(state, id, make)];
}

const WORDS: Readonly<Record<string, string>> = { free: "free", producing: "producing", awaiting_pickup: "awaiting pickup" };
/** A production line's recorded state in words; a state that is not one of the three is printed as recorded. */
export const statusWords = (state: string): string => (Object.hasOwn(WORDS, state) ? WORDS[state]! : state);

function lineLines(state: Readonly<Record<string, Fields>>, f: FacilityItem, shape: LineShape, make: Make): DetailLine[] {
  const lines = [make(`${f.label} · production line`)];
  if (shape.stand !== null) lines.push(...standHoldLines(state, shape.stand, make));
  const status = [
    ...(shape.state !== "" ? [`Status ${statusWords(shape.state)}`] : []),
    ...(shape.batch ? [`SKU ${shape.batch.sku}`, `batch ${shape.batch.id}`] : []),
  ];
  if (status.length) lines.push(make(status.join(" · ")));
  if (shape.stand !== null) lines.push(make(`Stand ${shape.stand}`, [shape.stand]));
  return lines;
}

function facilityLines(
  model: MapModel,
  state: Readonly<Record<string, Fields>>,
  f: FacilityItem,
  fields: Fields,
  make: Make,
): DetailLine[] {
  if (f.kind === "rack") return [make(`${f.label} · rack`), ...rackLines(model, f, make)];
  if (f.kind === "staging_area") return [make(`${f.label} · staging area`), ...stagingLines(model, f, make)];
  if (f.kind === "dock") return [make(`${f.label} · dock`), ...dockLines(model, f, make)];
  if (f.kind === "stand") return [make(`${f.label} · stand`), ...standHoldLines(state, f.id, make)];
  if (f.shape?.kind === "production_line") return lineLines(state, f, f.shape, make);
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
  // the vehicles on their way to a place reserved for them, and a station's queued requests, oldest first (I6)
  if (f.kind === "parking_area" || f.kind === "charging_station") {
    const listed: [string, string[]][] = [["Reserved", strings(fields["reserved"])]];
    if (f.kind === "charging_station") listed.push(["Queued", strings(fields["queue"])]);
    for (const [name, ids] of listed) if (ids.length) lines.push(make(`${name} ${ids.length}: ${namesOf(model, ids).join(", ")}`, ids));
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
