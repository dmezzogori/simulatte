import { test, expect, type Locator, type Page } from "@playwright/test";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const fixture = resolve(
  "../tests/fixtures/traces/generated/shop_small.simtrace",
);
const traffic = resolve(
  "../tests/fixtures/traces/generated/example_traffic.simtrace",
);
/**
 * The first and last columns of a canvas where the floor's strips are drawn (`PALETTE.strip`, 0xcbd5e1, within 6 per
 * channel), and its width, in canvas pixels; -1 for no strip. The canvas keeps its drawing buffer.
 */
const strips = (canvas: Locator) =>
  canvas.evaluate((source: HTMLCanvasElement) => {
    const copy = document.createElement("canvas");
    copy.width = source.width;
    copy.height = source.height;
    const context = copy.getContext("2d")!;
    context.drawImage(source, 0, 0);
    const { data } = context.getImageData(0, 0, copy.width, copy.height);
    let left = -1,
      right = -1;
    for (let i = 0; i < data.length; i += 4)
      if (Math.abs(data[i]! - 0xcb) <= 6 && Math.abs(data[i + 1]! - 0xd5) <= 6 && Math.abs(data[i + 2]! - 0xe1) <= 6) {
        const x = (i / 4) % copy.width;
        if (left < 0 || x < left) left = x;
        if (x > right) right = x;
      }
    return { left, right, width: copy.width };
  });
const csp =
  "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; object-src 'none'; base-uri 'none'";
test("production viewer loads, steps, seeks and presents under CSP", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/", async (route) => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      headers: { ...response.headers(), "content-security-policy": csp },
    });
  });
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(fixture);
  await expect(page.locator(".status")).toHaveText("paused");
  await expect(page.locator("output")).toContainText("activation");
  await page.getByRole("button", { name: "Next event", exact: true }).click();
  await expect(page.locator("output")).toContainText("seq 5");
  await page.getByRole("button", { name: "Next event", exact: true }).click();
  await expect(page.locator("output")).toContainText("seq 6");
  await page
    .getByRole("button", { name: "Previous event", exact: true })
    .click();
  await expect(page.locator("output")).toContainText("seq 5");
  await page.getByRole("button", { name: "Present", exact: true }).click();
  await expect(page.locator("main")).toHaveClass("presentation");
  await page
    .getByRole("button", { name: "Exit presentation", exact: true })
    .click();
  await page.locator("input[type=range]").fill("4");
  await expect(page.locator("output")).toContainText("t = 4");
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await page.waitForTimeout(250);
  // Span playback frames: rewriting the label during a press suppresses WebKit's click.
  await page.getByRole("button", { name: "Pause", exact: true }).click({delay: 100});
  await expect(page.locator(".status")).toHaveText("paused");
  expect(errors).toEqual([]);
});
test("exported HTML works from file without network requests", async ({
  page,
  context,
}, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(fixture);
  await expect(page.locator(".status")).toHaveText("paused");
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export HTML" }).click();
  const downloaded = await waiting;
  const path = testInfo.outputPath("recording.html");
  await downloaded.saveAs(path);
  await context.setOffline(true);
  const requests: string[] = [];
  page.on("request", (r) => {
    if (!r.url().startsWith("file:")) requests.push(r.url());
  });
  await page.goto(pathToFileURL(path).href);
  await expect(page.locator("output")).toContainText("t = 0");
  await page.getByRole("button", { name: "Next event", exact: true }).click();
  await expect(page.locator("output")).toContainText("seq 5");
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await page.waitForTimeout(250);
  await page.getByRole("button", { name: "Pause", exact: true }).click({delay: 100});
  await expect(page.getByRole("button", { name: "Play", exact: true })).toBeVisible();
  expect(requests).toEqual([]);
  expect(errors).toEqual([]);
});

test("format 1.2 KPI values respect duplicate times and hostile labels stay text", async ({
  page,
}) => {
  const dialogs: string[] = [];
  page.on("dialog", (dialog) => {
    dialogs.push(dialog.message());
    void dialog.dismiss();
  });
  await page.goto("/");
  await page
    .locator("input[type=file]")
    .setInputFiles(resolve("../tests/fixtures/traces/viewer/viewer.simtrace"));
  await expect(page.locator(".status")).toHaveText("paused");
  await page.getByRole("button", { name: "Next event", exact: true }).click();
  await expect(page.locator("output")).toContainText("seq 3");
  await page.getByText("Recorded KPIs", { exact: true }).click();
  await expect(page.locator(".tile strong").first()).toHaveText("0");
  await page.locator("input[type=range]").fill("5");
  await expect(page.locator("output")).toContainText("t = 5");
  await expect(page.locator(".tile strong").first()).toHaveText("3");
  expect(dialogs).toEqual([]);
  expect(await page.locator('img[src="x"]').count()).toBe(0);
});

test("playback updates stay outside React commits and paged inspection filters safely", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const root = window as unknown as Record<string, unknown>;
    root["studioCommits"] = 0;
    root["__REACT_DEVTOOLS_GLOBAL_HOOK__"] = {
      supportsFiber: true,
      inject: () => 1,
      onCommitFiberRoot: () => {
        root["studioCommits"] = Number(root["studioCommits"]) + 1;
      },
      onCommitFiberUnmount: () => {},
    };
  });
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(fixture);
  await expect(page.locator(".status")).toHaveText("paused");
  const before = await page.evaluate(
    () => (window as unknown as Record<string, unknown>)["studioCommits"],
  );
  expect(Number(before)).toBeGreaterThan(0);
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await page.waitForTimeout(10000);
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  expect(
    await page.evaluate(
      () => (window as unknown as Record<string, unknown>)["studioCommits"],
    ),
  ).toBe(before);
  await page.getByLabel("Event type", { exact: true }).fill("no.such.event");
  await page.getByLabel("Event type", { exact: true }).press("Tab");
  await expect(page.locator(".event-rows button")).toHaveCount(0);
});

test("preparation history stays inspect-only and KPI tiles identify recorded sample time", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .locator("input[type=file]")
    .setInputFiles(resolve("../tests/fixtures/traces/viewer/viewer.simtrace"));
  await expect(page.locator(".status")).toHaveText("paused");
  await page.locator("input[type=range]").fill("4");
  await expect(page.locator("footer output")).toContainText("t = 4");
  const before = await page.locator("footer output").textContent();
  await page.getByLabel("Event phase", { exact: true }).selectOption("prelude");
  await expect(page.locator(".event-rows button").first()).toBeVisible();
  await page.locator(".event-rows button").first().click();
  await expect(page.locator("footer output")).toHaveText(before!);
  await page.getByRole("tab", { name: "Recorded KPIs", exact: true }).click();
  await expect(page.locator(".sample-source").first()).toContainText(
    "Interpolated",
  );
  await page
    .getByRole("button", { name: "Previous event", exact: true })
    .click();
  await expect(page.locator(".sample-source").first()).toContainText(
    "Recorded · t = 0",
  );
});

test("retired selection keeps historical state separate from the live scene", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .locator("input[type=file]")
    .setInputFiles(resolve("../tests/fixtures/traces/viewer/viewer.simtrace"));
  await expect(page.locator(".status")).toHaveText("paused");
  await page
    .locator(".entities")
    .getByRole("button", { name: "second", exact: true })
    .click();
  await page.getByText("Entity schema", { exact: true }).click();
  await expect(page.locator("details").filter({ hasText: "Entity schema" })).toContainText("level");
  await page.locator("input[type=range]").fill("19.5");
  await expect(
    page.getByRole("heading", {
      name: "second · retired at this cursor",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByText("Last state before retirement", { exact: true }),
  ).toBeVisible();
  await expect(
    page
      .locator(".entities")
      .getByRole("button", { name: "second", exact: true }),
  ).toHaveCount(0);
  await page.locator("input[type=range]").fill("10");
  await expect(
    page.getByRole("heading", { name: "second", exact: true }),
  ).toBeVisible();
});

test("the Overview panel is docked with the Inspector, which stays the active tab", async ({ page }) => {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(resolve("../tests/fixtures/traces/generated/example_traffic.simtrace"));
  await expect(page.locator(".status")).toHaveText("paused");
  await expect(page.getByRole("tab", { name: "Overview", exact: true })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Inspector", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tab", { name: "Overview", exact: true })).toHaveAttribute("aria-selected", "false");
});

test("the map's legend is hidden until shown, takes its own room beside the map and is remembered", async ({ page }) => {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  const legend = page.locator(".map-legend");
  const toggle = page.getByRole("button", { name: "Legend", exact: true });
  const tab = page.getByRole("tab", { name: "Legend", exact: true });
  const scene = page.locator(".scene-host > canvas");
  await expect(legend).toBeHidden();
  await expect(tab).toHaveCount(0);
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  const alone = (await scene.boundingBox())!;
  await toggle.click();
  await expect(legend).toBeVisible();
  await expect(tab).toBeVisible();
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await expect(legend).toContainText("Its width is nominal");
  await expect(legend).toContainText("one rack is the two faces of one aisle");
  // a swatch is drawn: some pixel of the first one is not transparent
  const painted = await legend.locator("canvas").first().evaluate((canvas: HTMLCanvasElement) => {
    const data = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
    return data.some((value, i) => i % 4 === 3 && value > 0);
  });
  expect(painted).toBe(true);
  // a panel of its own right of the map: the scene's canvas narrows to make room, and nothing of it is covered
  await expect.poll(async () => (await scene.boundingBox())!.width).toBeLessThan(alone.width - 200);
  const box = (await legend.boundingBox())!;
  const canvas = (await scene.boundingBox())!;
  expect(box.x >= canvas.x + canvas.width, JSON.stringify({ legend: box, canvas })).toBe(true);
  // remembered across a reload, and hidden again by the legend's own button
  await page.reload();
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  await expect(legend).toBeVisible();
  await page.getByRole("button", { name: "Hide the legend", exact: true }).click();
  await expect(legend).toBeHidden();
  await expect(tab).toHaveCount(0);
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  // the focus goes back to the toolbar's toggle, a hidden legend holds no swatch, and the map has its room back
  await expect(toggle).toBeFocused();
  await expect(page.locator(".map-legend canvas")).toHaveCount(0);
  await expect(page.locator(".scene-host canvas")).toHaveCount(1);
  await expect.poll(async () => (await scene.boundingBox())!.width).toBeCloseTo(alone.width, 0);
  // Escape inside the legend hides it too
  await toggle.click();
  await legend.focus();
  await page.keyboard.press("Escape");
  await expect(legend).toBeHidden();
  await expect(toggle).toBeFocused();
  // and so does closing its tab, which the toolbar's toggle and a reload follow
  await toggle.click();
  await expect(legend).toBeVisible();
  await tab.hover();
  await tab.locator(".dv-default-tab-action").click();
  await expect(legend).toBeHidden();
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await page.reload();
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  await expect(legend).toBeHidden();
  await expect(tab).toHaveCount(0);
});

test("the map's legend refits a fitted map to the room it leaves, and keeps a map the user has moved", async ({ page }) => {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  const toggle = page.getByRole("button", { name: "Legend", exact: true });
  const scene = page.locator(".scene-host > canvas");
  // fitted when opened: the floor stands clear of both edges of the canvas
  const fitted = await strips(scene);
  expect(fitted.left, JSON.stringify(fitted)).toBeGreaterThan(20);
  expect(fitted.right, JSON.stringify(fitted)).toBeLessThan(fitted.width - 20);
  // the legend narrows the canvas, and the fitted map is fitted again to it: still clear of the right edge
  await toggle.click();
  await expect.poll(async () => (await strips(scene)).width).toBeLessThan(fitted.width - 200);
  await expect.poll(async () => {
    const now = await strips(scene);
    return now.width - now.right;
  }).toBeGreaterThan(20);
  // hidden again, the map is fitted to the whole canvas as at first
  await toggle.click();
  await expect.poll(async () => (await strips(scene)).width).toBe(fitted.width);
  await expect.poll(async () => strips(scene)).toEqual(fitted);
  // a map dragged 40 pixels to the right is not fitted again: the legend leaves its camera, and so its left side, alone
  const box = (await scene.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 40, box.y + box.height / 2, { steps: 4 });
  await page.mouse.up();
  const moved = await strips(scene);
  expect(Math.abs(moved.left - fitted.left - 40), JSON.stringify({ moved, fitted })).toBeLessThanOrEqual(1);
  await toggle.click();
  await expect.poll(async () => (await strips(scene)).width).toBeLessThan(fitted.width - 200);
  const narrowed = await strips(scene);
  expect(narrowed.left).toBe(moved.left);
  expect(narrowed.right).toBe(narrowed.width - 1);
});

/** Opens the traffic trace, fitted, and gives its canvas, its fitted strips and its centre. */
async function fittedScene(page: Page) {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  const scene = page.locator(".scene-host > canvas");
  const fitted = await strips(scene);
  const box = (await scene.boundingBox())!;
  return { scene, fitted, centre: { x: box.x + box.width / 2, y: box.y + box.height / 2 } };
}

/** The legend narrows the canvas, and a map still fitted is fitted again to it: clear of the right edge. */
async function expectRefitByLegend(page: Page, scene: Locator, fitted: { width: number }) {
  await page.getByRole("button", { name: "Legend", exact: true }).click();
  await expect.poll(async () => (await strips(scene)).width).toBeLessThan(fitted.width - 200);
  await expect.poll(async () => {
    const now = await strips(scene);
    return now.width - now.right;
  }).toBeGreaterThan(20);
}

test("a click that jitters a pixel is a selection, not a pan: the legend still refits the map", async ({ page }) => {
  const { scene, fitted, centre } = await fittedScene(page);
  await page.mouse.move(centre.x, centre.y);
  await page.mouse.down();
  await page.mouse.move(centre.x + 1, centre.y + 1);
  await page.mouse.up();
  expect(await strips(scene)).toEqual(fitted);
  await expectRefitByLegend(page, scene, fitted);
});

test("a wheel of no delta zooms by 1 and leaves the map fitted: the legend still refits it", async ({ page }) => {
  const { scene, fitted, centre } = await fittedScene(page);
  await scene.dispatchEvent("wheel", { deltaY: 0, clientX: centre.x, clientY: centre.y });
  expect(await strips(scene)).toEqual(fitted);
  await expectRefitByLegend(page, scene, fitted);
});

test("a wheel that zooms keeps the map's camera from the legend", async ({ page }) => {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  const toggle = page.getByRole("button", { name: "Legend", exact: true });
  const scene = page.locator(".scene-host > canvas");
  const fitted = await strips(scene);
  const box = (await scene.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  // a zoom out by about a third, about the centre
  await page.mouse.wheel(0, 200);
  await expect.poll(async () => (await strips(scene)).left).toBeGreaterThan(fitted.left + 20);
  const zoomed = await strips(scene);
  await toggle.click();
  await expect.poll(async () => (await strips(scene)).width).toBeLessThan(fitted.width - 200);
  const narrowed = await strips(scene);
  expect(narrowed.left, JSON.stringify({ narrowed, zoomed })).toBe(zoomed.left);
});

test("the Overview panel written while it was hidden shows the current frame when its tab is chosen", async ({ page }) => {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  await page.getByRole("button", { name: "Next event", exact: true }).click();
  await expect(page.locator("output")).toContainText("seq");
  await page.getByRole("tab", { name: "Overview", exact: true }).click();
  await expect(page.locator(".overview .ov-line").first()).toBeVisible();
  await expect(page.locator(".overview")).toContainText("AGV-1");
});

test("a seek into a recorded wait shows it in the detail and the Overview without playing through its start", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  // the corridor example recorded with seed 19: AGV-1 waits for AGV-2 from 121.54 s; the seek lands inside that wait
  await page.locator("input[type=range]").fill("128");
  await expect(page.locator("output")).toContainText("t = 128");
  expect((await page.locator(".status").textContent())?.trim()).toBe("paused"); // a seek, not playback
  await page.locator(".entities").getByRole("button", { name: "AGV-1", exact: true }).click();
  // the wait is recorded state: AGV-1's `wait` at the cursor, read without the event that opened it
  await expect(page.locator(".detail .detail-line").filter({ hasText: /^Blocked by/ })).toHaveText(/^Blocked by AGV-2/);
  await page.getByRole("tab", { name: "Overview", exact: true }).click();
  const trafficLine = page
    .locator(".overview .ov-section")
    .filter({ has: page.getByRole("heading", { name: "Traffic", exact: true }) })
    .locator("p");
  await expect(trafficLine).toHaveText(/^1 waiting/);
  // the requests nobody has taken (W64): the coordinator's recorded `requests` at the cursor
  await expect(page.locator(".overview .ov-request")).toHaveText(["request-3 · waiting for a vehicle", "request-4 · waiting for a vehicle"]);
  expect((await page.locator(".status").textContent())?.trim()).toBe("paused"); // still paused: nothing played since the seek
  expect(errors).toEqual([]);
});

test("a vehicle chosen in the entity list shows its readable detail, and the offline HTML of that trace opens from file", async ({
  page,
  context,
}, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(traffic);
  await expect(page.locator(".status")).toHaveText("paused");
  await page
    .locator(".entities")
    .getByRole("button", { name: "AGV-1", exact: true })
    .click();
  await expect(page.locator(".detail .detail-line").first()).toHaveText(/^AGV-1 /);
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export HTML" }).click();
  const path = testInfo.outputPath("traffic.html");
  await (await waiting).saveAs(path);
  await context.setOffline(true);
  const requests: string[] = [];
  const offline = await context.newPage();
  offline.on("request", (r) => {
    if (!r.url().startsWith("file:")) requests.push(r.url());
  });
  offline.on("pageerror", (e) => errors.push(e.message));
  await offline.goto(pathToFileURL(path).href);
  await expect(offline.locator("output")).toContainText("t = 0");
  await offline.getByRole("button", { name: "Next event", exact: true }).click();
  await expect(offline.locator("output")).toContainText("seq");
  await expect(offline.locator("canvas")).toHaveCount(1);
  // The player's selection shows the readable detail above its raw state view (spec section 5.8): click a buffer
  // where the canvas draws it, found by its fill colour (packages/scene/src/draw/palette.ts, buffer): one of the two
  // sinks, which hold no pallet (the sources are filled with the pallet colour).
  const buffer = await offline.locator("canvas").evaluate((source: HTMLCanvasElement) => {
    const copy = document.createElement("canvas");
    copy.width = source.width;
    copy.height = source.height;
    const context = copy.getContext("2d")!;
    context.drawImage(source, 0, 0);
    const { data } = context.getImageData(0, 0, copy.width, copy.height);
    const rect = source.getBoundingClientRect();
    for (let i = 0; i < data.length; i += 4)
      if (Math.abs(data[i]! - 0xfe) <= 4 && Math.abs(data[i + 1]! - 0xf3) <= 4 && Math.abs(data[i + 2]! - 0xc7) <= 4) {
        const x = (i / 4) % copy.width,
          y = Math.floor(i / 4 / copy.width);
        // a few pixels inside the first fill pixel met, row by row
        return { x: rect.left + ((x + 4) * rect.width) / copy.width, y: rect.top + ((y + 4) * rect.height) / copy.height };
      }
    return null;
  });
  expect(buffer).not.toBeNull();
  await offline.mouse.click(buffer!.x, buffer!.y);
  await expect(offline.locator("#detail .detail-line").first()).toHaveText(/^(?:West|East)-In · buffer$/);
  // the player's legend (D1): hidden until its button shows it, drawn under the player's CSP, in a column right of the
  // map, which narrows to make room for it
  await expect(offline.locator("#legend")).toBeHidden();
  const map = offline.locator("#stage > canvas");
  const alone = (await map.boundingBox())!;
  await offline.getByRole("button", { name: "Legend", exact: true }).click();
  await expect(offline.locator("#legend")).toContainText("one rack is the two faces of one aisle");
  await expect(offline.locator("#legend canvas").first()).toBeVisible();
  await expect.poll(async () => (await map.boundingBox())!.width).toBeLessThan(alone.width - 200);
  // the fitted map is fitted again to the narrower canvas: the legend hides nothing of it
  await expect.poll(async () => {
    const now = await strips(map);
    return now.width - now.right;
  }).toBeGreaterThan(20);
  const column = (await offline.locator("#legend").boundingBox())!,
    narrowed = (await map.boundingBox())!;
  expect(column.x >= narrowed.x + narrowed.width, JSON.stringify({ legend: column, map: narrowed })).toBe(true);
  await offline.getByRole("button", { name: "Legend", exact: true }).click();
  await expect(offline.locator("#legend")).toBeHidden();
  await expect(offline.locator("canvas")).toHaveCount(1);
  await expect.poll(async () => (await map.boundingBox())!.width).toBeCloseTo(alone.width, 0);
  expect(requests).toEqual([]);
  expect(errors).toEqual([]);
});

test("the rack of the components example reads the same after a seek back to the start and forward again", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(resolve("../tests/fixtures/traces/generated/example_components.simtrace"));
  await expect(page.locator(".status")).toHaveText("paused");
  const seek = async (t: number): Promise<void> => {
    await page.locator("input[type=range]").fill(String(t));
    await expect(page.locator("output")).toContainText(`t = ${t.toLocaleString("en-US")}`);
  };
  const overview = page.locator(".overview");
  const rackLine = overview.locator('.ov-line[data-id="Rack"]');
  const detailLine = page.locator(".detail .detail-line").nth(1);
  // the rack is full at 1340 s: its line and its detail are read there
  await seek(1340);
  await page.locator(".entities").getByRole("button", { name: "Rack", exact: true }).click();
  await expect(detailLine).toHaveText(/^Occupied /);
  const detailThen = await detailLine.textContent();
  await page.getByRole("tab", { name: "Overview", exact: true }).click();
  // one line for each facility of the example: three chargers, three parking areas, the rack, the staging area, the dock and the line
  const facilities = overview.locator(".ov-section").filter({ has: page.getByRole("heading", { name: "Facilities", exact: true }) });
  await expect(facilities.locator(".ov-line")).toHaveCount(10);
  await expect(rackLine).toContainText("Rack · 23 / 24 occupied");
  const lineThen = await rackLine.textContent();
  // at the start the rack is empty; after the seek forward again it reads as before
  await seek(0);
  await expect(rackLine).toContainText("Rack · 0 / 24 occupied");
  await page.getByRole("tab", { name: "Inspector", exact: true }).click();
  await expect(detailLine).toHaveText(/^Occupied 0 of 24/);
  await seek(1340);
  await expect(detailLine).toHaveText(detailThen!);
  await page.getByRole("tab", { name: "Overview", exact: true }).click();
  await expect(rackLine).toHaveText(lineThen!);
  expect(errors).toEqual([]);
});
