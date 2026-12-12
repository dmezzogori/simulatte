// Usage: node harness/render.mjs <out-dir>
// Builds the harness, serves it, and writes one PNG per shot (device scale 2) plus mockup.png into <out-dir>.
// <out-dir> must be outside studio/: nothing untracked may remain there.
import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { createReadStream } from "node:fs";
import { mkdir, readFile, stat } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
const studio = resolve(here, "..");
const outArg = process.argv[2];
if (!outArg) {
  console.error("usage: node harness/render.mjs <out-dir>");
  process.exit(2);
}
const out = resolve(outArg);
const inside = relative(studio, out);
if (inside === "" || (!inside.startsWith("..") && !inside.startsWith("/"))) {
  console.error(`refusing to write renders under studio/: ${out}`);
  process.exit(2);
}
await mkdir(out, { recursive: true });

/**
 * Shots: name, fixture, scale in px per metre (absent: fit), centre in metres (absent: the fit's), selection, and the
 * Overview panel (`panel: 1`), the click detail of an id (`detail`) or the map's legend (`legend`, panel or beside)
 * beside the canvas, in a page `width` pixels wide and `height` high (500 by default).
 */
const SHOTS = [
  { name: "corridor-symbol", frame: "corridor-wait", scale: 8 },
  { name: "corridor-true", frame: "corridor-wait", scale: 30, x: 46, y: 2 },
  { name: "corridor-select-agv", frame: "corridor-wait", scale: 8, select: "AGV-1" },
  { name: "corridor-select-buffer", frame: "corridor-wait", scale: 8, select: "East-In" },
  { name: "corridor-select-facility", frame: "corridor-wait", scale: 8, select: "East" },
  { name: "idle-symbol", frame: "corridor-idle", scale: 8 },
  { name: "advanced-symbol", frame: "advanced-charging" },
  { name: "advanced-true", frame: "advanced-charging", scale: 30, x: 80, y: 15 },
  // the two other intralogistics examples, recorded with every vehicle moving (acceptance 1 of the spec)
  { name: "simple-fit", frame: "simple-moving" },
  { name: "intermediate-fit", frame: "intermediate-moving" },
  { name: "two-fleets", frame: "two-fleets", scale: 8 },
  { name: "bare", frame: "bare-layout" },
  { name: "sprites-symbol", frame: "sprites", scale: 8 },
  // the sprite row is about 80 m long, 2400 px at true size: two shots of 40 m each
  { name: "sprites-true-west", frame: "sprites", scale: 30, x: 18.5 },
  { name: "sprites-true-east", frame: "sprites", scale: 30, x: 60 },
  // the warehouse kinds (plan 5): the hand-built row of racks, a staging area, docks, stands, a buffer and lines
  { name: "warehouse-symbol", frame: "warehouse-sprites", scale: 8, x: 29, y: -2 },
  { name: "warehouse-true-rack", frame: "warehouse-sprites", scale: 30, x: 4, y: 0 },
  { name: "warehouse-true-dock", frame: "warehouse-sprites", scale: 30, x: 28, y: -6 },
  { name: "warehouse-select-vehicle", frame: "warehouse-sprites", scale: 8, select: "A10" },
  // the components example at 1340 s, whole and at the rack (the rack's placement is (-4, 6.125))
  { name: "components-fit", frame: "components" },
  { name: "components-true", frame: "components", scale: 30, x: -4, y: 6.125 },
  // the reference plant at 1912 s, whole and at the rack (the rack's placement is (7.95, 2.8))
  { name: "plant-fit", frame: "plant" },
  { name: "plant-true", frame: "plant", scale: 30, x: 7.95, y: 2.8 },
  // the plant at 2480 s with two trucks in the yard and two orders late (W100): whole, at the dock's closed end, with
  // the Overview panel and with the dock's detail
  { name: "plant-yard-fit", frame: "plant-yard" },
  { name: "plant-yard-true", frame: "plant-yard", scale: 30, x: 44, y: 2.8 },
  { name: "plant-yard-panel", frame: "plant-yard", panel: 1, width: 1640 },
  { name: "plant-yard-dock-detail", frame: "plant-yard", detail: "dock-D0", width: 1640 },
  // the map's legend (D1): beside the fitted plant as the viewer shows it (a panel that narrows the scene), beside the
  // plant with its yard at full height, and the click detail of the plant's rack at true size
  { name: "plant-legend-panel", frame: "plant", legend: "panel" },
  { name: "plant-legend", frame: "plant-yard", legend: "beside", width: 1560, height: 1760 },
  { name: "plant-rack-detail", frame: "plant", scale: 30, x: 7.95, y: 2.8, detail: "rack-W0", width: 1640 },
  { name: "production", frame: "production" },
  { name: "no-layout", frame: "no-layout" },
  // a frame recorded by 0.18.0: its warehouses and orders are not drawn
  { name: "frozen-0.18.0", frame: "corridor-wait-0.18.0", scale: 8 },
];

// `vite` does not resolve from studio/: run the one of the scene package, with an absolute config path.
execFileSync(
  "pnpm",
  ["--filter", "@simulatte/scene", "exec", "vite", "build", "--config", join(here, "vite.config.ts")],
  { cwd: studio, stdio: ["ignore", "inherit", "inherit"] },
);
const dist = join(studio, ".build", "harness");

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json" };
const server = createServer(async (request, response) => {
  const path = join(dist, new URL(request.url ?? "/", "http://localhost").pathname.replace(/^\/$/, "/index.html"));
  try {
    if (relative(dist, path).startsWith("..") || !(await stat(path)).isFile()) throw new Error("not found");
    response.writeHead(200, { "content-type": TYPES[extname(path)] ?? "application/octet-stream" });
    createReadStream(path).pipe(response);
  } catch {
    response.writeHead(404).end();
  }
});
await new Promise((done) => server.listen(0, "127.0.0.1", done));
const base = `http://127.0.0.1:${server.address().port}/`;

const browser = await chromium.launch({ headless: true });
let failed = false;
try {
  const context = await browser.newContext({ viewport: { width: 1200, height: 500 }, deviceScaleFactor: 2 });
  for (const shot of SHOTS) {
    const query = new URLSearchParams({ frame: shot.frame, labels: "1" });
    for (const key of ["scale", "x", "y", "select", "panel", "detail", "legend"]) if (shot[key] !== undefined) query.set(key, String(shot[key]));
    const page = await context.newPage();
    if (shot.width) await page.setViewportSize({ width: shot.width, height: shot.height ?? 500 });
    const problems = [];
    page.on("pageerror", (error) => problems.push(String(error)));
    page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
    await page.goto(`${base}?${query}`);
    try {
      await page.waitForFunction(() => document.title === "ready" || document.title === "error", null, {
        timeout: 30000,
      });
    } catch (error) {
      problems.push(String(error));
    }
    if ((await page.title()) !== "ready") problems.push(`the page did not become ready: ${await page.title()}`);
    if (problems.length) {
      failed = true;
      console.error(`${shot.name}: ${problems.join("; ")}`);
    } else {
      await page.screenshot({ path: join(out, `${shot.name}.png`) });
      console.log(join(out, `${shot.name}.png`));
    }
    await page.close();
  }
  // the agreed mockup (an HTML fragment with inline SVG) in a minimal page
  const mockup = await readFile(resolve(studio, "..", "specs", "research", "2026-11-25-studio-map-mockup.html"), "utf8");
  const page = await (await browser.newContext({ viewport: { width: 1200, height: 800 }, deviceScaleFactor: 2 })).newPage();
  await page.setContent(
    `<!doctype html><html lang="en"><meta charset="utf-8"><body style="margin:16px;font-family:sans-serif;background:#fff">${mockup}</body></html>`,
  );
  await page.screenshot({ path: join(out, "mockup.png"), fullPage: true });
  console.log(join(out, "mockup.png"));
} finally {
  await browser.close();
  server.close();
}
process.exit(failed ? 1 : 0);
