import { staticGeneration, type Detail, type FacilityItem, type MapModel, type MapNode, type VehicleItem } from "../map/model";
import { ownerOf } from "../map/overlay";
import {
  BAY_PX,
  boundNodes,
  facilityLabelCandidates,
  facilityLabels,
  outputBox,
  smallHalf,
  type FacilityBox,
  type Rect,
  type TextAnchor,
} from "./facility";
import {
  LABEL_PAD_PX,
  LabelField,
  lineHeight,
  type LabelObstacles,
  type Box,
  type Candidate,
  type LabelRequest,
  type Measure,
  type Obstacle,
} from "./labels";
import { NODE_PX } from "./node";
import { clipLabel, ringPx, vehicleFrame, vehicleText } from "./vehicle";
import { OUTLINE_REACH_PX, outlinedBox } from "./overlay";

/** Pixels between a facility's name and its count when the count goes beside it. */
const BESIDE_GAP_PX = 6;
/** The font size of the map's labels. */
const SIZE = 12;

/** The camera of the scene: a world point (x, y) is at (x0 + x s, y0 - y s) on the canvas. */
export interface LabelCamera {
  x: number;
  y: number;
  scale: number;
}

export interface MapLabelInput {
  map: MapModel;
  /** Pixels per metre. The placement depends on it and not on where the camera looks. */
  scale: number;
  detail: Detail;
  /** The facilities drawn as sprites, in model order (natural id order), and their boxes. */
  facilities: readonly FacilityItem[];
  boxes: readonly FacilityBox[];
  nodesById: ReadonlyMap<string, MapNode>;
  selected: string | null;
  /** The ids that carry a selection outline: the selected one, or the owner of a selected part, and related vehicles. */
  outlined: ReadonlySet<string>;
  /** The nodes whose ids are drawn, in model order: every node of the map, or the selected one, or none. */
  nodes: readonly MapNode[];
  measure: Measure;
}

/** A text the map draws, centred on `x` in metres, above (`anchorY` 1) or below (0) `y`, `width` by `height` pixels. */
export interface MapText {
  key: string;
  kind: "name" | "count" | "node";
  content: string;
  x: number;
  y: number;
  anchorY: number;
  bold: boolean;
  width: number;
  height: number;
}

/** The axis-aligned canvas rectangle of a rectangle in metres; with the camera at (0, 0), pixels from the origin. */
export function screenBox(rect: Rect, camera: LabelCamera): Box {
  const c = Math.abs(Math.cos(rect.rotation)),
    s = Math.abs(Math.sin(rect.rotation));
  const ex = (rect.hw * c + rect.hh * s) * camera.scale,
    ey = (rect.hw * s + rect.hh * c) * camera.scale,
    x = camera.x + rect.x * camera.scale,
    y = camera.y - rect.y * camera.scale;
  return { left: x - ex, right: x + ex, top: y - ey, bottom: y + ey };
}

/**
 * What a facility's labels must not cover, in pixels from the world's origin at `scale`: its box (grown by the
 * selection outline when it carries one), the bay squares of a small kind and the output square of a production line,
 * each owned by the facility.
 */
export function facilityObstacles(
  facility: FacilityItem,
  box: FacilityBox,
  input: Pick<MapLabelInput, "scale" | "detail" | "nodesById" | "outlined">,
): Obstacle[] {
  const { scale, nodesById } = input,
    origin = { x: 0, y: 0, scale };
  const drawn = input.outlined.has(facility.id) ? outlinedBox(box, scale) : box;
  const found: Obstacle[] = [{ ...screenBox(drawn, origin), owner: facility.id }];
  if (smallHalf(facility.kind)) {
    const bays = boundNodes(facility, nodesById).slice(facility.kind === "production_line" ? 1 : 0),
      half = BAY_PX / 2 / scale;
    for (const bay of bays)
      found.push({ ...screenBox({ x: bay.x, y: bay.y, hw: half, hh: half, rotation: 0 }, origin), owner: facility.id });
    const output = outputBox(facility, nodesById, scale, input.detail);
    if (output) found.push({ ...screenBox(output, origin), owner: facility.id });
  }
  return found;
}

/**
 * The "P" of a parking area or the bolt of a charging station, a square of the mark's height in pixels from the world's
 * origin. A vehicle's label may cover the box of the facility it stands in, but not its mark, which does not hold it.
 */
export function markObstacles(facility: FacilityItem, box: FacilityBox, scale: number): Obstacle[] {
  if (facility.kind !== "parking_area" && facility.kind !== "charging_station") return [];
  const half = box.markSize / 2;
  return [
    {
      ...screenBox({ x: box.mark.x, y: box.mark.y, hw: half, hh: half, rotation: 0 }, { x: 0, y: 0, scale }),
      owner: facility.id,
    },
  ];
}

/** The text lies at least partly on a canvas of `width` by `height` pixels. */
export function onCanvas(
  text: Pick<MapText, "x" | "y" | "anchorY" | "width" | "height">,
  camera: LabelCamera,
  width: number,
  height: number,
): boolean {
  const x = camera.x + text.x * camera.scale,
    top = camera.y - text.y * camera.scale - text.anchorY * text.height;
  return x + text.width / 2 > 0 && x - text.width / 2 < width && top + text.height > 0 && top < height;
}

const NAME = "\u0000name",
  COUNT = "\u0000count";

/**
 * The texts of the whole map that the label placer places (`labels.ts`), in pixels from the world's origin at the
 * input's scale, so that where the camera looks changes nothing. Priority: the selected node's id (always shown); the
 * name, then the count, of the selected facility, or of the dock or line that owns a selected truck or stand (the name
 * always shown); the names, then the counts, of the other facilities, in model order, which is natural id order; the
 * ids of the other nodes, in model order. Names and counts avoid placed labels and the boxes of the other facilities
 * (`facilityObstacles`); a node's id avoids placed labels only, since it is drawn inside what holds the node. Vehicle
 * labels are placed after these, on every frame, by `vehicleLabels`.
 */
export function mapLabels(input: MapLabelInput): MapText[] {
  return layoutMap(input).texts;
}

/** The texts of `mapLabels`, and the field of the facilities' obstacles and those texts that vehicle labels avoid. */
function layoutMap(input: MapLabelInput): { texts: MapText[]; field: LabelField } {
  const { map, scale, facilities, boxes, outlined, selected } = input;
  const toPixels = (p: TextAnchor): TextAnchor => ({ x: p.x * scale, y: -p.y * scale, anchorY: p.anchorY });
  const obstacles = facilities.flatMap((facility, i) => facilityObstacles(facility, boxes[i]!, input));
  const chosen = selected === null ? null : (facilities.find((f) => f.id === selected) ?? ownerOf(map, selected));
  const items = facilities.map((facility, i) => ({ facility, box: boxes[i]! }));
  const groups = [
    items.filter(({ facility }) => facility.id === chosen?.id),
    items.filter(({ facility }) => facility.id !== chosen?.id),
  ];
  const contents = new Map<string, Omit<MapText, "x" | "y" | "anchorY" | "width" | "height">>();
  const requests: LabelRequest[] = [];
  const request = (
    key: string,
    kind: MapText["kind"],
    content: string,
    owner: string | null,
    candidates: Candidate[],
    options: { bold?: boolean; force?: boolean; obstacles?: boolean } = {},
  ): void => {
    contents.set(key, { key, kind, content, bold: options.bold ?? false });
    requests.push({
      key,
      content,
      bold: options.bold ?? false,
      size: SIZE,
      owner,
      candidates,
      obstacles: options.obstacles ?? true,
      force: options.force ?? false,
    });
  };
  const nodeAnchor = (node: MapNode): TextAnchor =>
    toPixels({ x: node.x, y: node.y - (NODE_PX + 2) / scale, anchorY: 0 });
  const selectedNode = selected === null ? undefined : input.nodes.find((n) => n.id === selected);
  if (selectedNode)
    request(selectedNode.id, "node", clipLabel(selectedNode.id), null, [nodeAnchor(selectedNode)], {
      force: true,
      obstacles: false,
    });
  for (const group of groups) {
    const anchors = group.map(({ facility, box }) => {
      const drawn = outlined.has(facility.id) ? outlinedBox(box, scale) : box;
      return facilityLabelCandidates(facilityLabels(facility, drawn, map, input.nodesById, scale, input.detail), drawn, scale);
    });
    group.forEach(({ facility }, i) =>
      request(facility.id + NAME, "name", clipLabel(facility.label), facility.id, anchors[i]!.name.map(toPixels), {
        bold: true,
        force: facility.id === chosen?.id,
      }),
    );
    group.forEach(({ facility }, i) => {
      if (facility.count)
        request(facility.id + COUNT, "count", facility.count, facility.id, [
          ...anchors[i]!.count.map(toPixels),
          { beside: facility.id + NAME, gap: BESIDE_GAP_PX },
        ]);
    });
  }
  for (const node of input.nodes)
    if (node !== selectedNode) request(node.id, "node", clipLabel(node.id), null, [nodeAnchor(node)], { obstacles: false });
  const field = new LabelField(obstacles);
  const texts = field.place(requests, input.measure).map((p) => ({
    ...contents.get(p.key)!,
    x: p.x / scale,
    y: -p.y / scale,
    anchorY: p.anchorY,
    width: p.right - p.left - 2 * LABEL_PAD_PX,
    height: p.bottom - p.top,
  }));
  // the marks are added after the facility texts are placed, which they do not move: only vehicle labels avoid them
  field.add(facilities.flatMap((facility, i) => markObstacles(facility, boxes[i]!, scale)));
  return { texts, field };
}

/**
 * The placement of a map kept while nothing it depends on changes: the scale, the level of detail, the selection and
 * its outline, the static geometry (`staticGeneration`), the nodes labelled, and each facility's label, count and box.
 * A model not made by a projector (generation 0) is placed on every call.
 */
export class MapLabelCache {
  #signature: string | null = null;
  #texts: readonly MapText[] = [];
  #field = new LabelField();
  /**
   * The obstacles and texts of the last placement, which vehicle labels avoid (empty before the first), read only: a
   * field placed over it cannot change it.
   */
  get field(): LabelObstacles {
    return this.#field.view;
  }
  place(input: MapLabelInput): readonly MapText[] {
    const generation = staticGeneration(input.map);
    const signature =
      generation === 0
        ? null
        : JSON.stringify([
            generation,
            input.scale,
            input.detail,
            input.selected,
            [...input.outlined],
            input.nodes.length,
            input.facilities.map((f, i) => {
              const b = input.boxes[i]!;
              return [f.id, f.label, f.count, b.x, b.y, b.hw, b.hh, b.rotation];
            }),
          ]);
    if (signature === null || signature !== this.#signature) {
      ({ texts: this.#texts, field: this.#field } = layoutMap(input));
      this.#signature = signature;
    }
    return this.#texts;
  }
}

/** Pixels between a vehicle's reach and its label: above or beside it at true size, below or beside it as a symbol. */
const VEHICLE_GAP_PX = { true: 2, symbol: 1 } as const;

export interface VehicleLabelInput {
  /** Pixels per metre. */
  scale: number;
  detail: Detail;
  /** The vehicles whose labels are placed (those near the canvas), in model order (natural id order). */
  vehicles: readonly VehicleItem[];
  selected: string | null;
  /** The ids that carry a selection outline; a vehicle's label stands outside its outline. */
  outlined: ReadonlySet<string>;
  measure: Measure;
  /**
   * The place (`VehicleText.candidate`) each vehicle's label took on the previous frame, by vehicle id: kept while it
   * is free. Absent or empty for a still or the first frame.
   */
  held?: ReadonlyMap<string, number>;
}

/** A vehicle's label as the scene draws it: centred on `x` in metres, above (`anchorY` 1) or below (0) `y`. */
export interface VehicleText {
  key: string;
  vehicle: string;
  content: string;
  x: number;
  y: number;
  anchorY: number;
  /** The place taken: 0 its old place, 1 the other side, 2 right, 3 left. */
  candidate: number;
}

/**
 * The labels of the vehicles, placed after the map's texts (`mapLabels`) and against them, on every frame. `field` is
 * the field of the map's placement at the same scale (`MapLabelCache.field`), which this cannot change. Order: the
 * selected vehicle, then the others in the order given. A label keeps the place it held on the previous frame
 * (`held`) while that place is free, so a moving vehicle's label does not change side at every obstacle it meets;
 * else it tries its place (above the vehicle at true size, below its symbol otherwise), the other side, then right
 * and left of the vehicle on its line. A place is free when it meets no text placed before it (facility names and
 * counts, node ids, vehicle labels), no other vehicle's body, and no facility obstacle (`facilityObstacles`, and the
 * mark of a parking area or charging station, `markObstacles`) other than those that hold the vehicle's centre more
 * than a pixel inside their edges: what the vehicle stands in (a vehicle at a dock's mouth, on its edge, is outside).
 * When none is free it takes the place that meets no text (its held place first, then in order), over a footprint, a
 * mark or a body, and when every place meets a text, its held place, else its first: a vehicle's label is never hidden. The texts are in metres; they are placed in pixels from
 * the world's origin like the map's.
 */
export function vehicleLabels(input: VehicleLabelInput, field: LabelObstacles): VehicleText[] {
  const { scale, detail, outlined, measure } = input;
  const selected = input.vehicles.filter((v) => v.id === input.selected),
    ordered = [...selected, ...input.vehicles.filter((v) => v.id !== input.selected)];
  const requests: LabelRequest[] = [],
    bodies: Obstacle[] = [],
    content = new Map<string, { vehicle: string; content: string }>();
  const h = lineHeight(SIZE),
    gap = VEHICLE_GAP_PX[detail];
  for (const vehicle of ordered) {
    const frame = vehicleFrame(vehicle, scale, detail),
      reach =
        (vehicle.shown === "waiting" ? ringPx(frame, scale) : (Math.hypot(frame.length, frame.width) / 2) * scale) +
        (outlined.has(vehicle.id) ? OUTLINE_REACH_PX : 0);
    const x = frame.x * scale,
      y = -frame.y * scale;
    // the body's axis-aligned box (a waiting vehicle's ring is not an obstacle)
    const body = { x: frame.x, y: frame.y, hw: frame.length / 2, hh: frame.width / 2, rotation: frame.heading };
    bodies.push({ ...screenBox(body, { x: 0, y: 0, scale }), owner: vehicle.id });
    const text = vehicleText(vehicle, detail);
    if (!text) continue;
    const side = reach + gap + measure(text, true, SIZE) / 2 + LABEL_PAD_PX;
    const above = { x, y: y - reach - gap, anchorY: 1 },
      below = { x, y: y + reach + gap, anchorY: 0 };
    const key = `${vehicle.id}\u0000${detail === "true" ? "line" : "short"}`;
    content.set(key, { vehicle: vehicle.id, content: text });
    requests.push({
      key,
      content: text,
      bold: true,
      size: SIZE,
      owner: vehicle.id,
      inside: { x, y },
      candidates: [
        ...(detail === "true" ? [above, below] : [below, above]),
        { x: x + side, y: y - h / 2, anchorY: 0 },
        { x: x - side, y: y - h / 2, anchorY: 0 },
      ],
      obstacles: true,
      force: true,
      clearOfLabels: true,
    });
    const held = input.held?.get(vehicle.id);
    if (held !== undefined) requests.at(-1)!.prefer = held;
  }
  return new LabelField(bodies, field).place(requests, measure).map((p) => ({
    key: p.key,
    ...content.get(p.key)!,
    x: p.x / scale,
    y: -p.y / scale,
    anchorY: p.anchorY,
    candidate: p.candidate,
  }));
}
