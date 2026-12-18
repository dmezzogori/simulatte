import type { Point } from "../project";
import {
  detailAt,
  holderOf,
  positionPoint,
  routeIndex,
  underWay,
  type FacilityItem,
  type MapModel,
  type VehicleItem,
  type WaitLine,
} from "./model";

/** What a selection highlights on the map. */
export interface Overlay {
  /** Ids of the nodes, segments and zones the selected vehicle holds. */
  holds: readonly string[];
  /** The route still to travel, from the vehicle's position along the strips to its destination. */
  route: readonly Point[];
  waitLine: WaitLine | null;
  /** The origin-to-destination line of the selected vehicle's mission. */
  flow: readonly [Point, Point] | null;
  /** Ids of the other items to highlight: the vehicles bound for a facility, or with a mission from or to it. */
  related: readonly string[];
}

const NONE: Overlay = { holds: [], route: [], waitLine: null, flow: null, related: [] };

/**
 * The part of the vehicle's route still ahead, from its position on the route (`routeIndex`): a
 * vehicle on a node continues after it; a moving one from the node it is heading to, preceded by its position.
 * A vehicle that is not on its route has none. Nodes the layout does not know are skipped.
 */
function routeAhead(model: MapModel, vehicle: VehicleItem): Point[] {
  const nodes = vehicle.route?.nodes ?? [];
  const from = routeIndex(vehicle);
  if (from < 0) return [];
  const at = new Map(model.nodes.map((n) => [n.id, { x: n.x, y: n.y }]));
  const ahead = nodes.slice(vehicle.arc ? from : from + 1).flatMap((id) => at.get(id) ?? []);
  return ahead.length ? [{ x: vehicle.drawn.x, y: vehicle.drawn.y }, ...ahead] : [];
}

/**
 * The flow of a vehicle's mission: from `positionPoint` of its origin to that of its destination, each falling
 * back to the centre of its holder; null without a mission under way or when an end is on neither.
 */
export function missionFlow(model: MapModel, vehicle: VehicleItem): readonly [Point, Point] | null {
  const mission = vehicle.mission;
  if (!underWay(mission)) return null;
  const at = (position: string): Point | null => {
    const point = positionPoint(model, position);
    if (point) return point;
    const holder = model.facilities.find((f) => f.id === holderOf(position));
    return holder ? { x: holder.x, y: holder.y } : null;
  };
  const from = at(mission.origin),
    to = at(mission.destination);
  return from && to ? [from, to] : null;
}

/** The node and segment ids a list of holds covers: a zone id stands for its members, any other id for itself. */
export function expandHolds(model: MapModel, ids: readonly string[]): Set<string> {
  const covered = new Set<string>();
  for (const id of ids)
    for (const member of Object.hasOwn(model.zones, id) ? model.zones[id]! : [id]) covered.add(member);
  return covered;
}

/**
 * The facility an id is part of: the dock of a truck, the production line of its stand. Null for any other id.
 */
export function ownerOf(model: MapModel, id: string): FacilityItem | null {
  const dock = model.facilities.find((f) => f.shape?.kind === "dock" && f.shape.truck?.id === id);
  if (dock) return dock;
  const part = model.parts.find((p) => p.id === id);
  return (part && model.facilities.find((f) => f.id === part.of)) ?? null;
}

/**
 * Where `scene.focus` centres on a map: a vehicle or a facility on its position, a truck on its dock's and a line's
 * stand on the line's. Null for any other id. With the `scale` at symbol level, the item's fan-out offset (pixels, y
 * down) is added, so that the symbol drawn is centred; at true size a vehicle is centred where it is drawn.
 */
export function focusPoint(model: MapModel, id: string, scale?: number): Point | null {
  const vehicle = model.vehicles.find((v) => v.id === id),
    item = vehicle ?? model.facilities.find((f) => f.id === id) ?? ownerOf(model, id);
  if (!item) return null;
  if (scale === undefined) return { x: item.x, y: item.y };
  if (detailAt(model, scale) === "symbol") return { x: item.x + item.offset.x / scale, y: item.y - item.offset.y / scale };
  return vehicle ? { x: vehicle.drawn.x, y: vehicle.drawn.y } : { x: item.x, y: item.y };
}

/**
 * What the map tints in the stronger colour for a selection: what the selected vehicle holds; with no overlay, the
 * selected segment or node itself, or the members of the selected zone (both selectable from a detail's refs).
 */
export function strongHolds(model: MapModel, id: string | null, overlay: Overlay | null): Set<string> {
  if (overlay) return expandHolds(model, overlay.holds);
  if (
    id !== null &&
    (Object.hasOwn(model.zones, id) || model.strips.some((s) => s.id === id) || model.nodes.some((n) => n.id === id))
  )
    return expandHolds(model, [id]);
  return new Set();
}

/** The highlights of a selection; null for no selection, an unknown id or a kind the map does not select. */
export function overlayFor(model: MapModel, id: string | null): Overlay | null {
  if (id === null) return null;
  const vehicle = model.vehicles.find((v) => v.id === id);
  if (vehicle)
    return {
      ...NONE,
      holds: vehicle.holds,
      route: routeAhead(model, vehicle),
      waitLine: model.waitLines.find((line) => line.agv === id) ?? null,
      flow: missionFlow(model, vehicle),
    };
  const facility = model.facilities.find((f) => f.id === id);
  if (facility) return { ...NONE, related: related(model, facility.nodes, holdersOf(facility)) };
  // a truck and the stand of a production line are selected as themselves; the missions are those of their positions
  const owner = ownerOf(model, id);
  if (owner) return { ...NONE, related: related(model, owner.nodes, new Set([id])) };
  return null;
}

/** The holders whose positions a facility's missions may name: itself, its truck and the stand of a line (its parts). */
function holdersOf(facility: FacilityItem): ReadonlySet<string> {
  const ids = new Set([facility.id]);
  if (facility.shape?.kind === "dock" && facility.shape.truck) ids.add(facility.shape.truck.id);
  if (facility.shape?.kind === "production_line" && facility.shape.stand !== null) ids.add(facility.shape.stand);
  return ids;
}

/**
 * The vehicles bound for one of `nodes` (their route's destination) and those whose mission, still under way, starts or
 * ends at a position of one of `holders`, in the model's order.
 */
function related(model: MapModel, nodes: readonly string[], holders: ReadonlySet<string>): string[] {
  return model.vehicles
    .filter(
      (v) =>
        (v.route && nodes.includes(v.route.destination)) ||
        (underWay(v.mission) && (holders.has(holderOf(v.mission.origin)) || holders.has(holderOf(v.mission.destination)))),
    )
    .map((v) => v.id);
}
