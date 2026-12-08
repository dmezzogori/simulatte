import { palletText, standHolds, statusWords } from "./describe";
import { nameOf, naturalCompare, underWay, type FacilityItem, type MapModel, type Shown, type VehicleItem } from "./model";
import { strings, type Fields } from "./read";

/** One line of the panel: the id to select, the state mark of a vehicle (else null) and the text. */
export interface OverviewLine {
  id: string;
  shown: Shown | null;
  text: string;
}
/** The vehicles of one fleet; `fleet` is "" for those without one. */
export interface OverviewGroup {
  fleet: string;
  /** Every vehicle of the fleet by state, whatever the filter. */
  counts: Readonly<Record<Shown, number>>;
  lines: readonly OverviewLine[];
  /** Lines that match the filter and did not fit under the cap. */
  hidden: number;
}
export interface Overview {
  vehicles: readonly OverviewGroup[];
  /**
   * The missions under way, counted by mission state. Each is a field of its vehicle (W14), whose line names its
   * pallet and goal: the panel lists no line per mission. `counts` has no prototype: a state may be named `__proto__`.
   * `requests` is one line per open transport request (W64), the ones no vehicle has taken, in natural order of id.
   * The coordinator records the ids only, so a line names the id and says that it waits.
   */
  goods: { counts: Readonly<Record<string, number>>; requests: readonly OverviewLine[] };
  traffic: string;
  facilities: readonly OverviewLine[];
}
export interface OverviewOptions {
  /** A case-insensitive substring of the vehicle's text. */
  filter: string;
  waitingOnly: boolean;
  /** Lines per group; 200 when omitted. */
  cap?: number;
}

const CAP = 200;
const SHOWN: readonly Shown[] = ["stranded", "waiting", "moving", "working", "idle", "charging", "resting", "unknown"];

const quantities = (load: Readonly<Record<string, number>>): string =>
  Object.entries(load)
    .map(([sku, n]) => `${n} ${sku}`)
    .join(", ");

/** What a vehicle carries: its pallet, else (a 0.18.0 recording) its load, else nothing. */
const carried = (v: VehicleItem): string =>
  v.pallet !== null ? `loaded ${v.pallet}` : v.loaded ? `loaded, ${quantities(v.load)}` : "empty";

/** The text of a vehicle, from the model's own `doing` and `goal` so that the map and the panel agree. */
function vehicleText(v: VehicleItem): string {
  return `${v.label} · ${carried(v)}${v.goal !== null ? ` → ${v.goal}` : ""} · ${v.doing}`;
}

/** Stranded first, then waiting by longest wait, then the rest by id. */
function rank(v: VehicleItem): number {
  return v.shown === "stranded" ? 0 : v.shown === "waiting" ? 1 : 2;
}
/** A wait whose start is not recorded counts as the shortest. */
function byAttention(a: VehicleItem, b: VehicleItem): number {
  const ranks = rank(a) - rank(b);
  if (ranks !== 0) return ranks;
  const x = a.wait?.since ?? Infinity,
    y = b.wait?.since ?? Infinity;
  if (a.shown === "waiting" && x !== y) return x < y ? -1 : 1;
  return naturalCompare(a.id, b.id);
}

function trafficText(model: MapModel): string {
  const t = model.traffic;
  const parts = [`${t.waiting} waiting`, `longest ${t.longestWait} s`];
  if (t.waits !== null) parts.push(`waits ${t.waits}`);
  if (t.stuckWaits !== null) parts.push(`stuck ${t.stuckWaits}`);
  if (t.deadlocks !== null) parts.push(`deadlocks ${t.deadlocks}`);
  return parts.join(" · ");
}

/**
 * The line of a facility. A rack and a staging area give their occupancy, a dock its truck, a stand its pallet and a
 * production line what it does; a part that is 0 is left out. Any other kind gives its label, its count and its stock,
 * and a parking area or a charging station the places reserved in it and a station its queued requests.
 */
function facilityText(model: MapModel, f: FacilityItem, state: Readonly<Record<string, Fields>>): string {
  const fill = f.fill,
    shape = f.shape;
  if ((f.kind === "rack" || f.kind === "staging_area") && fill)
    return [
      f.label,
      `${fill.occupied} / ${fill.capacity} occupied${fill.reserved ? ` · ${fill.reserved} reserved` : ""}${fill.leaving ? ` · ${fill.leaving} leaving` : ""}`,
    ].join(" · ");
  if (shape?.kind === "dock") {
    const truck = shape.truck;
    if (!truck) return `${f.label} · no truck`;
    const loaded = truck.fill ? ` ${truck.fill.occupied} / ${truck.capacity} loaded` : "";
    return `${f.label} · ${truck.label}${loaded}${truck.inside !== null ? ` · ${nameOf(model, truck.inside)} inside` : ""}`;
  }
  if (f.kind === "stand" && fill) {
    const held = standHolds(state, f.id);
    return `${f.label} · ${held ? palletText(held) : fill.occupied ? "occupied" : "free"}${fill.reserved ? ` · ${fill.reserved} reserved` : ""}`;
  }
  if (shape?.kind === "production_line") {
    const words = statusWords(shape.state);
    const lead = `${f.label}${words !== "" ? ` · ${words}` : ""}`;
    if (shape.state === "producing") return shape.batch ? `${lead} ${shape.batch.sku} · batch ${shape.batch.id}` : lead;
    const held = shape.state === "awaiting_pickup" && shape.stand !== null ? standHolds(state, shape.stand) : null;
    return held ? `${lead} · ${palletText(held)}` : lead;
  }
  const stock = Object.entries(f.stock ?? {}).sort(([a], [b]) => naturalCompare(a, b));
  // a parking area's or station's count holds its reserved places; they and a station's queue are also named apart
  const fields = f.kind === "parking_area" || f.kind === "charging_station" ? (state[f.id] ?? {}) : {};
  const reserved = strings(fields["reserved"]).length,
    queued = f.kind === "charging_station" ? strings(fields["queue"]).length : 0;
  const parts = [
    f.label,
    ...(f.count ? [f.count] : []),
    ...(stock.length ? [stock.map(([sku, n]) => `${sku} ${n}`).join(", ")] : []),
    ...(reserved ? [`${reserved} reserved`] : []),
    ...(queued ? [`${queued} queued`] : []),
  ];
  return parts.join(" · ");
}

/**
 * The panel's content as data, built from the map model. Pure: nothing here touches the DOM. The `state` of the frame
 * gives what the model does not carry: the pallet on a stand.
 */
export function overview(model: MapModel, options: OverviewOptions, state: Readonly<Record<string, Fields>> = {}): Overview {
  const cap = options.cap ?? CAP;
  const filter = options.filter.toLowerCase();
  const fleets = new Map<string, VehicleItem[]>();
  for (const v of model.vehicles) {
    const key = v.fleet ?? "";
    (fleets.get(key) ?? fleets.set(key, []).get(key)!).push(v);
  }
  const names = [...fleets.keys()].sort((a, b) => (a === "" ? 1 : b === "" ? -1 : naturalCompare(a, b)));
  const vehicles = names.map((fleet): OverviewGroup => {
    const members = fleets.get(fleet)!;
    const counts = Object.fromEntries(SHOWN.map((s) => [s, 0])) as Record<Shown, number>;
    for (const v of members) counts[v.shown]++;
    const matching = members
      .filter((v) => !options.waitingOnly || v.shown === "waiting")
      .sort(byAttention)
      .map((v): OverviewLine => ({ id: v.id, shown: v.shown, text: vehicleText(v) }))
      .filter((line) => line.text.toLowerCase().includes(filter));
    return { fleet, counts, lines: matching.slice(0, cap), hidden: Math.max(0, matching.length - cap) };
  });
  const states: Record<string, number> = Object.create(null);
  for (const v of model.vehicles) if (underWay(v.mission)) states[v.mission.state] = (states[v.mission.state] ?? 0) + 1;
  const facilities = [...model.facilities]
    .sort((a, b) => naturalCompare(a.id, b.id))
    .map((f): OverviewLine => ({ id: f.id, shown: null, text: facilityText(model, f, state) }));
  return {
    vehicles,
    goods: { counts: states, requests: model.requests.map((id): OverviewLine => ({ id, shown: null, text: `${id} · waiting for a vehicle` })) },
    traffic: trafficText(model),
    facilities,
  };
}
