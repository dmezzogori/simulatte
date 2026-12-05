# Bench and acceptance harness

These local tools are not shipped in the Python package. Run from the repository
root unless a command changes directory. The figures of the map workloads on the fleet layer (0.19.0) are in the
Task 17 gates of `specs/research/2026-12-02-warehouse-1-acceptance.md`, and those of `plant100` under "Bench" in
`specs/research/2026-12-02-warehouse-5-acceptance.md`; those of the 0.18.0 workloads, and the
limitations, in `specs/research/2026-11-25-studio-map-acceptance.md` (the earlier figures of the viewer are in
`specs/research/2026-10-11-sp3-acceptance.md`).

```sh
pnpm --dir studio build
pnpm --dir studio --filter @simulatte/scene exec vite build --config "$PWD/studio/bench/vite.config.ts"
uv run --all-extras python studio/bench/glyphs.py --workload fleet100
uv run --all-extras python studio/bench/glyphs.py --workload lanes1000
uv run --all-extras python studio/bench/glyphs.py --workload plant100
uv run python studio/bench/serve.py /tmp/studio-map-bench/fleet100.simtrace --port 4182
```

Serve `/tmp/studio-map-bench/plant100.simtrace` the same way to measure `plant100`.

`vite` does not resolve from the `studio/` root, so it is run through the scene package with an absolute path to
the config, whose `root` is absolute too. The bench page is built to `studio/.build/bench`, which `serve.py` serves.
The map workloads (`--workload fleet100` or `lanes1000`, written to `/tmp/studio-map-bench/`) are real fleets that
move on a network declared on the layout, built on the fleet layer: `Buffer`s, `Fleet`s and one `Coordinator` that
gives each transport request to the nearest idle vehicle. `fleet100` is 100 vehicles on a 20 x 20 `Lattice` under
`ReservationController`, carrying crates between 12 sites (a source and a sink buffer on one node each) for 300 s;
`lanes1000` is 1,000 vehicles on 50 `Lanes` with the default controller, one fleet of 20 per lane, with a source and
a sink buffer at each end of every lane, for 120 s. `plant100` is a plant on a network declared by `Explicit` under
`ReservationController` with `StandardTrafficPolicy`, for 1,800 s: four racks of 25 spans of 2 places, both sides, five
levels (2,000 slots, 60 % holding a pallet at the start), eight stands refilled 30 s after each pick-up, four staging
areas of 3 by 11 whose rows are lanes, four docks whose trucks of 33 positions arrive when the previous one has
departed full, and 100 vehicles without battery in three fleets of 40, 40 and 20 (stands to racks, racks to staging
areas, staging areas to trucks), each with a parking area and a charging station. Its dispatch slot, written in the
script, gives each idle vehicle a mission from a random pallet its fleet picks up to a random free position its fleet
may drop off at, and `NearestParking` parks the others. It prints the outcome and exits 1, naming the kind, when the
run ends with a `RunFailure`. Its default seed, 0, is the first from 0 that runs to the horizon (seeds 1 to 3 do too).
`--until` and `--seed` override the simulated time and the seed.
Since 0.19.0 the workloads have no warehouse and no fleet coordinator of 0.18.0: their recordings, and the figures
measured on them, are not those of the 0.18.0 workloads of the same names.

In another terminal:

```sh
node studio/bench/run.mjs chromium 'http://127.0.0.1:4182/?mode=performance' /tmp/studio-map-bench/results.json --shot /tmp/studio-map-bench/scene.png
```

Seek and frame figures mean something only on a GPU-backed WebGL renderer. Without a GPU, WebGL runs on SwiftShader
(software) and every frame of the scene is read back on the main thread at the next commit; that wait is then counted
in whatever runs next, usually the next seek's `prepare`, and the seeks look ten times slower than in a user's
browser. On macOS `run.mjs` launches headless Chromium with `--use-angle=metal --enable-gpu --ignore-gpu-blocklist`;
on other platforms headless Chromium keeps its defaults, which may be SwiftShader, and `--headed` runs a visible
window instead. To check a run, read `webglRenderer` in the result (for example `ANGLE (Apple, ANGLE Metal Renderer:
Apple M4 Pro, ...)`): `softwareRendered` is true when it names SwiftShader, and such a run's seek and frame figures
are not to be reported.

`--shot <png>` screenshots the scene after the measurements: a frame late in the run, fitted. The result also
reports `projectP50`/`projectP95` (the projection alone) and `restOfRenderP95` (what the scene adds to it), and splits the first seeks into `coldPrepare*` (decode and reconstruction) and `coldRender*`.
Page options: `seeks=N` (number of first seeks, default 50), `nomap=1` (the frames' layouts lose their network, so no map
model is built), `norender=1` (the seeks draw nothing), `settle=1` (time the wait past the paint after each render:
an animation frame, then a task, so that what the browser does after a render is not charged to the next seek) and
`gc=1` (a full collection after each render, needs `--js-flags=--expose-gc`). `serve.py --root <dir>` serves
another build of the page.

Use `chromium`, `firefox` or `webkit`; install Playwright browsers first. Chromium
on macOS additionally samples process RSS every 100 ms. First-seek measurements
retain caches between pseudorandom positions; repeated seeks repeat each position
immediately. Long-task observations include startup. This is an isolated renderer
workload, not a fleet throughput test.

To test exports, serve `tests/fixtures/traces/viewer/viewer.simtrace` instead.
Use `?mode=video&frames=99999&width=320&height=180` for near-cap MP4,
`?mode=video&format=png&frames=10000&width=320&height=180` for near-cap PNG,
or `?mode=html` for offline HTML. The server writes the artifact to its `--output`
path with `.bin` suffix and its result to `.json`. The runner's JSON adds browser
errors, long tasks and available RSS measurements. The default timeout is 20
minutes; override `SP3_BENCH_TIMEOUT_MS` for slower machines. Keep each output
before starting the next export, because the server reuses its configured path.

Validate media independently with FFmpeg/ffprobe and Python `zipfile.testzip()`;
open HTML from `file://` with networking disabled. `zip64.mjs` is a separate format
stress test with over 65,535 entries and a >4 GiB entry. It requires substantial
temporary disk space and is not evidence of the browser export memory budget.
Actual Safari must be tested separately from Playwright WebKit.

## SP4 committed-prefix extension

Use `?mode=live` with the same fixtures and runner. The harness appends INITIAL,
roughly 4 MiB batches ending at INDEX, and the final footer, using incremental
SHA-256. Every extension asserts that metadata/hash reads do not revisit prior
bytes, prepares the new edge, and checks shared four-chunk/128 MiB cache limits.
It then runs the same seek/frame workload. `openMs` includes all extensions;
`extensionAndEdgeMs` measures browser ingestion/preparation without network or
server scheduling. It is not end-to-end Studio commit-to-display latency.
Long-task observations include startup; RSS is sampled only by the macOS
Chromium runner and is distinct from decoded cache estimates.
