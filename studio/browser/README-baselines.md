# Baselines of map.spec.ts

`map.spec.ts` compares fourteen canvases (`corridor-symbol`, `corridor-true`, `corridor-select-agv`, `advanced-symbol`, `no-layout`, `production` and `sprites-symbol`, which pin the scene without a map and the sprites, and `warehouse-symbol`, `warehouse-true-rack`, `warehouse-select-vehicle`, `components-fit`, `plant-fit`, `plant-yard-true` and `plant-passing-true`, which draw racks, staging areas, docks, trucks, stands and lines, the last two the plant's yard and a dock's trailer at true size and two vehicles passing on a two-lane backbone; labels hidden) with stored images, but only on Chromium on Linux, and only when the image exists. The images are `studio/browser/map.spec.ts-snapshots/<shot>-chromium-linux.png`. Without the file the test checks the palette pixels and then skips the comparison with the message "baseline not generated: see studio/browser/README-baselines.md". On every other browser or platform the palette-pixel check is the whole test.

The images must be made on Linux, in the container that matches the pinned `@playwright/test` (1.64.0), so that text and antialiasing do not depend on the machine that made them. The host `node_modules` holds macOS binaries, so the build runs on a copy inside the container, which receives only what the build reads: `studio/` without `node_modules`, `.build`, `dist`, `test-results` and `playwright-report` (the host snapshots directory is not needed either), the two JSON schemas that `studio/scripts/stamp.mjs` hashes, and `tests/fixtures`. The repository is mounted read-only; only `studio/browser` is writable. Docker must be running. Put the script below in a file (here `/tmp/baselines.sh`) and run from the repository root:

```bash
cat > /tmp/baselines.sh <<'EOF'
set -euo pipefail
export COREPACK_ENABLE_DOWNLOAD_PROMPT=0
mkdir -p /work/src/simulatte/layout /work/src/simulatte/experiments /work/tests /work/studio
tar -C /src -cf - src/simulatte/layout/schema/layout-v1.schema.json src/simulatte/experiments/schema tests/fixtures | tar -C /work -xf -
tar -C /src/studio --exclude=node_modules --exclude=.build --exclude=dist --exclude=test-results \
    --exclude=playwright-report --exclude=map.spec.ts-snapshots -cf - . | tar -C /work/studio -xf -
cd /work/studio
corepack enable
pnpm install --frozen-lockfile
pnpm build
pnpm exec playwright test map.spec.ts --project chromium --update-snapshots
mkdir -p /out/map.spec.ts-snapshots
cp browser/map.spec.ts-snapshots/*-chromium-linux.png /out/map.spec.ts-snapshots/
# check: compare again without --update-snapshots; the fourteen shot tests must pass, not skip
pnpm exec playwright test map.spec.ts --project chromium --reporter=list
EOF
docker run --rm --platform linux/amd64 --ipc=host --init \
  -v "$PWD":/src:ro \
  -v "$PWD/studio/browser":/out \
  -v /tmp/baselines.sh:/baselines.sh:ro \
  mcr.microsoft.com/playwright:v1.64.0-noble bash /baselines.sh
```

`--ipc=host` and `--init` are the Playwright container recommendations (Chromium shared memory, zombie reaping). `COREPACK_ENABLE_DOWNLOAD_PROMPT=0` stops corepack from asking before it downloads pnpm.

On an arm64 host (Apple Silicon), `--platform linux/amd64` runs Chromium under qemu, and the GPU process crashes ("GPU process isn't usable"), so every browser test fails. The images committed for the first baselines were therefore made with `--platform linux/arm64` (same image tag, native Chromium with SwiftShader). CI is x86_64, so those images may differ from the CI rendering beyond the tolerance; see the residual risk below. Prefer an x86_64 Linux machine when one is available.

`pnpm` comes from corepack and the `packageManager` field of `studio/package.json`; the container needs network access for it and for `pnpm install`. The last step copies the PNGs back through the writable mount of `studio/browser`. Open the fourteen images, check that they show the corridor, the advanced layout, the scene without a map (the corridor's vehicles and nodes in the fallback grid, and the production shop), the sprites, and the warehouse kinds (the hand-built row, a rack at true size, a selected vehicle, the components example and the reference plant, `examples/plant_warehouse.py` with seed 19 recorded at 1,912 s, the plant's yard at true size, centred on dock-D0 and the yard's mark: the trailer filled by its order's progress, the outlined truck and the amber of a truck whose order is late, and the transverse plant at 797 s at true size, centred on the first backbone: two vehicles under way in opposite directions, each in the right-hand lane of its direction), without labels, then commit them by name:

```bash
git add studio/browser/map.spec.ts-snapshots/corridor-symbol-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/corridor-true-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/corridor-select-agv-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/advanced-symbol-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/no-layout-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/production-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/sprites-symbol-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/warehouse-symbol-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/warehouse-true-rack-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/warehouse-select-vehicle-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/components-fit-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/plant-fit-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/plant-yard-true-chromium-linux.png \
        studio/browser/map.spec.ts-snapshots/plant-passing-true-chromium-linux.png
```

To check them, run `pnpm test:browser` on Linux (or `pnpm exec playwright test map.spec.ts --project chromium` in the same container): the fourteen tests then compare instead of skipping.

## Residual risk

The images are made in the Playwright container, but CI runs on the `ubuntu-latest` host, with the browsers installed by `playwright install --with-deps`. The two can differ in fonts, GPU-less WebGL rasterisation (SwiftShader) and library versions, even though the Chromium build is the same. The canvases are drawn without labels to keep text out of the comparison, and the fit measures no text (it estimates the room of the yard's text), so the fitted scale does not depend on the fonts, and the tolerance is `maxDiffPixels: 300` (fewer than one vehicle symbol, so that a missing sprite fails), but the first CI run after adding the images may still fail by a small margin. In that case download the `playwright-results` artifact of the run (the `trace-ts` job uploads `studio/test-results`, with each failed shot's actual, expected and diff images, when the browser step fails), check that the difference is antialiasing only, and refresh the images from the CI run instead of from the container; do not widen the tolerance beyond what a missing sprite would change.
