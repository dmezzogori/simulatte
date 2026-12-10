// The render harness: one fixture frame drawn by the scene at a fixed size, for the screenshots of
// harness/render.mjs. Query parameters: frame, scale, x, y, select, labels, panel (1: the Overview panel beside the
// canvas, with default options), detail (an id: its click detail beside the canvas; a ref re-renders it for that id
// and selects it in the scene), then (a second fixture: once the page is ready, `globalThis.renderThen()` renders the
// scene, the panel and the detail again with it, and sets the title to "then"), legend (`panel`: the viewer's map
// legend shown as the viewer places it, a panel of 320 px right of the scene, which narrows by that much; `beside`:
// shown beside the canvas, at its full height).
// Unknown parameters are ignored.
import { Scene, describe, overview, renderDetail } from "@simulatte/scene";
import type { PreparedFrame } from "@simulatte/playback";
import { createOverviewPanel, renderOverview } from "../apps/viewer/src/overview-panel";
import { createMapLegend } from "../apps/viewer/src/map-legend";

const WIDTH = 1200;
const HEIGHT = 500;
/** The width of the viewer's Legend panel (`LEGEND_WIDTH` in apps/viewer/src/controller.ts). */
const LEGEND_PANEL = 320;
// the map's fixtures, and the frozen frame of a 0.18.0 recording (`corridor-wait-0.18.0`)
const fixtures = import.meta.glob(["../fixtures/map/*.json", "../fixtures/frozen/*.json"], {
  eager: true,
  import: "default",
}) as Record<string, Pick<PreparedFrame, "time" | "cursor" | "state" | "initialState" | "layout">>;

function number(params: URLSearchParams, name: string): number | null {
  const raw = params.get(name);
  if (raw === null || raw === "") return null;
  const value = Number(raw);
  if (!Number.isFinite(value)) throw new Error(`the parameter ${name} is not a number: ${raw}`);
  return value;
}

/** The fixture `name` as the frame a viewer prepares at its cursor. */
function frameOf(name: string): PreparedFrame {
  const file = fixtures[`../fixtures/map/${name}.json`] ?? fixtures[`../fixtures/frozen/${name}.json`];
  if (!file) throw new Error(`no fixture named "${name}"`);
  return {
    ...file,
    mode: "continuous",
    catalog: {},
    kpis: {},
    diagnostics: [],
    crossedEvents: [],
    crossingsComplete: true,
  };
}

/** What is written again for a second frame: the panel and the detail, when they are mounted. */
const refreshers: ((frame: PreparedFrame) => void)[] = [];

async function main(): Promise<void> {
  const params = new URLSearchParams(location.search);
  const frame = frameOf(params.get("frame") ?? "");
  const legend = params.get("legend");
  // the viewer's Legend panel takes its room from the scene
  const width = legend === "panel" ? WIDTH - LEGEND_PANEL : WIDTH;
  const scene = new Scene();
  scene.decorativeTransfers = false;
  scene.labels = params.get("labels") !== "0";
  await scene.init(document.getElementById("host")!, width, HEIGHT);
  scene.render(frame); // the first render fits the camera
  const scale = number(params, "scale");
  if (scale !== null) {
    // the centre defaults to the centre of the fit
    const fit = scene.camera;
    const x = number(params, "x") ?? (width / 2 - fit.x) / fit.scale;
    const y = number(params, "y") ?? (fit.y - HEIGHT / 2) / fit.scale;
    scene.camera = { x: width / 2 - x * scale, y: HEIGHT / 2 + y * scale, scale };
  }
  const select = params.get("select");
  if (select) scene.select(select);
  if (params.get("panel") === "1") await mountPanel(scene, frame);
  const detail = params.get("detail");
  if (detail) await mountDetail(scene, frame, detail);
  if (legend === "panel" || legend === "beside") await mountLegend(scene, legend);
  const then = params.get("then");
  if (then) {
    const second = frameOf(then);
    (globalThis as unknown as { renderThen: () => void }).renderThen = () => {
      scene.render(second);
      for (const refresh of refreshers) refresh(second);
      document.title = "then";
    };
  }
  document.title = "ready";
}

/** The Overview panel beside the canvas, as the viewer wires it: a click selects the id in the scene and centres on it. */
async function mountPanel(scene: Scene, first: PreparedFrame): Promise<void> {
  await import("../apps/viewer/src/style.css");
  const panel = createOverviewPanel(() => refresh());
  panel.element.id = "overview";
  panel.element.style.cssText = `position:absolute;left:${WIDTH + 10}px;top:0;width:420px;height:${HEIGHT}px;background:#fff`;
  document.body.append(panel.element);
  let frame = first;
  const refresh = (next?: PreparedFrame): void => {
    if (next) frame = next;
    const map = scene.map;
    renderOverview(panel.body, map ? overview(map, panel.options(), frame.state) : null, (id) => {
      scene.select(id);
      scene.focus(id);
    });
  };
  refresh();
  refreshers.push(refresh);
}

/** The click detail of `id` beside the canvas, as the viewer wires it: a ref selects its id in the scene and shows its detail. */
async function mountDetail(scene: Scene, frame: PreparedFrame, id: string): Promise<void> {
  await import("../apps/viewer/src/style.css");
  const root = document.createElement("div");
  root.id = "detail";
  root.className = "inspector panel-padding";
  root.style.cssText = `position:absolute;left:${WIDTH + 10}px;top:0;width:420px;height:${HEIGHT}px;background:#fff`;
  document.body.append(root);
  let current = { frame, target: id };
  const show = (target: string): void => {
    current = { ...current, target };
    const map = scene.map;
    const lines = map ? describe(map, current.frame.state, target) : null;
    scene.select(target);
    if (lines) renderDetail(root, lines, (next) => {
      scene.focus(next);
      show(next);
    });
    else root.textContent = `No detail for ${target}`;
  };
  show(id);
  refreshers.push((next) => {
    current = { ...current, frame: next };
    show(current.target);
  });
}

/**
 * The viewer's map legend, shown (in memory, nothing remembered): as the viewer places it, a panel right of the
 * narrowed scene at the scene's height, or beside the canvas at its full height.
 */
async function mountLegend(scene: Scene, where: "panel" | "beside"): Promise<void> {
  await import("../apps/viewer/src/style.css");
  const legend = createMapLegend(() => {}, null);
  legend.show(true);
  legend.setMap(!!scene.map);
  legend.element.style.cssText =
    where === "panel"
      ? `position:absolute;left:${WIDTH - LEGEND_PANEL}px;top:0;width:${LEGEND_PANEL}px;height:${HEIGHT}px`
      : `position:absolute;left:${WIDTH + 10}px;top:0;width:${LEGEND_PANEL}px;height:auto`;
  document.body.append(legend.element);
}

main().catch((error: unknown) => {
  document.title = "error";
  document.body.append(String(error));
});
