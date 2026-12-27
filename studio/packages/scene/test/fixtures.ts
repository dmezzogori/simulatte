import { readFileSync } from "node:fs";
import type { PreparedFrame } from "@simulatte/playback";
import type { FacilityItem, MapModel, VehicleItem } from "../src/map/model";
import { Projector, type Projection } from "../src/project";

/** The frame fixtures of the map, written by tests/fixtures/traces/generate_map_frames.py. */
const DIRECTORY = new URL("../../../fixtures/map/", import.meta.url);

/**
 * A frame recorded by an older version (simulatte 0.18.0), with `warehouse` and `order` entities and that version's
 * vehicle states: its `corridor-wait` fixture (`git show v0.18.0:studio/fixtures/map/corridor-wait.json`), copied
 * once and never regenerated. It pins that the map still opens such a recording.
 */
const FROZEN = new URL("../../../fixtures/frozen/corridor-wait-0.18.0.json", import.meta.url);

/** `studio/fixtures/map/<name>.json` as the frame a viewer prepares at that cursor. */
export function loadFrame(name: string): PreparedFrame {
  return prepared(new URL(`${name}.json`, DIRECTORY));
}

/** The frozen frame of an older version (`FROZEN`) as the frame a viewer prepares at that cursor. */
export function loadFrozen(): PreparedFrame {
  return prepared(FROZEN);
}

function prepared(url: URL): PreparedFrame {
  const file = JSON.parse(readFileSync(url, "utf8")) as Pick<
    PreparedFrame,
    "time" | "cursor" | "state" | "initialState" | "layout"
  >;
  return {
    time: file.time,
    cursor: file.cursor,
    mode: "continuous",
    state: file.state,
    initialState: file.initialState ?? null,
    layout: file.layout,
    catalog: {},
    kpis: {},
    diagnostics: [],
    crossedEvents: [],
    crossingsComplete: true,
  };
}

/** The frame with every arc between the two nodes of a pair marked as passing: its lanes are then two. */
export function withPassing(frame: PreparedFrame, pairs: readonly (readonly [string, string])[]): PreparedFrame {
  const layout = structuredClone(frame.layout) as unknown as { network: { graph: { arcs: { source: string; target: string; passing?: boolean }[] } } };
  for (const arc of layout.network.graph.arcs)
    if (pairs.some(([a, b]) => (arc.source === a && arc.target === b) || (arc.source === b && arc.target === a))) arc.passing = true;
  return { ...frame, layout: layout as unknown as PreparedFrame["layout"] };
}

/** The projection of a frame, or of the fixture of that name, by a projector of its own. */
export function projectionOf(from: string | PreparedFrame): Projection {
  const frame = typeof from === "string" ? loadFrame(from) : from;
  return new Projector(frame.initialState ?? frame.state).project(frame);
}

/** The map of that projection; an error when it has none. */
export function mapOf(from: string | PreparedFrame): MapModel {
  const { map } = projectionOf(from);
  if (!map) throw new Error("no map");
  return map;
}

export function facility(map: MapModel, id: string): FacilityItem {
  const found = map.facilities.find((f) => f.id === id);
  if (!found) throw new Error(`no facility ${id}`);
  return found;
}

export function vehicle(map: MapModel, id: string): VehicleItem {
  const found = map.vehicles.find((v) => v.id === id);
  if (!found) throw new Error(`no vehicle ${id}`);
  return found;
}

/** The frame with fields of one entity changed; `undefined` deletes a field. */
export function edit(frame: PreparedFrame, id: string, fields: Record<string, unknown>): PreparedFrame {
  const next = { ...frame.state[id]!, ...fields };
  for (const [key, value] of Object.entries(fields)) if (value === undefined) delete next[key];
  return { ...frame, state: { ...frame.state, [id]: next } };
}
