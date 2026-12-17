import { test, expect, type Page } from "@playwright/test";
import { existsSync } from "node:fs";

// The map through the render harness (harness/, served on its own port by playwright.config.ts): fourteen canvases with
// labels hidden (three of them pin the scene without a map and the sprites, four draw racks, staging areas, docks and
// trucks, one the reference plant, one the plant's yard at true size, one two vehicles passing on a backbone), a frame recorded by an older version, then the
// Overview panel and the click detail with hostile labels, and their updates in place. The harness sets
// `document.title = "ready"` once the scene has drawn.
const harness = "http://127.0.0.1:4174/";
const hostile = "</script><img src=x onerror=alert(1)>";
const hostileVehicle = "H1"; // its label in fixtures/map/sprites.json

// Palette colours (packages/scene/src/draw/palette.ts); the shots are read back as pixels.
const strip = 0xcbd5e1;
const moving = 0x2563eb;
const waiting = 0xd97706;
// Glyph colours of the scene without a map (packages/scene/src/project.ts): a node and a server. The vehicles of the
// fallback grid are too small at the fitted scale for the 20-pixel check.
const nodeGlyph = 0xdce1dc;
const serverGlyph = 0xb7c9ad;
// The warehouse kinds: a pallet (a holder's fill and a vehicle's load), a rack's bands (a production line's body is of a
// colour within the tolerance of it, so a shot with lines counts both) and a staging area's cells (an idle vehicle's
// colour is the same).
const pallet = 0x92400e;
const rackBand = 0xe3e8ee;
const stagingCell = 0x94a3b8;
// A truck's dark violet (its cab, and the outline of the yard's mark), `PALETTE.truckOutline`.
const truckViolet = 0x5b21b6;

interface Shot {
  name: string;
  query: string;
  /** The colours that must cover at least 20 pixels: on unheld strips and on the vehicle bodies, where nothing tints them. */
  colours: Record<string, number>;
}
const SHOTS: Shot[] = [
  { name: "corridor-symbol", query: "frame=corridor-wait&scale=8", colours: { strip, moving, waiting } },
  { name: "corridor-true", query: "frame=corridor-wait&scale=30&x=46&y=2", colours: { strip, moving, waiting } },
  { name: "corridor-select-agv", query: "frame=corridor-wait&scale=8&select=AGV-1", colours: { strip, moving, waiting } },
  { name: "advanced-symbol", query: "frame=advanced-charging", colours: { strip } },
  // the path without a map is drawn, fitted and picked as before the map: these two pin it
  { name: "no-layout", query: "frame=no-layout", colours: { nodeGlyph } },
  { name: "production", query: "frame=production", colours: { serverGlyph } },
  { name: "sprites-symbol", query: "frame=sprites&scale=8", colours: { strip, moving, waiting } },
  // the warehouse kinds: the hand-built row of racks, a staging area, docks, stands, a buffer and lines
  { name: "warehouse-symbol", query: "frame=warehouse-sprites&scale=8&x=29&y=-2", colours: { pallet, rackBand } },
  { name: "warehouse-true-rack", query: "frame=warehouse-sprites&scale=30&x=4&y=0", colours: { pallet, rackBand } },
  { name: "warehouse-select-vehicle", query: "frame=warehouse-sprites&scale=8&select=A10", colours: { pallet, rackBand } },
  // the components example at 1340 s, whole
  { name: "components-fit", query: "frame=components", colours: { pallet, rackBand, stagingCell } },
  // the reference plant at 1912 s, whole
  { name: "plant-fit", query: "frame=plant", colours: { pallet, rackBand, stagingCell } },
  // the plant's yard at true size, centred on dock-D0 and the yard's mark: the trailer filled by its order's progress
  // (pallet brown) and the cab (violet). With labels hidden the yard's text and its mark, and the amber of a count or
  // a truck serving a late order, are not drawn, so the amber is not among the colours.
  { name: "plant-yard-true", query: "frame=plant-yard&scale=30&x=44&y=2.8", colours: { pallet, truckViolet } },
  // two vehicles under way in opposite directions on one two-lane arc of a backbone, at true size, each in the
  // right-hand lane of its direction (the plant at 797 s)
  { name: "plant-passing-true", query: "frame=plant-passing&scale=30&x=2.5&y=4.5", colours: { moving } },
];

async function open(page: Page, query: string): Promise<string[]> {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  page.on("dialog", (dialog) => {
    problems.push(`dialog: ${dialog.message()}`);
    void dialog.dismiss();
  });
  await page.goto(`${harness}?${query}`);
  await page.waitForFunction(() => document.title === "ready" || document.title === "error");
  expect(await page.title()).toBe("ready");
  return problems;
}

/** The pixels of the scene's canvas (it keeps its drawing buffer) within `tolerance` per channel of each colour. */
async function count(page: Page, colours: Record<string, number>, tolerance = 6): Promise<Record<string, number>> {
  return page.evaluate(
    ({ colours, tolerance }) => {
      const source = document.querySelector<HTMLCanvasElement>("#host canvas")!;
      const copy = document.createElement("canvas");
      copy.width = source.width;
      copy.height = source.height;
      const context = copy.getContext("2d")!;
      context.drawImage(source, 0, 0);
      const { data } = context.getImageData(0, 0, copy.width, copy.height);
      const totals: Record<string, number> = {};
      for (const [name, rgb] of Object.entries(colours)) {
        const [r, g, b] = [(rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255];
        let n = 0;
        for (let i = 0; i < data.length; i += 4)
          if (
            Math.abs(data[i]! - r) <= tolerance &&
            Math.abs(data[i + 1]! - g) <= tolerance &&
            Math.abs(data[i + 2]! - b) <= tolerance
          )
            n++;
        totals[name] = n;
      }
      return totals;
    },
    { colours, tolerance },
  );
}

for (const shot of SHOTS)
  test(`map shot ${shot.name}`, async ({ page }, info) => {
    const problems = await open(page, `${shot.query}&labels=0`);
    // The palette check runs everywhere: a drawing that lost its strips or its vehicles fails on any engine.
    const counts = await count(page, shot.colours);
    for (const name of Object.keys(shot.colours)) expect(counts[name], `${name} pixels`).toBeGreaterThanOrEqual(20);
    expect(problems).toEqual([]);
    // The stored images are Linux Chromium renders (studio/browser/README-baselines.md).
    if (info.project.name !== "chromium" || process.platform !== "linux") return;
    const baseline = info.snapshotPath(`${shot.name}.png`);
    // Playwright's default mode, "missing", would write the first image and pass: a run without the file skips,
    // and only an explicit --update-snapshots ("changed" or "all") makes the images.
    const updating = info.config.updateSnapshots === "all" || info.config.updateSnapshots === "changed";
    test.skip(
      !existsSync(baseline) && !updating,
      "baseline not generated: see studio/browser/README-baselines.md",
    );
    // 300 pixels: fewer than one vehicle symbol, so a missing sprite fails (the default per-pixel threshold stays)
    await expect(page.locator("#host canvas")).toHaveScreenshot(`${shot.name}.png`, { maxDiffPixels: 300 });
  });

test("a frame recorded by an older version draws its floor and vehicles without an error", async ({ page }) => {
  const problems = await open(page, "frame=corridor-wait-0.18.0&scale=8&labels=0");
  const counts = await count(page, { strip, moving, waiting });
  for (const name of ["strip", "moving", "waiting"]) expect(counts[name], `${name} pixels`).toBeGreaterThanOrEqual(20);
  // its warehouses and orders are not facilities: the panel lists the parking area alone and no mission
  const panel = await open(page, "frame=corridor-wait-0.18.0&panel=1");
  await expect(page.locator('#overview .ov-line[data-id="Siding"]')).toHaveCount(1);
  await expect(page.locator('#overview .ov-line[data-id="East"]')).toHaveCount(0);
  await expect(page.locator("#overview")).toContainText("No recorded missions under way");
  const detail = await open(page, "frame=corridor-wait-0.18.0&detail=AGV-3");
  await expect(page.locator("#detail .detail-line").nth(1)).toHaveText("Load 1 crate");
  expect([...problems, ...panel, ...detail]).toEqual([]);
});

test("the Overview panel shows a hostile label as text and a click on a line marks it selected", async ({ page }) => {
  const problems = await open(page, "frame=sprites&panel=1");
  const line = page.locator(`#overview .ov-line[data-id="${hostileVehicle}"]`);
  await expect(line).toContainText(hostile);
  expect(await page.locator("img").count()).toBe(0);
  await expect(line).not.toHaveAttribute("aria-current", "true");
  await line.click();
  await expect(line).toHaveAttribute("aria-current", "true");
  await expect(page.locator('#overview .ov-line[aria-current="true"]')).toHaveCount(1);
  expect(await page.locator("img").count()).toBe(0);
  expect(problems).toEqual([]);
});

test("the Overview lists the warehouse kinds, shows a hostile rack label as text and a click on D2 selects it", async ({
  page,
}) => {
  const problems = await open(page, "frame=warehouse-sprites&panel=1");
  const overview = page.locator("#overview");
  await expect(overview.locator('.ov-line[data-id="R1"]')).toContainText("R1 · 4 / 24 occupied · 1 reserved · 1 leaving");
  await expect(overview.locator('.ov-line[data-id="D2"]')).toContainText("D2 · T1 4 / 6 loaded · A9 inside");
  // R2's label is the hostile string of the fixture: text, and no element is made of it
  await expect(overview.locator('.ov-line[data-id="R2"]')).toContainText(`${hostile} · 0 / 3 occupied`);
  expect(await page.locator("img").count()).toBe(0);
  const line = overview.locator('.ov-line[data-id="D2"]');
  await expect(line).not.toHaveAttribute("aria-current", "true");
  await line.click();
  await expect(line).toHaveAttribute("aria-current", "true");
  await expect(overview.locator('.ov-line[aria-current="true"]')).toHaveCount(1);
  expect(await page.locator("img").count()).toBe(0);
  expect(problems).toEqual([]);
});

test("the detail of a dock names its truck, and a click on the ref shows the truck's lines", async ({ page }) => {
  const problems = await open(page, "frame=warehouse-sprites&detail=D2");
  const detail = page.locator("#detail");
  await expect(detail.locator(".detail-line").first()).toHaveText("D2 · dock");
  await expect(detail.locator(".detail-line").filter({ hasText: /^Truck T1/ })).toHaveText("Truck T1: 4 of 6 loaded T1");
  await detail.getByRole("button", { name: "T1", exact: true }).click();
  await expect(detail.locator(".detail-line").first()).toHaveText("T1 · truck at D2 D2");
  await expect(detail.locator(".detail-line").nth(1)).toHaveText("Loaded 4 of 6: A 3, B 1");
  expect(await page.locator("img").count()).toBe(0);
  expect(problems).toEqual([]);
});

test("the Overview lists the plant's yard and open orders, and an older recording has neither", async ({ page }) => {
  const problems = await open(page, "frame=plant-yard&panel=1");
  const sections = page.locator("#overview .ov-section h3");
  await expect(sections).toHaveText(["Vehicles", "Goods", "Yard", "Orders", "Traffic", "Facilities"]);
  const yard = page.locator("#overview .ov-section").nth(2);
  await expect(yard.locator(".ov-counts")).toHaveText("2 trucks waiting (1 late)");
  await expect(yard.locator(".ov-order")).toHaveText(["order-2 · waiting 1079 s · late", "order-3 · waiting 980 s"]);
  const orders = page.locator("#overview .ov-section").nth(3);
  await expect(orders.locator(".ov-counts")).toHaveText("3 open (2 late) · 0 completed");
  await expect(orders.locator(".ov-order").first()).toHaveText(
    "order-1 · at the dock · appointment 1800 s · area-0.0 (freed), dock-D0 · staged 5 / 5 · loaded 4 / 5 · late",
  );
  await expect(orders.locator(".ov-order")).toHaveCount(3);
  // a frame without a plant's coordinator: the four sections of before
  const older = await open(page, "frame=components&panel=1");
  await expect(sections).toHaveText(["Vehicles", "Goods", "Traffic", "Facilities"]);
  expect([...problems, ...older]).toEqual([]);
});

test("the detail of the plant's dock names the order at it and the orders of its areas", async ({ page }) => {
  const problems = await open(page, "frame=plant-yard&detail=dock-D0");
  const detail = page.locator("#detail");
  await expect(detail.locator(".detail-line").filter({ hasText: /^Order at it/ })).toHaveText(
    "Order at it: order-1 · staged 5 / 5 · loaded 4 / 5 · late",
  );
  await detail.getByRole("button", { name: "area-0.1", exact: true }).click();
  await expect(detail.locator(".detail-line").first()).toHaveText("area-0.1 · staging area");
  await expect(detail.locator(".detail-line").filter({ hasText: /^Order:/ })).toHaveText(
    "Order: order-2 · staged 1 / 1 · loaded 0 / 1 · late",
  );
  expect(problems).toEqual([]);
});

test("the click detail shows a hostile label as text", async ({ page }) => {
  const problems = await open(page, `frame=sprites&detail=${hostileVehicle}`);
  await expect(page.locator("#detail .detail-line").first()).toContainText(hostile);
  expect(await page.locator("img").count()).toBe(0);
  expect(problems).toEqual([]);
});

test("a ref of the detail shows the lines of the entity it names", async ({ page }) => {
  const problems = await open(page, "frame=corridor-wait&detail=AGV-1");
  const detail = page.locator("#detail");
  await expect(detail.locator(".detail-line").first()).toContainText(/^AGV-1 /);
  await detail.getByRole("button", { name: "AGV-2", exact: true }).first().click();
  await expect(detail.locator(".detail-line").first()).toContainText(/^AGV-2 /);
  await expect(detail).not.toContainText("Blocked by AGV-2");
  expect(problems).toEqual([]);
});

// The in-place update paths: a second fixture (`then`) is rendered after DOM nodes are tagged with a property, and the
// tagged nodes must still be in the page with new texts. corridor-wait and two-fleets differ in the groups of the
// panel, and corridor-wait and corridor-idle in the refs of every detail, so those views are rebuilt between them
// (checked last); the pairs below keep the structure and change texts.
async function renderThen(page: Page): Promise<void> {
  await page.evaluate(() => (globalThis as unknown as { renderThen: () => void }).renderThen());
  await expect(page).toHaveTitle("then");
}

test("the detail writes new texts into the same lines and buttons when its refs are unchanged", async ({ page }) => {
  // AGV-3 moves to another fleet: the first line changes, the refs do not
  const problems = await open(page, "frame=corridor-wait&then=two-fleets&detail=AGV-3");
  const first = page.locator("#detail .detail-line").first();
  await expect(first).toHaveText("AGV-3 · fleet tuggers · SERVICE");
  const ref = page.locator("#detail .detail-ref").first();
  await ref.evaluate((node) => ((node as unknown as { tagged: boolean }).tagged = true));
  await first.evaluate((node) => ((node as unknown as { tagged: boolean }).tagged = true));
  await renderThen(page);
  await expect(first).toHaveText("AGV-3 · fleet shuttles · SERVICE");
  expect(await ref.evaluate((node) => (node as unknown as { tagged?: boolean }).tagged === true && node.isConnected)).toBe(true);
  expect(await first.evaluate((node) => (node as unknown as { tagged?: boolean }).tagged === true)).toBe(true);
  expect(problems).toEqual([]);
});

test("the Overview writes new texts into the same lines when its shape is unchanged", async ({ page }) => {
  // the same moment without the recorded wait: AGV-1 stops waiting, the lines keep their places
  const problems = await open(page, "frame=corridor-wait&then=bare-layout&panel=1");
  const line = page.locator('#overview .ov-line[data-id="AGV-1"]');
  await expect(line).toContainText("waiting 6 s for AGV-2");
  await line.evaluate((node) => ((node as unknown as { tagged: boolean }).tagged = true));
  await renderThen(page);
  await expect(line).toContainText("AGV-1 · loaded pallet-0 → East-In · stopped");
  expect(await line.evaluate((node) => (node as unknown as { tagged?: boolean }).tagged === true && node.isConnected)).toBe(true);
  expect(problems).toEqual([]);
});

test("the Overview and the detail show the second frame after a rebuild", async ({ page }) => {
  // AGV-3 moves to a second fleet: the panel gains a group
  const problems = await open(page, "frame=corridor-wait&then=two-fleets&panel=1");
  await expect(page.locator("#overview .ov-fleet")).toHaveText(["tuggers"]);
  await renderThen(page);
  await expect(page.locator("#overview .ov-fleet")).toHaveText(["shuttles", "tuggers"]);
  await expect(page.locator('#overview .ov-line[data-id="AGV-3"]')).toContainText("AGV-3 · empty → West · picking up");
  const detail = await open(page, "frame=corridor-wait&then=corridor-idle&detail=AGV-3");
  await renderThen(page);
  await expect(page.locator("#detail .detail-line").first()).toHaveText("AGV-3 · fleet tuggers · UNLOADED_TRAVEL");
  expect([...problems, ...detail]).toEqual([]);
});
