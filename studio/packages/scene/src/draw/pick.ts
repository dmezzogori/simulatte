import type { Glyph } from "../project";
import { OUTLINED, detailAt, type FacilityItem, type MapModel, type MapNode } from "../map/model";
import { DRAWN, facilityBox, hitsFacility, outputBox } from "./facility";
import { truckBox } from "./holders";
import { NODE_PX } from "./node";
import { hitsVehicle, vehicleFrame } from "./vehicle";

/**
 * Kinds not drawn, labelled or picked on a map as glyphs (M24): a fleet, the coordinator (a plant's too, W100) and a truck are entities
 * without a position (a truck is never placed: it is drawn and picked inside its dock, by `truckBox`); `order` and `warehouse` are kinds of 0.18.0
 * recordings, which a map skips (Review Focus 3). Any other kind the map does not know keeps its plain glyph.
 */
const UNPLACEABLE = new Set(["order", "warehouse", "fleet", "coordinator", "plant_coordinator", "truck"]);

/** A glyph is drawn and picked on a map unless its kind has no placement; a registered renderer (`custom`) still wins. */
export const onMap = (glyph: Glyph, custom: (kind: string) => boolean = () => false): boolean =>
  !UNPLACEABLE.has(glyph.kind) || custom(glyph.kind);

/** The world's offset and scale on the canvas: a world point (x, y) is at (camera.x + x s, camera.y - y s). */
export interface MapCamera {
  x: number;
  y: number;
  scale: number;
}

/** A glyph is hit inside its rotated rectangle, at least 0.15 m around its centre, as the scene picks without a map. */
const hitsGlyph = (g: Glyph, point: { x: number; y: number }): boolean => {
  const dx = point.x - g.x,
    dy = point.y - g.y,
    c = Math.cos(g.rotation),
    s = Math.sin(g.rotation);
  return (
    Math.abs(dx * c + dy * s) <= Math.max(g.width / 2, 0.15) && Math.abs(-dx * s + dy * c) <= Math.max(g.depth / 2, 0.15)
  );
};

/**
 * The id of the element drawn at canvas pixel (x, y) on a map, or null. Vehicles are tested before facilities,
 * both as drawn (the symbol with its offset at symbol level, the footprint at true size); then the trucks (inside
 * their docks), the small kinds, parking areas and charging stations, and last the outlined kinds (rack, staging area,
 * dock) by their boxes (a production line also by its output square), so that what stands on or in one is hit before it; then the other glyphs,
 * the last drawn first, without nodes at symbol level and without the kinds a map does not draw (`onMap`). A node is hit
 * within its drawn radius. A kind for which `custom` is true has a registered renderer: it is tested as its glyph.
 */
export function pickMap(
  map: MapModel,
  glyphs: readonly Glyph[],
  camera: MapCamera,
  x: number,
  y: number,
  custom: (kind: string) => boolean = () => false,
): string | null {
  const { scale } = camera,
    point = { x: (x - camera.x) / scale, y: -(y - camera.y) / scale },
    detail = detailAt(map, scale);
  if (!custom("agv"))
    for (const vehicle of [...map.vehicles].reverse())
      if (hitsVehicle(vehicleFrame(vehicle, scale, detail), point)) return vehicle.id;
  const nodes = new Map<string, MapNode>(map.nodes.map((n) => [n.id, n]));
  // a facility of a kind without a sprite is picked as its glyph, and a part of another item has no glyph to pick
  const sprite = (f: FacilityItem): boolean => !custom(f.kind) && DRAWN.has(f.kind);
  const sprites = map.facilities.filter(sprite);
  for (const dock of [...sprites].reverse()) {
    const truck = dock.shape?.kind === "dock" ? dock.shape.truck : null;
    if (truck && hitsFacility(truckBox(dock), point)) return truck.id;
  }
  // the output square of a production line is part of the line
  const hitsOutput = (f: FacilityItem): boolean => {
    const square = outputBox(f, nodes, scale, detail);
    return square !== null && hitsFacility(square, point);
  };
  // the small kinds first, then parking areas and charging stations, then the outlined kinds
  const tier = (f: FacilityItem): number =>
    OUTLINED.has(f.kind) ? 2 : f.kind === "parking_area" || f.kind === "charging_station" ? 1 : 0;
  for (const level of [0, 1, 2])
    for (const facility of [...sprites].reverse())
      if (tier(facility) === level && hitsFacility(facilityBox(facility, map, nodes, scale, detail), point))
        return facility.id;
      else if (tier(facility) === level && hitsOutput(facility))
        return facility.id;
  const drawn = new Set<string>([
    ...(custom("agv") ? [] : map.vehicles.map((v) => v.id)),
    ...sprites.map((f) => f.id),
    ...map.parts.map((part) => part.id),
  ]);
  for (const glyph of [...glyphs].reverse()) {
    if (drawn.has(glyph.id) || !onMap(glyph, custom)) continue;
    if (glyph.kind === "node" && !custom("node")) {
      // drawn as a circle of NODE_PX pixels, at true-size level only
      if (detail === "true" && Math.hypot(point.x - glyph.x, point.y - glyph.y) <= NODE_PX / scale) return glyph.id;
      continue;
    }
    if (glyph.kind === "node" && detail === "symbol") continue;
    if (hitsGlyph(glyph, point)) return glyph.id;
  }
  return null;
}
