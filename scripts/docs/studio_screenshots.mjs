// Usage: node scripts/docs/studio_screenshots.mjs [out-dir]
//
// Makes the screenshots of the Studio section of the documentation (docs/studio/) and writes them to <out-dir>,
// by default docs/assets/studio. It records runs with the scripts in examples/, serves them with `simulatte view`
// and `simulatte studio`, and captures the pages with Playwright's Chromium. Two map frames come from the render
// harness (studio/harness/render.mjs).
//
// Before running it: `uv sync --all-extras`, `pnpm --dir studio install --frozen-lockfile`,
// `pnpm --dir studio build`, `uv run python studio/scripts/package_assets.py` and
// `pnpm --dir studio exec playwright install chromium`.
//
// What each image is made from (the pages repeat it in an HTML comment beside the image):
//   quickstart-viewer.png            the program of docs/studio/index.md (seed 17), t = 15 s
//   map-sized.png                    the complete program of docs/studio/map-sizes-and-positions.md (seed 17), t = 15 s
//   tutorial-agv.png                 the program of docs/intralogistics/tutorial/kpis-and-recording.md (seed 42),
//                                    t = 280 s
//   viewer-plant.png, map-*.png,
//   overview-panel.png, click-detail.png,
//   legend.png, export-dialog.png    examples/plant_mini.py (the environment's seed, 0), t = 2,240 s
//   studio-*.png                     the model of docs/studio/running-a-model.md in a temporary project, seed 0,
//                                    and the experiment of docs/studio/experiments.md
//   map-wait.png, map-yard.png       the harness shots corridor-true and plant-yard-fit
//
// The numbered marks of quickstart-viewer.png and map-annotated.png are placed at fixed pixels of a fixed window:
// after a change to the viewer's layout or to the examples, look at both images and move the marks.
import {execFileSync, spawn} from "node:child_process";
import {copyFile, mkdir, mkdtemp, readFile, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";

const root = resolve(fileURLToPath(new URL(".", import.meta.url)), "../..");
// Playwright is a dependency of the Studio workspace. This script is kept outside studio/ because every file there is
// part of the fingerprint of the packaged assets: an edit here would make `simulatte view` report them stale.
const {chromium} = createRequire(join(root, "studio/package.json"))("@playwright/test");
const out = resolve(process.argv[2] ?? join(root, "docs/assets/studio"));
await mkdir(out, {recursive: true});
const work = await mkdtemp(join(tmpdir(), "simulatte-docs-shots-"));
const WINDOW = {width: 1280, height: 800};
const SCALE = 1.5;

const uv = (args, cwd) => execFileSync("uv", ["run", "--project", root, ...args], {cwd, stdio: ["ignore", "pipe", "inherit"]});

/** Start a Studio command with `--no-browser` and return its process and its one-use link. */
async function serve(args, cwd) {
  const child = spawn("uv", ["run", "--project", root, "simulatte", ...args, "--no-browser"], {
    cwd,
    env: {...process.env, PYTHONUNBUFFERED: "1"},
    stdio: ["ignore", "pipe", "ignore"],
  });
  const link = await new Promise((done, reject) => {
    let buffer = "";
    const timer = setTimeout(() => reject(new Error("the server printed no link")), 60000);
    child.stdout.on("data", (data) => {
      buffer += data;
      const found = buffer.match(/http:\/\/127\.0\.0\.1:\d+\/bootstrap\?token=[\w-]+/);
      if (found) {
        clearTimeout(timer);
        done(found[0]);
      }
    });
  });
  return {child, link};
}

const stop = (child) => new Promise((done) => (child.once("close", done), child.kill("SIGINT")));

/** Numbered marks over the page, each at a pixel of the window. */
async function mark(page, marks) {
  await page.evaluate((items) => {
    for (const [n, x, y] of items) {
      const badge = document.createElement("div");
      badge.className = "docs-mark";
      badge.textContent = String(n);
      badge.style.cssText =
        `position:fixed;left:${x - 11}px;top:${y - 11}px;width:22px;height:22px;border-radius:11px;z-index:99999;` +
        "background:#b91c1c;color:#fff;font:700 13px/22px system-ui,sans-serif;text-align:center;" +
        "box-shadow:0 0 0 2px #fff;pointer-events:none";
      document.body.append(badge);
    }
  }, marks);
}
const unmark = (page) => page.evaluate(() => document.querySelectorAll(".docs-mark").forEach((e) => e.remove()));

const settle = (page, ms = 700) => page.waitForTimeout(ms);
const shot = (page, name, options = {}) => page.screenshot({path: join(out, name), ...options});
const box = async (locator) => {
  const b = await locator.boundingBox();
  return {x: Math.floor(b.x), y: Math.floor(b.y), width: Math.ceil(b.width), height: Math.ceil(b.height)};
};
const button = (page, name) => page.getByRole("button", {name, exact: true});

async function open(browser, link, viewport = WINDOW) {
  const page = await browser.newPage({viewport, deviceScaleFactor: SCALE});
  page.on("pageerror", (error) => console.error("page error: " + error.message));
  await page.goto(link);
  return page;
}

/** Clear the selection: Escape in the scene, then give the focus back so that the canvas shows no focus ring. */
async function deselect(page) {
  await page.locator("canvas").first().focus();
  await page.keyboard.press("Escape");
  await page.evaluate(() => document.activeElement?.blur());
}

async function seek(page, time) {
  await page.locator('input[aria-label="Simulation time"]').fill(String(time));
  await settle(page);
}


/** The first fenced block of a language in a page of docs/studio that contains `mark`. */
async function block(page, language, mark) {
  const text = await readFile(join(root, "docs/studio", page), "utf8");
  for (const found of text.matchAll(/```(\w+)[^\n]*\n([\s\S]*?)```/g))
    if (found[1] === language && found[2].includes(mark)) return found[2];
  throw new Error(`docs/studio/${page} has no ${language} block with ${mark}`);
}

/** Serve a recording of the working directory with `simulatte view` and run `fn` on its page. */
async function viewer(trace, viewport, fn) {
  const {child, link} = await serve(["view", join(work, trace)], work);
  try {
    const page = await open(browser, link, viewport);
    await page.locator(".status").filter({hasText: "paused"}).waitFor();
    await fn(page);
    await page.close();
  } finally {
    await stop(child);
  }
}

const browser = await chromium.launch();
try {
  // The quickstart's recording: the program of the quickstart page itself.
  await writeFile(join(work, "record.py"), await block("index.md", "python", "fleet.simtrace"));
  uv(["python", "record.py"], work);
  await viewer("fleet.simtrace", WINDOW, async (page) => {
    await seek(page, 15);
    await button(page, "Fit").click();
    await settle(page);
    // 1 the toolbar, 2 the Scene, 3 the Inspector and the Overview, 4 the KPIs and the events, 5 the transport,
    // 6 the timeline, 7 the camera
    await mark(page, [[1, 770, 38], [2, 110, 101], [3, 1250, 101], [4, 230, 490], [5, 60, 716], [6, 640, 762], [7, 968, 742]]);
    await shot(page, "quickstart-viewer.png");
  });

  // The program of the page on sizes and positions.
  await writeFile(join(work, "sized.py"), await block("map-sizes-and-positions.md", "python", "sized.simtrace"));
  uv(["python", "sized.py"], work);
  await viewer("sized.simtrace", WINDOW, async (page) => {
    await seek(page, 15);
    await button(page, "Fit").click();
    await settle(page);
    await shot(page, "map-sized.png", {clip: await box(page.locator("canvas").first())});
  });

  // The last step of the intralogistics tutorial: the program of the page itself, at a traffic wait.
  await writeFile(join(work, "agv.py"), await block("../intralogistics/tutorial/kpis-and-recording.md", "python", "agv.simtrace"));
  uv(["python", "agv.py"], work);
  await viewer("agv.simtrace", WINDOW, async (page) => {
    await seek(page, 280);
    await button(page, "Fit").click();
    await settle(page);
    await shot(page, "tutorial-agv.png");
  });

  // The plant: examples/plant_mini.py writes plant_mini.simtrace into the current directory.
  uv(["python", join(root, "examples/plant_mini.py")], work);
  await viewer("plant_mini.simtrace", WINDOW, async (page) => {
    const tab = (name) => page.locator(".dv-default-tab").filter({hasText: name});
    const side = page.locator(".dv-groupview").last();
    await seek(page, 2240);
    await button(page, "Fit").click();
    await settle(page);

    // The map alone, fitted: symbols.
    const canvas = await box(page.locator("canvas").first());
    await shot(page, "map-symbols.png", {clip: canvas});
    // 1 line, 2 rack, 3 staging areas, 4 dock and truck, 5 yard, 6 parking area, 7 charging station,
    // 8 an idle vehicle, 9 a moving vehicle with a pallet, 10 the scale bar; in pixels from the canvas's corner
    const marks = [[1, 83, 130], [2, 175, 127], [3, 347, 127], [4, 567, 147], [5, 790, 169], [6, 533, 225],
      [7, 533, 260], [8, 207, 234], [9, 280, 112], [10, 150, 340]];
    await mark(page, marks.map(([n, x, y]) => [n, canvas.x + x, canvas.y + y]));
    await shot(page, "map-annotated.png", {clip: canvas});
    await unmark(page);

    // True size: zoom in on the rack, with nothing selected.
    await tab("Overview").click();
    await side.getByText(/^rack-W0 · /).click();
    await button(page, "Focus").click();
    for (let i = 0; i < 5; i++) await button(page, "Zoom in").click();
    await deselect(page);
    await settle(page);
    await shot(page, "map-true-size.png", {clip: canvas});

    // The whole viewer with the Overview panel and a selected vehicle.
    await side.getByText(/^B-1 · /).click();
    await button(page, "Fit").click();
    await settle(page);
    await shot(page, "viewer-plant.png");
    await shot(page, "overview-panel.png", {clip: await box(side)});

    // The click detail of the dock.
    await side.getByText(/^dock-D0 · /).click();
    await button(page, "Fit").click();
    await tab("Inspector").click();
    await settle(page);
    await shot(page, "click-detail.png", {clip: await box(side)});

    // The legend, beside the map.
    await deselect(page);
    await page.setViewportSize({width: 1500, height: 860});
    await button(page, "Legend").click();
    await settle(page);
    await shot(page, "legend.png");
    await button(page, "Legend").click();
    await page.setViewportSize(WINDOW);

    // The export dialog.
    await button(page, "Export video / PNG").click();
    await settle(page);
    await shot(page, "export-dialog.png", {clip: await box(page.getByRole("dialog"))});
  });

  // Studio with a model: the model of the page "Running a model" in a project of its own, and the experiment of the
  // page "Experiments and comparisons in Studio".
  const project = join(work, "project");
  await mkdir(project);
  await writeFile(join(project, "model.py"), await block("running-a-model.md", "python", "@simulatte.model"));
  await writeFile(join(project, "pyproject.toml"), '[tool.simulatte.bundle]\ninclude = ["model.py", "*.experiment.json"]\n');
  await writeFile(join(project, "servers.experiment.json"), await block("experiments.md", "json", '"configurations"'));
  {
    const {child, link} = await serve(["studio", "model.py"], project);
    try {
      const page = await open(browser, link, {width: 1280, height: 1160});
      const controls = page.locator(".studio-controls");
      const section = (name) => controls.locator("details").filter({has: page.locator(`summary:text-matches("^${name}")`)}).first();
      // The first run is complete when the timeline reaches the model's horizon.
      await page.waitForFunction(
        () => Number(document.querySelector('input[aria-label="Simulation time"]')?.max) >= 120,
        null,
        {timeout: 60000},
      );
      await page.locator(".status").filter({hasText: "paused"}).waitFor();
      await seek(page, 60);
      await section("Parameters").locator("summary").first().click();
      await settle(page);
      await shot(page, "studio-model.png");
      await section("Parameters").locator("summary").first().click();

      // Run the experiment and wait for its fifteen replications.
      await section("Experiments").locator("summary").first().click();
      await controls.getByRole("combobox", {name: "Experiment file"}).selectOption("servers.experiment.json");
      await button(page, "Start").click();
      await controls.locator("table.experiment-runs").getByText("completed").waitFor({timeout: 300000});
      await controls.locator("table.experiment-runs").getByRole("button", {name: "servers"}).click();
      await controls.getByRole("combobox", {name: "Baseline"}).selectOption({index: 1});
      await settle(page, 1500);
      await shot(page, "studio-experiments.png", {clip: await box(controls)});
      await section("Experiments").locator("summary").first().click();

      // Compare two replications of the run side by side.
      await section("Compare").locator("summary").first().click();
      await controls.getByRole("combobox", {name: "Experiment run"}).selectOption({index: 1});
      await settle(page);
      await controls.getByRole("combobox", {name: "Side A recording"}).selectOption({index: 1});
      await controls.getByRole("combobox", {name: "Side B recording"}).selectOption({index: 11});
      await settle(page, 3000);
      await section("Compare").locator('input[type="range"]').fill("60");
      await settle(page, 1500);
      await shot(page, "studio-compare.png", {clip: await box(controls)});
      await page.close();
    } finally {
      await stop(child);
    }
  }

  // Two map frames from the render harness.
  const frames = join(work, "harness");
  execFileSync("node", [join(root, "studio/harness/render.mjs"), frames], {stdio: ["ignore", "ignore", "inherit"]});
  await copyFile(join(frames, "corridor-true.png"), join(out, "map-wait.png"));
  await copyFile(join(frames, "plant-yard-fit.png"), join(out, "map-yard.png"));
} finally {
  await browser.close();
}
console.log(`screenshots written to ${out}`);
