# Studio development

Studio's front end is a TypeScript workspace under `studio/` in the repository. This page is for contributors
who change it: how to build it, how the map is drawn, the protocol between the browser and the server, and the
checks to run before a pull request.

To use Studio, start from the [Studio quickstart](../studio/index.md). The contribution workflow is in
[Contributing](contributing.md).

## Build the workspace

Use Node.js 24 and the pnpm version that `studio/package.json` declares.

```bash
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio dev
```

`dev` serves the viewer with hot reload. Open the address it prints and choose a recording, for example
`tests/fixtures/traces/viewer/viewer.simtrace`.

`simulatte view` and `simulatte studio` serve a built copy of the front end from inside the Python package.
After a change, build it and package it:

```bash
pnpm --dir studio build
uv run python studio/scripts/package_assets.py
```

The packaged copy carries a fingerprint of every file under `studio/`. When a file there changes, the two
commands report the assets as stale until you build and package again. Wheels and source distributions include
the packaged copy, so installing Simulatte needs no Node.

## The packages

| Package | Responsibility |
| --- | --- |
| `packages/trace` | Reads a recording: the binary format, events, samples and the state at an instant |
| `packages/playback` | Prepared frames, the playback clock and which KPI values may be shown |
| `packages/scene` | The map model, drawing with Pixi, the camera and the readable detail of a selection |
| `packages/export` | Video, PNG and offline HTML export |
| `apps/viewer` | The React shell, the docked panels and the Studio forms |
| `apps/player` | The offline player embedded in an exported HTML page |

## How the map is drawn

### The model

For a recording with a transport network, the scene's `Projector` turns a frame into a `MapModel`
(`packages/scene/src/map/`). The model is a pure function of the frame: it reads recorded state and never
replays events, so a frame reached by a seek gives the same model as one reached by playing.

The Overview panel and the detail of a selection are built from the same model as the map, not from the
scene. A figure that two views show, such as the seconds of a wait or the fill of a buffer, is computed once,
in the model.

A recording without a network has no map model, and the scene draws plain glyphs. `registerRenderer` overrides
the drawing of a kind.

### Drawing

`packages/scene/src/draw/` has one drawing function for each kind, the picking, and every colour and pixel
size in `palette.ts`. One number, the zoom in pixels per metre, chooses between symbols of fixed size and true
footprints (`detailAt`), and whether node ids and the marks of two-way lanes show (`floorMarksAt`: at true size
and with a metre at least as long as a vehicle symbol).

At true size a vehicle is drawn at `VehicleItem.drawn`, which `map/lanes.ts` derives from the layout: half a lane
to the right on a two-lane strip, turned towards its next leg, or spread beside the vehicles at rest on the same
node. Everything attached to a vehicle (label, ring, wait line, route, picking, focus) goes through
`vehicleFrame` or reads `drawn`, so it follows the drawn place; the model's `x` and `y` are the recorded position.

The legend's swatches are drawn by the same functions on a 2D canvas, so a change to a sprite changes the
legend with it.

### Labels

`draw/labels.ts` places texts greedily in priority order, in pixels, with no dependency on Pixi. Facility
names, counts and node ids are placed over the whole map at the current zoom and cached, so a pan moves no
text. Vehicle labels are placed after them on every frame, and keep the side they had on the last frame while
it stays free.

### What is cached

Three caches keep the frame time flat as a model grows. Change them with care:

- **The static map.** What depends only on the layout (strips, nodes, lane width, the zoom threshold, the index
  of two-lane strips) is computed once for each layout object. A layout must therefore not be mutated in place.
- **The fill of holders.** The occupied, reserved and leaving positions of a rack, a staging area or a dock
  are recomputed only when the recorded maps they come from are new objects. This relies on the trace reader
  replacing a map on every change and never editing one.
- **The static layer.** The floor and the frames of racks, staging areas and docks are drawn into one layer
  that is redrawn only when its signature changes: the camera, the canvas size, the level of detail, whether
  the floor's marks show, or the layout.

## The protocol

`simulatte view` serves one recording over HTTP with range requests. `simulatte studio` adds a WebSocket for
commands and notifications. Both listen on `127.0.0.1` only, and a browser is admitted through a one-use link
printed by the command.

Every WebSocket message is a JSON object with `"v": 1` and a `type`.

| Direction | Types |
| --- | --- |
| Commands of a run | `state.get`, `run.start`, `run.cancel`, `params.set`, `project.rescan` |
| Command of the layout | `layout.get` |
| Commands of experiments | `experiment.define`, `experiment.start`, `experiment.cancel`, `experiment.resume`, `experiment.delete`, `comparison.get`, `series.get`, `replay.start` |
| Notifications | `state`, `run_state`, `progress`, `trace_available`, `error`, `experiment_state`, `experiment_progress`, `replay_state`, `workers_state` |

`trace_available` announces each part of the recording that a run has written, so that the browser can play the run
live. It is not sent for the replications of an experiment or for replays, which are opened when they are complete.

A command that changes the project carries the revision it was made against, and is refused when the project
has moved on. A reconnecting tab reloads the state; it never replays a command.

Large values travel over HTTP. Apart from the page's own files, Studio serves:

| Request | What it does |
| --- | --- |
| `GET /api/state` | Returns the state of the project, as `state.get` does |
| `GET /api/references/<sha256>` | Returns a value too large for a message, which carried this reference instead |
| `GET /api/prefix/<attempt>/<generation>` | Returns a recording, or the part of it that a run has written so far, with range requests |
| `PUT /api/layout/validate` | Checks the layout file in the body without saving it |
| `PUT /api/layout` | Saves the layout file in the body |

A `PUT` carries the project's revision in the header `X-Simulatte-Revision` and an id of the request in
`X-Simulatte-Command`. The server's code is in `src/simulatte/studio/`.

## Checks

Run these before a pull request that touches `studio/`:

```bash
pnpm --dir studio typecheck
pnpm --dir studio test
pnpm --dir studio build
pnpm --dir studio exec playwright install chromium firefox webkit
pnpm --dir studio test:browser
```

### Look at a change to the map

```bash
node studio/harness/render.mjs /tmp/map-renders
```

The render harness draws the frames of `studio/fixtures/map` with the scene and writes one PNG for each shot.
The output directory must be outside `studio/`. The fixtures are regenerated by
`tests/fixtures/traces/generate_map_frames.py`, and `tests/core/test_map_frame_fixtures.py` fails when they no
longer match what the examples record.

### The screenshot comparison

`studio/browser/map.spec.ts` compares fourteen harness shots with stored images, on Chromium on Linux only.
On the other browsers it checks that each shot holds the colours it must show. After an intended change to
the drawing, make the stored images again as `studio/browser/README-baselines.md` describes.

### The frame-time budget

The map must draw a frame within 16.7 ms at the 95th percentile. Two benches check it: `plant100`, a plant of
2,000 rack slots with 100 vehicles, and `fleet100`. Both take under 7 ms on an Apple M4 Pro.
`studio/bench/README.md` has the commands; run them after a change to the drawing code, in a browser with a
GPU, since a software renderer gives figures that mean nothing.

### The screenshots of the documentation

```bash
node scripts/docs/studio_screenshots.mjs
```

This script makes the screenshots of the [Studio pages](../studio/index.md) again, into `docs/assets/studio/`,
from the programs of those pages and the scripts in `examples/`. Run it after a change that the pictures
show, and look at each picture before you commit it.
