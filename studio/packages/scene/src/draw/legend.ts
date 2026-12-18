import type { Graphics } from "pixi.js";
import type { Point } from "../project";
import type { Detail, Fill, FacilityItem, MapModel, MapNode, RackShape, Shown, Strip, VehicleItem } from "../map/model";
import { drawFloor } from "./floor";
import { drawSmall, type FacilityBox } from "./facility";
import { drawOutlinedFill, drawOutlinedFrame, drawYardMark } from "./holders";
import { PALETTE } from "./palette";
import { drawHeld, drawWaitLine } from "./traffic";
import { TRAIL_ALPHA, drawTrail } from "./trail";
import { drawVehicle } from "./vehicle";
import { SYMBOL_PX } from "../map/model";

// The map's legend: what each mark means, with a swatch that the map's own drawing functions draw (through
// `CanvasPen` in the legend's view), so that a swatch cannot drift from the map. The words follow the Studio map guide
// (`docs/guides/studio-map.md`). A swatch is drawn in metres, its origin at its centre and y up, as the map is.

/** A text written on a swatch, in metres from its centre. */
export interface SwatchLabel extends Point {
  text: string;
  align: "left" | "right" | "center";
}
export interface Swatch {
  /** Pixels. */
  width: number;
  height: number;
  /** Pixels per metre. */
  scale: number;
  draw(g: Graphics, scale: number): void;
  labels?: readonly SwatchLabel[];
  /** Drawn above its text, across the legend, rather than beside it. */
  wide?: boolean;
}
export interface LegendEntry {
  id: string;
  title: string;
  text: string;
  swatch: Swatch;
}
export interface LegendSection {
  title: string;
  entries: readonly LegendEntry[];
}

/** Pixels of a swatch beside its text. */
export const SWATCH_PX = { width: 88, height: 40 } as const;

const fill = (slots: readonly number[]): Fill => {
  const states = Uint8Array.from(slots);
  const count = (...wanted: number[]) => states.filter((s) => wanted.includes(s)).length;
  return { capacity: states.length, occupied: count(1, 3), reserved: count(2), leaving: count(3), slots: states, skus: {} };
};

/** A vehicle of the legend, heading east unless told, at symbol level unless it has a size. */
function vehicle(id: string, shown: Shown, at: Point, more: Partial<VehicleItem> = {}): VehicleItem {
  return {
    id,
    label: id,
    short: id,
    x: at.x,
    y: at.y,
    heading: 0,
    length: 1.2,
    width: 0.8,
    size: null,
    headingKnown: true,
    shown,
    state: "",
    load: {},
    pallet: null,
    mission: null,
    loaded: false,
    fleet: null,
    fleetIndex: null,
    node: null,
    arc: null,
    wait: null,
    waited: null,
    route: null,
    goal: null,
    holds: [],
    speed: null,
    battery: null,
    batteryCapacity: null,
    offset: { x: 0, y: 0 },
    drawn: { x: at.x, y: at.y, heading: more.heading ?? 0 },
    doing: "",
    line: "",
    ...more,
  };
}

/** A facility of the legend at the origin, with no nodes unless told. */
function facility(kind: FacilityItem["kind"], width: number, depth: number, more: Partial<FacilityItem> = {}): FacilityItem {
  return {
    id: `legend-${kind}`,
    kind,
    label: "",
    x: 0,
    y: 0,
    width,
    depth,
    rotation: 0,
    nodes: [],
    count: "",
    late: false,
    fill: null,
    shape: null,
    stock: null,
    offset: { x: 0, y: 0 },
    ...more,
  };
}

/** A swatch beside its text, at `scale` pixels per metre (vehicles and stands at symbol level do not depend on it). */
const small = (scale: number, draw: Swatch["draw"]): Swatch => ({ ...SWATCH_PX, scale, draw });

/** One vehicle in a state, at symbol level. */
const stateSwatch = (shown: Shown, more: Partial<VehicleItem> = {}): Swatch =>
  small(10, (g, scale) => drawVehicle(g, vehicle("v", shown, { x: 0, y: 0 }, more), scale, "symbol"));

/** A stand's square, as the map draws a stand at symbol level, holding a pallet or reserved for one. */
const standSwatch = (slot: 1 | 2): Swatch =>
  small(10, (g, scale) => {
    const half = SYMBOL_PX.stand / 2 / scale;
    const box: FacilityBox = { x: 0, y: 0, hw: half, hh: half, rotation: 0, mark: { x: 0, y: 0 }, markSize: 0, holds: false };
    drawSmall(g, facility("stand", 1, 1, { fill: fill([slot]) }), box, new Map(), scale, "symbol");
  });

/** A lane of the floor, two-way unless told, at symbol level; `held` tints it and its first node. */
function laneSwatch(oneWay: boolean, held: boolean): Swatch {
  return small(10, (g, scale) => {
    const strip: Strip = { id: "s", a: { x: -3, y: 0 }, b: { x: 3, y: 0 }, width: 1.4, oneWay, passing: false, held };
    const detail: Detail = "symbol";
    drawFloor(g, [strip], scale, detail);
    if (!held) return;
    const nodes: MapNode[] = [
      { id: "a", ...strip.a, held: true },
      { id: "b", ...strip.b, held: false },
    ];
    drawHeld(g, { strips: [strip], nodes, laneWidth: strip.width } as unknown as MapModel, scale, detail, new Set());
  });
}

/** A waiting vehicle, its wait line, and the vehicle it waits for. */
const waitSwatch = (): Swatch =>
  small(10, (g, scale) => {
    const waiting = vehicle("w", "waiting", { x: -2.6, y: 0 }),
      blocker = vehicle("b", "moving", { x: 2.6, y: 0 });
    const model = { vehicles: [waiting, blocker] } as unknown as MapModel;
    drawWaitLine(g, { agv: "w", blocker: "b", from: waiting, to: blocker }, model, scale, "symbol");
    drawVehicle(g, waiting, scale, "symbol");
    drawVehicle(g, blocker, scale, "symbol");
  });

/** One vehicle of each fleet colour, in fleet order, heading north. */
const fleetSwatch = (): Swatch =>
  small(10, (g, scale) =>
    PALETTE.fleets.forEach((_, i) =>
      drawVehicle(
        g,
        vehicle(`f${i}`, "moving", { x: (i - (PALETTE.fleets.length - 1) / 2) * 1.4, y: 0 }, { heading: Math.PI / 2, fleetIndex: i }),
        scale,
        "symbol",
      ),
    ),
  );

/** The bed of a truck at a dock, in metres: a semitrailer's, as the plant's docks are. */
const BED = { length: 13.6, width: 2.4 } as const;
/** A dock with its node at its open end (west), and a truck at it `loaded` full, or none. */
function dockSwatch(truck: boolean, loaded = 0): Swatch {
  return small(6, (g, scale) => {
    const node: MapNode = { id: "legend-dock-node", x: -BED.length / 2 - 1, y: 0, held: false };
    const capacity = 6,
      occupied = Math.round(loaded * capacity);
    const item = facility("dock", BED.length, BED.width, {
      nodes: [node.id],
      shape: {
        kind: "dock",
        length: BED.length,
        width: BED.width,
        truck: truck
          ? {
              id: "legend-truck",
              label: "",
              capacity,
              inside: null,
              fill: fill(Array.from({ length: capacity }, (_, i) => (i < occupied ? 1 : 0))),
              progress: null,
            }
          : null,
      },
    });
    const nodes = new Map([[node.id, node]]);
    drawOutlinedFrame(g, item, scale, "true", nodes);
    drawOutlinedFill(g, item, scale, "true", nodes);
  });
}

/** The legend's rack: four verticals of two spans, both faces of one aisle, three levels; a vehicle in the aisle. */
export const LEGEND_RACK = {
  verticals: 4,
  levels: [0, 1.5, 3],
  bayWidth: 1,
  depth: 1.2,
  aisleWidth: 1.4,
  /** Slot states by index `(vertical * sides + side) * levels + level` (0 free, 1 occupied, 2 reserved). */
  slots: [1, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0, 0, 0, 1, 0],
} as const;

function rackSwatch(): Swatch {
  const { verticals, levels, bayWidth, depth, aisleWidth } = LEGEND_RACK;
  const width = verticals * bayWidth,
    half = aisleWidth / 2,
    step = depth / levels.length;
  const shape: RackShape = {
    kind: "rack",
    verticals,
    placesPerSpan: 2,
    sides: ["left", "right"],
    levels,
    bayWidth,
    depth,
    aisleWidth,
    aisle: Array.from({ length: verticals }, (_, v) => ({ x: (v + 0.5) * bayWidth - width / 2, y: 0 })),
    perVertical: Uint16Array.from({ length: verticals }, (_, v) =>
      LEGEND_RACK.slots.slice(v * 2 * levels.length, (v + 1) * 2 * levels.length).filter((s) => s === 1).length,
    ),
    serving: [],
  };
  const item = facility("rack", width, 2 * depth + aisleWidth, { shape, fill: fill(LEGEND_RACK.slots) });
  // the rows of each face, by level; the left face is the one to the left of the aisle's direction (east), north
  const rows: SwatchLabel[] = [];
  levels.forEach((_, level) => {
    const b = half + (level + 0.5) * step;
    rows.push({ text: `level ${level}`, x: width / 2 + 0.15, y: b, align: "left" });
    rows.push({ text: `level ${level}`, x: width / 2 + 0.15, y: -b, align: "left" });
  });
  return {
    width: 248,
    height: 124,
    scale: 30,
    wide: true,
    draw: (g, scale) => {
      drawOutlinedFrame(g, item, scale, "true");
      drawOutlinedFill(g, item, scale, "true");
      drawVehicle(g, vehicle("legend-rack-vehicle", "moving", { x: 0.5 - width / 2 + 1, y: 0 }), scale, "true");
    },
    labels: [
      ...rows,
      { text: "aisle", x: width / 2 + 0.15, y: 0, align: "left" },
      { text: "left face", x: -width / 2 - 0.15, y: half + depth / 2, align: "right" },
      { text: "right face", x: -width / 2 - 0.15, y: -half - depth / 2, align: "right" },
    ],
  };
}

const yardSwatch = (): Swatch => small(10, (g, scale) => drawYardMark(g, { x: 0, y: 0 }, scale));

const trailSwatch = (): Swatch => small(10, (g, scale) => drawTrail(g, { x: -3.5, y: 0 }, { x: 3.5, y: 0 }, scale, TRAIL_ALPHA));

/** The trail, the one mark a recording without a map has. */
const TRAIL: LegendEntry = {
  id: "trail",
  title: "Dashed trail",
  text: "a job's move from one piece of equipment to the next, drawn as a fading decoration; it is not a recorded path.",
  swatch: trailSwatch(),
};

/**
 * The sections of the legend: for a recording with a map, the warehouse first (the rack's rule), then its
 * vehicles, pallets and traffic, then the trail; without a map, the trail alone.
 */
export function legendSections(map: boolean): LegendSection[] {
  if (!map) return [{ title: "Scene", entries: [TRAIL] }];
  return [
    {
      title: "Warehouse",
      entries: [
        {
          id: "rack",
          title: "Rack",
          text: "one rack is the two faces of one aisle: a band on each side of it. Seen from above, a band's rows are the rack's levels side by side, level 0 (the floor) by the aisle and the higher levels further out. At true size each slot is drawn: filled when it holds a pallet, outlined when reserved. Zoomed out, neighbouring verticals are merged and each group fills from the back edge toward the aisle with its share of pallets over all its levels and both faces, so the two bands of a group show the same fill.",
          swatch: rackSwatch(),
        },
        {
          id: "truck",
          title: "Truck at a dock",
          text: "violet, its cab at the dock's closed end; the trailer fills with brown from the cab as pallets are loaded. In a plant the trailer fills by the order the truck serves, the pallets loaded over those the order requires, so a truck about to leave looks full, and the dock's count names that order and its progress; otherwise by the pallets in its bed over its capacity, and the count names the truck and those pallets. An amber count at a dock names an order past its deadline, and one at a staging area marks that it holds such an order.",
          swatch: dockSwatch(true, 2 / 3),
        },
        { id: "dock", title: "Empty dock", text: "its bracket alone, open toward its node.", swatch: dockSwatch(false) },
        {
          id: "yard",
          title: "yard · N trucks",
          text: "in a plant, beyond the closed ends of the docks: the trucks waiting in the yard for a dock, then `· K late` for those whose order is past its deadline: the text and its truck are then amber. At true size this truck, in outline, stands beside it.",
          swatch: yardSwatch(),
        },
      ],
    },
    {
      title: "Vehicles",
      entries: [
        { id: "moving", title: "Moving", text: "blue; also when at rest on its travel: stopped on its way, waiting for service or waiting to charge.", swatch: stateSwatch("moving") },
        { id: "working", title: "Working", text: "blue, a square at the nose: in service at a holder.", swatch: stateSwatch("working") },
        { id: "waiting", title: "Waiting for traffic", text: "amber, pause bars and a dashed ring.", swatch: stateSwatch("waiting") },
        { id: "idle", title: "Idle", text: "grey.", swatch: stateSwatch("idle") },
        { id: "charging", title: "Charging", text: "green, a bolt.", swatch: stateSwatch("charging") },
        {
          id: "stranded",
          title: "Stranded",
          text: "red, a cross (recordings made by an older version).",
          swatch: stateSwatch("stranded"),
        },
        { id: "loaded", title: "Carrying a pallet", text: "a brown square on its deck.", swatch: stateSwatch("idle", { loaded: true }) },
        {
          id: "fleets",
          title: "Fleet stripe",
          text: "a stripe at the tail in the colour of its fleet, these colours in the order of the fleets' ids; the colours repeat after six fleets; no stripe when the recording has one fleet.",
          swatch: fleetSwatch(),
        },
      ],
    },
    {
      title: "Pallets",
      entries: [
        {
          id: "pallet",
          title: "Pallet",
          text: "brown, and nothing else is: a filled cell, slot or stand holds one, and a vehicle carries one on its deck. Every SKU has this colour; the Overview and the click detail name the SKU. A pallet that is leaving keeps its fill until it is picked up.",
          swatch: standSwatch(1),
        },
        {
          id: "reserved",
          title: "Reservation",
          text: "a cell, slot or stand outlined in brown and not filled: a mission will bring a pallet to it.",
          swatch: standSwatch(2),
        },
      ],
    },
    {
      title: "Traffic",
      entries: [
        {
          id: "lane",
          title: "Lane",
          text: "a strip along the arcs of the network, with chevrons when it is one-way. Its width is nominal: the widest vehicle with a margin, not a clearance.",
          swatch: laneSwatch(true, false),
        },
        {
          id: "held",
          title: "Held floor",
          text: "tinted blue: a node, segment or zone that a vehicle holds under ReservationController; a stronger blue for the selected vehicle.",
          swatch: laneSwatch(false, true),
        },
        {
          id: "wait",
          title: "Wait line",
          text: "dashed amber, from a waiting vehicle to the first of its blockers known when the wait began; a cycle of them is a deadlock.",
          swatch: waitSwatch(),
        },
      ],
    },
    { title: "Scene", entries: [TRAIL] },
  ];
}
