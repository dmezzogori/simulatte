// Usage: node scripts/docs/studio_screenshots.mjs [out-dir] [group ...]
//
// Makes the Studio screenshots of the documentation and writes them to <out-dir>, by default docs/assets/studio
// (the two of the home page and the Get started quickstart then go to docs/assets). It records runs with the pages'
// own programs and the scripts in examples/, serves them with `simulatte view` and `simulatte studio`, and captures
// the pages with Playwright's Chromium. Three map frames come from the render harness (studio/harness/render.mjs).
// With group names after the directory it makes those groups only.
//
// Before running it: `uv sync --all-extras`, `pnpm --dir studio install --frozen-lockfile`,
// `pnpm --dir studio build`, `uv run python studio/scripts/package_assets.py` and
// `pnpm --dir studio exec playwright install chromium`.
//
// The groups, and what each image is made from (the pages repeat it in an HTML comment beside the image):
//   quickstart   quickstart-viewer.png: the program of docs/studio/index.md (seed 17), t = 15 s
//   sized        map-sized.png: the complete program of docs/studio/map-sizes-and-positions.md (seed 17), t = 15 s
//   tutorial     tutorial-agv.png: the program of docs/intralogistics/tutorial/kpis-and-recording.md (seed 42),
//                t = 280 s
//   shop         studio-quickstart-shop.png, the Scene alone: the recording program of
//                docs/introduction/quickstart.md (seed 42), t = 2,500
//   plant        map-*.png, overview-panel.png, click-detail.png, legend.png, export-dialog.png and the home page's
//                studio-plant-mini.png: examples/plant_mini.py (the environment's seed, 0), t = 2,240 s
//   model        studio-*.png: the model of docs/studio/running-a-model.md in a temporary project, seed 0, and the
//                experiment of docs/studio/experiments.md
//   harness      map-wait.png, map-yard.png, map-passing.png: the harness shots corridor-true, plant-yard-symbol and
//                plant-passing-true, cut to their content
//
// A page shows an image about 700 pixels wide. So the window is no wider than it must be: 1000 pixels for a whole
// window, and for a map alone the width at which the canvas is 720 pixels. An image that would still be scaled to
// less than about two thirds is cut to the part the page talks about.
//
// The numbered marks of map-annotated.png are placed at fixed pixels of the canvas: after a change to the viewer's
// layout or to examples/plant_mini.py, look at the image and move the marks.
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
// The images of the home page and of the Get started quickstart are beside the Studio directory, not in it.
const entry = process.argv[2] ? out : resolve(out, "..");
const only = process.argv.slice(3);
const wanted = (group) => !only.length || only.includes(group);
await mkdir(out, {recursive: true});
const work = await mkdtemp(join(tmpdir(), "simulatte-docs-shots-"));
/** A whole window. */
const WINDOW = {width: 1000, height: 680};
/** A window whose canvas is 720 pixels wide: for an image of the map alone. */
const MAP_WINDOW = {width: 1048, height: 760};
/** A window whose canvas is 952 pixels wide: for a map that a narrower canvas would draw as symbols or with its labels one over the other. */
const WIDE_WINDOW = {width: 1280, height: 760};
const SCALE = 1.5;

// What depends on the pictures themselves, in pixels of the page. Look at the images after a change to the viewer.
/** The band of the canvas, from its top, that holds the fitted plant. */
const BAND = [92, 320];
/**
 * The marks of map-annotated.png, from the canvas's corner: 1 line, 2 rack, 3 staging areas, 4 dock and truck,
 * 5 yard, 6 parking area, 7 charging station, 8 an idle vehicle, 9 a moving vehicle with a pallet, 10 the scale bar.
 */
const MARKS = [[1, 28, 137], [2, 116, 121], [3, 232, 121], [4, 368, 137], [5, 576, 154], [6, 378, 190], [7, 378, 216],
  [8, 62, 192], [9, 199, 109], [10, 110, 303]];
/** The presses of "Zoom in" after focusing the rack, for map-true-size.png. */
const TRUE_SIZE_ZOOMS = 7;
/** The window of studio-quickstart-shop.png: the narrowest in which the labels of the six machines stand apart. */
const SHOP_WINDOW = {width: 1160, height: 760};
/** The height of the legend's panel in legend.png. */
const LEGEND_HEIGHT = 480;
/** The height of the window of studio-model.png, and of its Scene with the Parameters form open. */
const MODEL_HEIGHT = 1240;
const MODEL_SCENE = 240;
/** The simulation time of the pictures of the model. */
const MODEL_TIME = 300;
/** The entries of the lists "Side A recording" and "Side B recording" for studio-compare.png. */
const COMPARE = [1, 11];
/**
 * The rectangles cut out of the three harness frames, in pixels of the frames: the two vehicles and the siding of the
 * corridor, the end of the plant with the staging areas, the dock and the yard, and the two vehicles that pass on
 * the backbone of interface A.
 */
const WAIT_CUT = {x: 300, y: 110, width: 1800, height: 580};
const YARD_CUT = {x: 520, y: 370, width: 1400, height: 400};
const PASSING_CUT = {x: 880, y: 300, width: 800, height: 400};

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
/** The smallest rectangle that holds every given one. */
const union = (...boxes) => {
  const x = Math.min(...boxes.map((b) => b.x));
  const y = Math.min(...boxes.map((b) => b.y));
  return {
    x,
    y,
    width: Math.max(...boxes.map((b) => b.x + b.width)) - x,
    height: Math.max(...boxes.map((b) => b.y + b.height)) - y,
  };
};
const button = (page, name) => page.getByRole("button", {name, exact: true});
const tab = (page, name) => page.locator(".dv-default-tab").filter({hasText: name});
const canvasOf = (page) => page.locator("canvas").first();

async function open(browser, link, viewport = WINDOW) {
  const page = await browser.newPage({viewport, deviceScaleFactor: SCALE});
  page.on("pageerror", (error) => console.error("page error: " + error.message));
  await page.goto(link);
  return page;
}

/** Clear the selection: Escape in the scene, then give the focus back so that the canvas shows no focus ring. */
async function deselect(page) {
  await canvasOf(page).focus();
  await page.keyboard.press("Escape");
  await page.evaluate(() => document.activeElement?.blur());
}

async function seek(page, time) {
  await page.locator('input[aria-label="Simulation time"]').fill(String(time));
  await settle(page);
}

async function fit(page) {
  await button(page, "Fit").click();
  await settle(page);
}

/**
 * Give the canvas a height, by dragging the bar between the Scene and the panel under it, and fit the map again. The
 * panel under the Scene keeps its height when the window changes, so a small window leaves the map a low strip.
 */
async function sceneHeight(page, height) {
  const canvas = await box(canvasOf(page));
  const bars = await page.locator(".dv-sash").evaluateAll((sashes) => sashes.map((sash) => sash.getBoundingClientRect().toJSON()));
  const bar = bars
    .filter((b) => b.width > b.height && b.y >= canvas.y + canvas.height - 8)
    .sort((a, b) => a.y - b.y)[0];
  if (!bar) throw new Error("no bar under the Scene");
  const x = bar.x + bar.width / 2;
  const y = bar.y + bar.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x, y + (height - canvas.height) / 2, {steps: 4});
  await page.mouse.move(x, y + height - canvas.height, {steps: 4});
  await page.mouse.up();
  await settle(page);
  await fit(page);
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

/** Cut a rectangle, in pixels of the image, out of a PNG made at device scale `scale`. */
async function cut(source, target, scale, clip) {
  const page = await browser.newPage({viewport: {width: 1600, height: 1000}, deviceScaleFactor: scale});
  const data = (await readFile(source)).toString("base64");
  await page.setContent(`<body style="margin:0"><img style="display:block" src="data:image/png;base64,${data}"></body>`);
  await page.locator("img").evaluate((img, s) => (img.style.width = `${img.naturalWidth / s}px`), scale);
  await page.screenshot({
    path: target,
    clip: {x: clip.x / scale, y: clip.y / scale, width: clip.width / scale, height: clip.height / scale},
  });
  await page.close();
}

const browser = await chromium.launch();
try {
  // The quickstart's recording: the program of the quickstart page itself.
  if (wanted("quickstart")) {
    await writeFile(join(work, "record.py"), await block("index.md", "python", "fleet.simtrace"));
    uv(["python", "record.py"], work);
    await viewer("fleet.simtrace", WINDOW, async (page) => {
      await seek(page, 15);
      await sceneHeight(page, 250);
      // 1 the toolbar, 2 the Scene, 3 the Inspector and the Overview, 4 the KPIs and the events, 5 the transport,
      // 6 the timeline, 7 the camera: each beside the element it names
      const left = (b) => [b.x - 16, b.y + b.height / 2];
      const right = (b) => [b.x + b.width + 16, b.y + b.height / 2];
      const above = (b) => [b.x + b.width / 2, b.y - 8];
      await mark(page, [
        [1, ...left(await box(button(page, "Open trace")))],
        [2, ...right(await box(tab(page, "Scene")))],
        [3, ...right(await box(tab(page, "Overview")))],
        [4, ...right(await box(tab(page, "Events")))],
        [5, ...above(await box(button(page, "Play")))],
        [6, ...above(await box(page.locator('input[aria-label="Simulation time"]')))],
        [7, ...left(await box(button(page, "Fit")))],
      ]);
      await shot(page, "quickstart-viewer.png");
    });
  }

  // The program of the page on sizes and positions.
  if (wanted("sized")) {
    await writeFile(join(work, "sized.py"), await block("map-sizes-and-positions.md", "python", "sized.simtrace"));
    uv(["python", "sized.py"], work);
    await viewer("sized.simtrace", WIDE_WINDOW, async (page) => {
      await seek(page, 15);
      await sceneHeight(page, 340);
      await shot(page, "map-sized.png", {clip: await box(canvasOf(page))});
    });
  }

  // The last step of the intralogistics tutorial: the program of the page itself, at a traffic wait.
  if (wanted("tutorial")) {
    await writeFile(join(work, "agv.py"), await block("../intralogistics/tutorial/kpis-and-recording.md", "python", "agv.simtrace"));
    uv(["python", "agv.py"], work);
    await viewer("agv.simtrace", WINDOW, async (page) => {
      await seek(page, 280);
      await sceneHeight(page, 300);
      await shot(page, "tutorial-agv.png");
    });
  }

  // The shop of the Get started quickstart: the program of that page which records the run.
  if (wanted("shop")) {
    await writeFile(join(work, "shop.py"), await block("../introduction/quickstart.md", "python", "shop.simtrace"));
    uv(["python", "shop.py"], work);
    await viewer("shop.simtrace", SHOP_WINDOW, async (page) => {
      await seek(page, 2500);
      await sceneHeight(page, 340);
      await page.screenshot({path: join(entry, "studio-quickstart-shop.png"), clip: await box(canvasOf(page))});
    });
  }

  // The plant: examples/plant_mini.py writes plant_mini.simtrace into the current directory.
  if (wanted("plant")) {
    uv(["python", join(root, "examples/plant_mini.py")], work);
    await viewer("plant_mini.simtrace", MAP_WINDOW, async (page) => {
      const side = page.locator(".dv-groupview").last();
      await seek(page, 2240);
      await sceneHeight(page, 320);

      // The map alone, fitted: symbols. The plant is long and low, so the image is the band of the canvas that holds it.
      const canvas = await box(canvasOf(page));
      const band = {x: canvas.x, y: canvas.y + BAND[0], width: canvas.width, height: BAND[1] - BAND[0]};
      await shot(page, "map-symbols.png", {clip: band});
      await mark(page, MARKS.map(([n, x, y]) => [n, canvas.x + x, canvas.y + y]));
      await shot(page, "map-annotated.png", {clip: band});
      await unmark(page);

      // True size: zoom in on the rack, with nothing selected.
      await tab(page, "Overview").click();
      await side.getByText(/^rack-W0 · /).click();
      await button(page, "Focus").click();
      for (let i = 0; i < TRUE_SIZE_ZOOMS; i++) await button(page, "Zoom in").click();
      await deselect(page);
      await settle(page);
      await shot(page, "map-true-size.png", {clip: canvas});

      // The Overview panel with a selected vehicle.
      await side.getByText(/^B-1 · /).click();
      await fit(page);
      await shot(page, "overview-panel.png", {clip: await box(side)});

      // The click detail of the dock.
      await side.getByText(/^dock-D0 · /).click();
      await fit(page);
      await tab(page, "Inspector").click();
      await settle(page);
      await shot(page, "click-detail.png", {clip: await box(side)});

      // The home page's picture: the Scene and the Overview panel, without the rest of the window.
      await deselect(page);
      await tab(page, "Overview").click();
      await sceneHeight(page, 330);
      const groups = page.locator(".dv-groupview");
      const scene = groups.filter({has: page.locator("canvas")}).first();
      // The Overview panel is cut at the height of the Scene, so that the events under the Scene are left out.
      const sceneBox = await box(scene);
      const sideBox = {...(await box(side)), height: sceneBox.height};
      await page.screenshot({path: join(entry, "studio-plant-mini.png"), clip: union(sceneBox, sideBox)});

      // The legend's panel, which opens beside the map.
      await page.setViewportSize({width: MAP_WINDOW.width, height: 900});
      await sceneHeight(page, LEGEND_HEIGHT);
      await button(page, "Legend").click();
      await settle(page);
      await shot(page, "legend.png", {clip: await box(groups.filter({hasText: "Hide"}).first())});
      await button(page, "Legend").click();
      await page.setViewportSize(MAP_WINDOW);

      // The export dialog.
      await button(page, "Export video / PNG").click();
      await settle(page);
      await shot(page, "export-dialog.png", {clip: await box(page.getByRole("dialog"))});
    });
  }

  // Studio with a model: the model of the page "Running a model" in a project of its own, and the experiment of the
  // page "Experiments and comparisons in Studio".
  if (wanted("model")) {
    const project = join(work, "project");
    await mkdir(project);
    await writeFile(join(project, "model.py"), await block("running-a-model.md", "python", "@simulatte.model"));
    await writeFile(join(project, "pyproject.toml"), '[tool.simulatte.bundle]\ninclude = ["model.py", "*.experiment.json"]\n');
    await writeFile(join(project, "vehicles.experiment.json"), await block("experiments.md", "json", '"configurations"'));
    const {child, link} = await serve(["studio", "model.py"], project);
    try {
      const page = await open(browser, link, {width: WINDOW.width, height: MODEL_HEIGHT});
      const controls = page.locator(".studio-controls");
      const section = (name) => controls.locator("details").filter({has: page.locator(`summary:text-matches("^${name}")`)}).first();
      // The first run is complete when the timeline reaches the model's horizon.
      await page.waitForFunction(
        () => Number(document.querySelector('input[aria-label="Simulation time"]')?.max) >= 600,
        null,
        {timeout: 60000},
      );
      await page.locator(".status").filter({hasText: "paused"}).waitFor();
      await seek(page, MODEL_TIME);
      await section("Parameters").locator("summary").first().click();
      await settle(page);
      // The open form pushes the Scene down; give it back a height in which the line is drawn large enough.
      await sceneHeight(page, MODEL_SCENE);
      await shot(page, "studio-model.png");
      await section("Parameters").locator("summary").first().click();

      // Run the experiment and wait for its fifteen replications.
      await section("Experiments").locator("summary").first().click();
      await controls.getByRole("combobox", {name: "Experiment file"}).selectOption("vehicles.experiment.json");
      await button(page, "Start").click();
      await controls.locator("table.experiment-runs").getByText("completed").waitFor({timeout: 300000});
      await controls.locator("table.experiment-runs").getByRole("button", {name: "vehicles"}).click();
      await controls.getByRole("combobox", {name: "Baseline"}).selectOption({index: 1});
      await settle(page, 1500);
      await shot(page, "studio-experiments.png", {clip: await box(controls)});
      await section("Experiments").locator("summary").first().click();

      // Compare two recordings side by side.
      await section("Compare").locator("summary").first().click();
      await controls.getByRole("combobox", {name: "Experiment run"}).selectOption({index: 1});
      await settle(page);
      await controls.getByRole("combobox", {name: "Side A recording"}).selectOption({index: COMPARE[0]});
      await controls.getByRole("combobox", {name: "Side B recording"}).selectOption({index: COMPARE[1]});
      await settle(page, 3000);
      await section("Compare").locator('input[type="range"]').fill(String(MODEL_TIME));
      await settle(page, 1500);
      await shot(page, "studio-compare.png", {clip: await box(controls)});
      await page.close();
    } finally {
      await stop(child);
    }
  }

  // Three map frames from the render harness (device scale 2), each cut to the part of the frame that holds the map.
  if (wanted("harness")) {
    const frames = join(work, "harness");
    execFileSync("node", [join(root, "studio/harness/render.mjs"), frames], {stdio: ["ignore", "ignore", "inherit"]});
    await cut(join(frames, "corridor-true.png"), join(out, "map-wait.png"), 2, WAIT_CUT);
    await cut(join(frames, "plant-yard-symbol.png"), join(out, "map-yard.png"), 2, YARD_CUT);
    await cut(join(frames, "plant-passing-true.png"), join(out, "map-passing.png"), 2, PASSING_CUT);
  }
} finally {
  await browser.close();
}
console.log(`screenshots written to ${out}`);
