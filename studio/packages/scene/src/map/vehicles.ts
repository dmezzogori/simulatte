import { motionSpeed } from "../motion";
import type { Point } from "../project";
import {
  SYMBOL_PX,
  fanOut,
  holderOf,
  naturalCompare,
  type FacilityItem,
  type StaticStrip,
  type MissionRef,
  type Route,
  type Shown,
  type TrafficSummary,
  type VehicleItem,
  type Wait,
  type WaitLine,
} from "./model";
import { lanePlaces } from "./lanes";
import { finite, finiteTime, named, object, quantitiesOf, strings, text, type Fields } from "./read";
import { coordinatorsOf } from "./shipping";

/** Where a vehicle is on the map and the arc it is on, when it has a motion. */
export interface VehiclePlace {
  point: Point;
  arc: readonly [Point, Point] | null;
}

export interface VehicleInput {
  time: number;
  layout: Fields;
  state: Readonly<Record<string, Fields>>;
  /** The vehicles that have a position on the map. */
  places: ReadonlyMap<string, VehiclePlace>;
  fleets: readonly string[];
  facilities: readonly FacilityItem[];
  /** The strips of the floor and the width of its lanes: they decide where a vehicle is drawn at true size. */
  strips: readonly StaticStrip[];
  laneWidth: number;
}

/** A target `size` is `[length, width]`, both positive; anything else is not known. */
const sizeOf = (v: unknown): { length: number; width: number } | null =>
  Array.isArray(v) && v.length === 2 && v.every((n) => typeof n === "number" && Number.isFinite(n) && n > 0)
    ? { length: v[0] as number, width: v[1] as number }
    : null;

const parseWait = (v: unknown): Wait | null => {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return null;
  const w = object(v);
  return {
    // not the frame's time: a wait whose start is not recorded has no "since" and no duration
    since: finite(w["since"]),
    node: text(w["node"]) ?? "",
    resources: strings(w["resources"]),
    blockers: strings(w["blockers"]),
  };
};
const parseRoute = (v: unknown): Route | null => {
  const r = object(v),
    destination = text(r["destination"]);
  if (destination === null || !Array.isArray(r["nodes"])) return null;
  return { nodes: strings(r["nodes"]), destination, reason: text(r["reason"]) ?? "" };
};
/** A recorded `mission` with its five fields strings; null when one is missing or is not a string. */
const parseMission = (v: unknown): MissionRef | null => {
  const m = object(v);
  const id = text(m["id"]),
    pallet = text(m["pallet"]),
    origin = text(m["origin"]),
    destination = text(m["destination"]),
    state = text(m["state"]);
  return id === null || pallet === null || origin === null || destination === null || state === null
    ? null
    : { id, pallet, origin, destination, state };
};

/** Mission states before the pick-up, in which the vehicle heads for the origin; after it, for the destination. */
const TO_ORIGIN = new Set(["confirmed", "unloaded_travel", "picking_up"]);
const TO_DESTINATION = new Set(["loaded_travel", "dropping_off", "leaving"]);
/** What a vehicle in `SERVICE` does, by the state of its mission. */
const SERVICE: Readonly<Record<string, string>> = {
  picking_up: "picking up",
  dropping_off: "dropping off",
  leaving: "leaving",
};

/** The states shown as working: the service of the eight states, and the two of older recordings. */
const WORKING = new Set(["SERVICE", "WAITING_LOAD", "WAITING_UNLOAD"]);
/** The states shown as resting when the vehicle neither waits nor moves; `TRAVELING_*` of older recordings too. */
const RESTING = new Set(["UNLOADED_TRAVEL", "LOADED_TRAVEL", "TRAFFIC_WAIT", "OPERATIONAL_WAIT", "CHARGING_WAIT"]);

/** The shown state of a vehicle: the first of the rows below that applies. The rows are in order of priority and
 * hold the eight vehicle states; the state names of older recordings keep their rows. */
function shownOf(state: string, wait: Wait | null, moving: boolean): Shown {
  if (state === "STRANDED") return "stranded";
  if (wait) return "waiting";
  if (moving) return "moving";
  if (WORKING.has(state)) return "working";
  if (state === "IDLE") return "idle";
  if (state === "CHARGING") return "charging";
  if (RESTING.has(state) || state.startsWith("TRAVELING_")) return "resting";
  return "unknown";
}

/** Ids of the nodes, segments and zones whose holder lists contain each vehicle, in state order. */
function holdings(state: Readonly<Record<string, Fields>>): Map<string, string[]> {
  const held = new Map<string, string[]>();
  const add = (holder: string, id: string) => (held.get(holder) ?? held.set(holder, []).get(holder)!).push(id);
  for (const [id, fields] of Object.entries(state)) {
    const kind = fields["$kind"];
    const holders =
      kind === "node" || kind === "zone"
        ? strings(fields["reserved_by"])
        : kind === "segment"
          ? [...strings(fields["forward"]), ...strings(fields["backward"])]
          : [];
    for (const holder of new Set(holders)) add(holder, id);
  }
  return held;
}

/** The vehicles of a frame, in natural id order. */
export function buildVehicles(input: VehicleInput): VehicleItem[] {
  const placements = object(object(input.layout["resolved"])["placements"]);
  const targets = object(input.layout["targets"]);
  const held = holdings(input.state);
  const time = finiteTime(input.time);
  const labelOf = (id: string, fields: Fields): string =>
    named(object(object(placements[id])["visual"])["label"]) ?? named(fields["label"]) ?? id;
  // what `nameOf` gives once the model is built: a blocker is named by its label
  const names = new Map(input.facilities.map((f) => [f.id, f.label]));
  // a mission's holder is named by its label when it is a facility of the map, else by its id
  const holderName = (position: string): string => {
    const holder = holderOf(position);
    return names.get(holder) ?? holder;
  };
  for (const [id] of input.places) {
    const fields = input.state[id];
    if (fields && fields["$kind"] === "agv") names.set(id, labelOf(id, fields));
  }
  const items: Omit<VehicleItem, "offset" | "drawn">[] = [];
  for (const [id, place] of input.places) {
    const fields = input.state[id];
    if (!fields || fields["$kind"] !== "agv") continue;
    const footprint = object(object(placements[id])["footprint"]);
    const typeSize = sizeOf(object(targets[id])["size"]);
    const size = (v: unknown) => {
      const n = finite(v);
      return n !== null && n > 0 ? n : 1;
    };
    const motion = object(fields["motion"]);
    const moving = Object.keys(motion).length > 0;
    const state = text(fields["state"]) ?? "";
    const wait = parseWait(fields["wait"]);
    const waited = wait === null || wait.since === null ? null : Math.max(0, Math.floor(time - wait.since));
    const route = parseRoute(fields["route"]);
    const shown = shownOf(state, wait, moving);
    const label = names.get(id)!;
    const load = quantitiesOf(fields["load"]);
    const pallet = named(fields["pallet"]);
    const mission = parseMission(fields["mission"]);
    const fleet = text(fields["fleet"]);
    const fleetIndex = input.fleets.length > 1 && fleet !== null ? input.fleets.indexOf(fleet) : -1;
    const goal =
      mission !== null && TO_ORIGIN.has(mission.state)
        ? holderName(mission.origin)
        : mission !== null && TO_DESTINATION.has(mission.state)
          ? holderName(mission.destination)
          : route === null
            ? null
            : (input.facilities.find((f) => f.nodes.includes(route.destination))?.label ?? route.destination);
    const heading =
      place.arc && (place.arc[0].x !== place.arc[1].x || place.arc[0].y !== place.arc[1].y)
        ? Math.atan2(place.arc[1].y - place.arc[0].y, place.arc[1].x - place.arc[0].x)
        : (finite(fields["heading"]) ?? 0);
    const headingKnown =
      (place.arc !== null && (place.arc[0].x !== place.arc[1].x || place.arc[0].y !== place.arc[1].y)) ||
      finite(fields["heading"]) !== null;
    const doing =
      shown === "stranded"
        ? "stranded"
        : shown === "waiting"
          ? `waiting${waited !== null ? ` ${waited} s` : ""}${wait!.blockers.length ? ` for ${names.get(wait!.blockers[0]!) ?? wait!.blockers[0]}` : ""}`
          : shown === "charging"
            ? "charging"
            : state === "WAITING_LOAD"
              ? "loading"
              : state === "WAITING_UNLOAD"
                ? "unloading"
                : state === "SERVICE"
                  ? ((mission !== null && Object.hasOwn(SERVICE, mission.state) ? SERVICE[mission.state] : null) ??
                    "in service")
                  : shown === "moving"
                    ? "moving"
                    : state === "OPERATIONAL_WAIT"
                      ? "waiting for service"
                      : state === "CHARGING_WAIT"
                        ? "waiting to charge"
                        : shown === "resting"
                          ? "stopped"
                          : shown === "idle"
                            ? "idle"
                            : (state.toLowerCase() || "unknown");
    items.push({
      id,
      x: place.point.x,
      y: place.point.y,
      label,
      short: [...label].length <= 4 ? label : (/\d+$/.exec(id)?.[0] ?? ""),
      heading,
      length: size(footprint["width"]),
      width: size(footprint["depth"]),
      // the type's size, from the target: an explicit placement footprint may differ from it
      size: typeSize,
      headingKnown,
      shown,
      state,
      load,
      pallet,
      mission,
      loaded: pallet !== null || Object.keys(load).length > 0,
      fleet,
      fleetIndex: fleetIndex >= 0 ? fleetIndex : null,
      node: text(fields["node"]),
      arc: moving && text(motion["from"]) !== null && text(motion["to"]) !== null
        ? { from: text(motion["from"])!, to: text(motion["to"])! }
        : null,
      wait,
      waited,
      route,
      goal,
      holds: held.get(id) ?? [],
      speed: moving ? motionSpeed(fields["motion"], time) : null,
      battery: finite(fields["battery"]),
      batteryCapacity: finite(fields["battery_capacity"]),
      doing,
      line: `${label} · ${(shown === "moving" || shown === "resting") && goal !== null ? `to ${goal}` : doing}`,
    });
  }
  items.sort((a, b) => naturalCompare(a.id, b.id));
  const offsets = fanOut(items, SYMBOL_PX.vehicle);
  const places = lanePlaces(items, input.strips, input.laneWidth);
  return items.map((item) => ({ ...item, offset: offsets.get(item.id)!, drawn: places.get(item.id)! }));
}

/** A line from each waiting vehicle to its first blocker that is in the frame. */
export function buildWaitLines(vehicles: readonly VehicleItem[]): WaitLine[] {
  const at = new Map(vehicles.map((v) => [v.id, v]));
  const lines: WaitLine[] = [];
  for (const vehicle of vehicles) {
    // a stale wait (a stranded vehicle keeps its last one) draws no line
    if (vehicle.shown !== "waiting") continue;
    const blocker = vehicle.wait?.blockers.find((id) => at.has(id));
    if (blocker === undefined) continue;
    const to = at.get(blocker)!;
    lines.push({ agv: vehicle.id, blocker, from: { x: vehicle.x, y: vehicle.y }, to: { x: to.x, y: to.y } });
  }
  return lines;
}

/** Waits now, and the fleets' counters summed (null when no fleet records them). */
export function summarizeTraffic(vehicles: readonly VehicleItem[], state: Readonly<Record<string, Fields>>): TrafficSummary {
  const waiting = vehicles.filter((v) => v.shown === "waiting");
  const total = (field: string): number | null => {
    let sum: number | null = null;
    for (const fields of Object.values(state)) {
      const n = fields["$kind"] === "fleet" ? finite(fields[field]) : null;
      if (n !== null) sum = (sum ?? 0) + n;
    }
    return sum;
  };
  return {
    waiting: waiting.length,
    longestWait: waiting.reduce((m, v) => Math.max(m, v.waited ?? 0), 0),
    waits: total("waits"),
    stuckWaits: total("stuck_waits"),
    deadlocks: total("deadlocks"),
  };
}

/**
 * The open transport requests of the frame: the ids of the `requests` of every coordinator, each once, in natural
 * order. `coordinators` are the frame's coordinators (`coordinatorsOf`).
 */
export function openRequests(
  state: Readonly<Record<string, Fields>>,
  coordinators: readonly string[] = coordinatorsOf(state),
): string[] {
  const ids = new Set<string>();
  for (const coordinator of coordinators) for (const id of strings(state[coordinator]!["requests"])) ids.add(id);
  return [...ids].sort(naturalCompare);
}
