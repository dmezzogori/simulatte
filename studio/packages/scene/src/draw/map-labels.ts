import type { Detail, FacilityItem, MapModel, MapNode } from "../map/model";
import { ownerOf } from "../map/overlay";
import type { Point } from "../project";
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
import { placeLabels, type Box, type Candidate, type LabelRequest, type Measure, type Obstacle } from "./labels";
import { NODE_PX } from "./node";
import { outlinedBox } from "./overlay";
import { clipLabel } from "./vehicle";

/** Pixels between a facility's name and its count when the count goes beside it. */
const BESIDE_GAP_PX = 6;
/** The font size of the map's labels. */
const SIZE = 12;
/** Pixels around the canvas within which a facility's box must come for its texts to be placed. */
const NEAR_PX = 256;

export interface MapLabelInput {
  map: MapModel;
  camera: { x: number; y: number; scale: number };
  /** The canvas, in pixels. */
  width: number;
  height: number;
  detail: Detail;
  /** The facilities drawn as sprites, in model order (natural id order), and their boxes. */
  facilities: readonly FacilityItem[];
  boxes: readonly FacilityBox[];
  nodesById: ReadonlyMap<string, MapNode>;
  selected: string | null;
  /** The facilities that carry a selection outline (the selected one, or the owner of a selected part, and the related). */
  outlined: ReadonlySet<string>;
  /** The nodes whose ids are drawn, in model order. */
  nodes: readonly MapNode[];
  measure: Measure;
}

/** A text the map draws, centred on `x` in metres, above (`anchorY` 1) or below (0) `y`. */
export interface MapText {
  key: string;
  kind: "name" | "count" | "node";
  content: string;
  x: number;
  y: number;
  anchorY: number;
  bold: boolean;
}

/** The axis-aligned screen rectangle of a rectangle in metres. */
export function screenBox(rect: Rect, camera: { x: number; y: number; scale: number }): Box {
  const c = Math.abs(Math.cos(rect.rotation)),
    s = Math.abs(Math.sin(rect.rotation));
  const ex = (rect.hw * c + rect.hh * s) * camera.scale,
    ey = (rect.hw * s + rect.hh * c) * camera.scale,
    x = camera.x + rect.x * camera.scale,
    y = camera.y - rect.y * camera.scale;
  return { left: x - ex, right: x + ex, top: y - ey, bottom: y + ey };
}

/**
 * What a facility's labels must not cover: its box (grown by the selection outline when it carries one), the bay
 * squares of a small kind and the output square of a production line, each owned by the facility.
 */
export function facilityObstacles(
  facility: FacilityItem,
  box: FacilityBox,
  input: Pick<MapLabelInput, "camera" | "detail" | "nodesById" | "outlined">,
): Obstacle[] {
  const { camera, nodesById } = input,
    scale = camera.scale;
  const drawn = input.outlined.has(facility.id) ? outlinedBox(box, scale) : box;
  const found: Obstacle[] = [{ ...screenBox(drawn, camera), owner: facility.id }];
  if (smallHalf(facility.kind)) {
    const bays = boundNodes(facility, nodesById).slice(facility.kind === "production_line" ? 1 : 0),
      half = BAY_PX / 2 / scale;
    for (const bay of bays)
      found.push({ ...screenBox({ x: bay.x, y: bay.y, hw: half, hh: half, rotation: 0 }, camera), owner: facility.id });
    const output = outputBox(facility, nodesById, scale, input.detail);
    if (output) found.push({ ...screenBox(output, camera), owner: facility.id });
  }
  return found;
}

const NAME = "\u0000name",
  COUNT = "\u0000count";

/**
 * The texts of the map that the label placer places (`labels.ts`): facility names and counts and node ids. Priority:
 * the selected node's id (always shown); the names, then the counts, of the outlined facilities, the selected one (or
 * the owner of a selected part) first, whose name is always shown; the names, then the counts, of the other
 * facilities, in model order, which is natural id order; the ids of the other nodes, in model order. Names and counts
 * avoid placed labels and the boxes of the other facilities (`facilityObstacles`); a node's id avoids placed labels
 * only, since it is drawn inside what holds the node. Vehicle labels are not placed: they move with every frame.
 */
export function mapLabels(input: MapLabelInput): MapText[] {
  const { map, camera, width, height, facilities, boxes, outlined, selected } = input,
    scale = camera.scale;
  const toScreen = (p: TextAnchor): TextAnchor => ({
    x: camera.x + p.x * scale,
    y: camera.y - p.y * scale,
    anchorY: p.anchorY,
  });
  const obstacles: Obstacle[] = [];
  const near: { facility: FacilityItem; box: FacilityBox }[] = [];
  facilities.forEach((facility, i) => {
    const box = boxes[i]!;
    const own = facilityObstacles(facility, box, input);
    obstacles.push(...own);
    const b = own[0]!;
    if (b.right >= -NEAR_PX && b.left <= width + NEAR_PX && b.bottom >= -NEAR_PX && b.top <= height + NEAR_PX)
      near.push({ facility, box });
  });
  // the selected facility, or the owner of the selected part, among the outlined
  const chosen = selected === null ? null : (facilities.find((f) => f.id === selected) ?? ownerOf(map, selected));
  const first = near.filter(({ facility }) => outlined.has(facility.id));
  first.sort((a, b) => Number(b.facility.id === chosen?.id) - Number(a.facility.id === chosen?.id));
  const rest = near.filter(({ facility }) => !outlined.has(facility.id));
  const contents = new Map<string, MapText>();
  const requests: LabelRequest[] = [];
  const request = (
    key: string,
    kind: MapText["kind"],
    content: string,
    owner: string | null,
    candidates: Candidate[],
    options: { bold?: boolean; force?: boolean; obstacles?: boolean } = {},
  ): void => {
    contents.set(key, { key, kind, content, x: 0, y: 0, anchorY: 0, bold: options.bold ?? false });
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
    toScreen({ x: node.x, y: node.y - (NODE_PX + 2) / scale, anchorY: 0 });
  const selectedNode = selected === null ? undefined : input.nodes.find((n) => n.id === selected);
  if (selectedNode)
    request(selectedNode.id, "node", clipLabel(selectedNode.id), null, [nodeAnchor(selectedNode)], {
      force: true,
      obstacles: false,
    });
  const candidatesOf = (facility: FacilityItem, box: FacilityBox) => {
    const drawn = outlined.has(facility.id) ? outlinedBox(box, scale) : box;
    return facilityLabelCandidates(
      facilityLabels(facility, drawn, map, input.nodesById, scale, input.detail),
      drawn,
      scale,
    );
  };
  for (const group of [first, rest]) {
    const anchors = group.map(({ facility, box }) => candidatesOf(facility, box));
    group.forEach(({ facility }, i) =>
      request(facility.id + NAME, "name", clipLabel(facility.label), facility.id, anchors[i]!.name.map(toScreen), {
        bold: true,
        force: facility.id === chosen?.id,
      }),
    );
    group.forEach(({ facility }, i) => {
      if (facility.count)
        request(facility.id + COUNT, "count", facility.count, facility.id, [
          ...anchors[i]!.count.map(toScreen),
          { beside: facility.id + NAME, gap: BESIDE_GAP_PX },
        ]);
    });
  }
  for (const node of input.nodes)
    if (node !== selectedNode) request(node.id, "node", clipLabel(node.id), null, [nodeAnchor(node)], { obstacles: false });
  const placed = placeLabels(requests, obstacles, { measure: input.measure, width, height });
  return placed.map((p) => {
    const world: Point = { x: (p.x - camera.x) / scale, y: (camera.y - p.y) / scale };
    return { ...contents.get(p.key)!, ...world, anchorY: p.anchorY };
  });
}
