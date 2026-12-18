import { readFileSync } from "node:fs";
import type { PreparedFrame } from "@simulatte/playback";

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
