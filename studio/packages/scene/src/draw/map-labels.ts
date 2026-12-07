import { staticGeneration, type Detail, type FacilityItem, type MapModel, type MapNode } from "../map/model";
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
import { LABEL_PAD_PX, placeLabels, type Box, type Candidate, type LabelRequest, type Measure, type Obstacle } from "./labels";
import { NODE_PX } from "./node";
import { outlinedBox } from "./overlay";
import { clipLabel } from "./vehicle";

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

/** The text lies at least partly on a canvas of `width` by `height` pixels. */
export function onCanvas(text: MapText, camera: LabelCamera, width: number, height: number): boolean {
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
 * labels are not placed: they move with every frame.
 */
export function mapLabels(input: MapLabelInput): MapText[] {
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
  return placeLabels(requests, obstacles, { measure: input.measure }).map((p) => ({
    ...contents.get(p.key)!,
    x: p.x / scale,
    y: -p.y / scale,
    anchorY: p.anchorY,
    width: p.right - p.left - 2 * LABEL_PAD_PX,
    height: p.bottom - p.top,
  }));
}

/**
 * The placement of a map kept while nothing it depends on changes: the scale, the level of detail, the selection and
 * its outline, the static geometry (`staticGeneration`), the nodes labelled, and each facility's label, count and box.
 * A model not made by a projector (generation 0) is placed on every call.
 */
export class MapLabelCache {
  #signature: string | null = null;
  #texts: readonly MapText[] = [];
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
      this.#texts = mapLabels(input);
      this.#signature = signature;
    }
    return this.#texts;
  }
}
