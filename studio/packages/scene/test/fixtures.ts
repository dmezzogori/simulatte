import { readFileSync } from "node:fs";
import type { PreparedFrame } from "@simulatte/playback";

/** The frame fixtures of the map, written by tests/fixtures/traces/generate_map_frames.py. */
const DIRECTORY = new URL("../../../fixtures/map/", import.meta.url);

/**
 * A frame recorded by simulatte 0.18.0, with `warehouse` and `order` entities and the 0.18.0 vehicle states: the
 * `corridor-wait` fixture of the 0.18.0 release (`git show v0.18.0:studio/fixtures/map/corridor-wait.json`), copied
 * once and never regenerated.
 */
const FROZEN = new URL("../../../fixtures/frozen/corridor-wait-0.18.0.json", import.meta.url);

/** `studio/fixtures/map/<name>.json` as the frame a viewer prepares at that cursor. */
export function loadFrame(name: string): PreparedFrame {
  return prepared(new URL(`${name}.json`, DIRECTORY));
}

/** The frozen 0.18.0 frame (`FROZEN`) as the frame a viewer prepares at that cursor. */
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
