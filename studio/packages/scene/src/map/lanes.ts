import type { Point } from "../project";
import { stripId } from "./floor";
import { naturalCompare, placeKey, routeIndex, type StaticStrip, type VehicleItem } from "./model";

/** Where a vehicle is drawn at true size, and the heading it is drawn with. */
export interface Drawn extends Point {
  heading: number;
}
export type LaneVehicle = Pick<VehicleItem, "id" | "x" | "y" | "heading" | "headingKnown" | "arc" | "node" | "route">;

/** How far a heading may differ from a strip's, either way, and still be along it (radians). */
const PARALLEL = 1e-6;

/** The passing strips of a floor, by their id and by the places of their ends. */
interface Lanes {
  byId: ReadonlyMap<string, StaticStrip>;
  atEnd: ReadonlyMap<string, readonly StaticStrip[]>;
}
/** Built once for each array of strips: a floor keeps its strips while its layout holds. */
const indexes = new WeakMap<readonly StaticStrip[], Lanes>();

function lanesOf(strips: readonly StaticStrip[]): Lanes {
  let lanes = indexes.get(strips);
  if (!lanes) {
    const byId = new Map<string, StaticStrip>(),
      atEnd = new Map<string, StaticStrip[]>();
    for (const strip of strips) {
      // a strip of no length has no side
      if (!strip.passing || (strip.a.x === strip.b.x && strip.a.y === strip.b.y)) continue;
      byId.set(strip.id, strip);
      for (const end of [strip.a, strip.b]) {
        const key = placeKey(end);
        (atEnd.get(key) ?? atEnd.set(key, []).get(key)!).push(strip);
      }
    }
    indexes.set(strips, (lanes = { byId, atEnd }));
  }
  return lanes;
}

const headingOf = (from: Point, to: Point): number => Math.atan2(to.y - from.y, to.x - from.x);
/** The heading is along the strip, whichever way the strip points. */
function along(heading: number, strip: StaticStrip): boolean {
  const d = Math.abs(heading - headingOf(strip.a, strip.b)) % Math.PI;
  return Math.min(d, Math.PI - d) <= PARALLEL;
}

/**
 * The heading of the strip a vehicle at rest leaves along, from its place: the next leg of its route; else null. A node
 * that the route visits more than once does not say which visit the vehicle is at, so it has no next leg.
 */
function leavingAlong(vehicle: LaneVehicle, lanes: Lanes): number | null {
  const nodes = vehicle.route?.nodes ?? [],
    i = routeIndex(vehicle);
  if (i < 0 || i + 1 >= nodes.length || nodes.indexOf(nodes[i]!) !== nodes.lastIndexOf(nodes[i]!)) return null;
  const strip = lanes.byId.get(stripId(nodes[i]!, nodes[i + 1]!));
  if (!strip) return null;
  const here = placeKey(vehicle);
  if (placeKey(strip.a) === here) return headingOf(strip.a, strip.b);
  return placeKey(strip.b) === here ? headingOf(strip.b, strip.a) : null;
}

/** The point `across` metres to the right of a heading, from `from`: the right of `h` is `(sin h, -cos h)`. */
const rightOf = (from: Point, heading: number, across: number): Point => ({
  x: from.x + across * Math.sin(heading),
  y: from.y - across * Math.cos(heading),
});

/**
 * Where each vehicle is drawn at true size, by id: in the middle of the right-hand lane, half a lane to the right of
 * the line of nodes, seen in its direction of travel.
 *
 * A vehicle under way is shifted on the arc of a passing strip. A vehicle at rest on a node of a passing strip is
 * shifted when its heading is along the strip, and when its route leaves along the strip it is drawn turned that way
 * and shifted, as the next leg wins over the recorded heading. Vehicles at rest that are then drawn at the same place
 * are spread across the heading of the first of them, in natural id order, over the width of the two lanes. Every
 * other vehicle is drawn where it is, with its own heading.
 */
export function lanePlaces(
  vehicles: readonly LaneVehicle[],
  strips: readonly StaticStrip[],
  laneWidth: number,
): Map<string, Drawn> {
  const lanes = lanesOf(strips),
    half = laneWidth / 2,
    places = new Map<string, Drawn>(),
    resting: LaneVehicle[] = [];
  const plain = (vehicle: LaneVehicle): Drawn => ({ x: vehicle.x, y: vehicle.y, heading: vehicle.heading });
  // most layouts have no passing strip: nothing is shifted and nothing is looked up
  if (lanes.byId.size === 0) {
    for (const vehicle of vehicles) places.set(vehicle.id, plain(vehicle));
    return places;
  }
  for (const vehicle of vehicles) {
    let heading: number | null = null;
    if (vehicle.arc) {
      if (vehicle.headingKnown && lanes.byId.has(stripId(vehicle.arc.from, vehicle.arc.to))) heading = vehicle.heading;
    } else {
      const here = lanes.atEnd.get(placeKey(vehicle));
      if (here) {
        resting.push(vehicle);
        heading =
          leavingAlong(vehicle, lanes) ??
          (vehicle.headingKnown && here.some((strip) => along(vehicle.heading, strip)) ? vehicle.heading : null);
      }
    }
    places.set(vehicle.id, heading === null ? plain(vehicle) : { ...rightOf(vehicle, heading, half), heading });
  }

  const groups = new Map<string, LaneVehicle[]>();
  for (const vehicle of resting) {
    const key = placeKey(places.get(vehicle.id)!);
    (groups.get(key) ?? groups.set(key, []).get(key)!).push(vehicle);
  }
  for (const group of groups.values()) {
    if (group.length < 2) continue;
    group.sort((a, b) => naturalCompare(a.id, b.id));
    const heading = places.get(group[0]!.id)!.heading;
    group.forEach((vehicle, i) => {
      const own = places.get(vehicle.id)!;
      const across = -half + (i * laneWidth) / (group.length - 1);
      places.set(vehicle.id, { ...rightOf(vehicle, heading, across), heading: own.heading });
    });
  }
  return places;
}
