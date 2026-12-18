// This extension replaces dynamic function generation; the player does not permit unsafe-eval.
import "pixi.js/unsafe-eval";
import { Application, CanvasTextMetrics, Container, Graphics, Text, TextStyle } from "pixi.js";
import type { PreparedFrame } from "@simulatte/playback";
import {
  Projector,
  TransferTrails,
  type TransferTrail,
  type Glyph,
  type Projection,
  type Point,
} from "./project";
import { OUTLINED, detailAt, floorMarksAt, staticGeneration, type Detail, type FacilityItem, type MapModel, type MapNode } from "./map/model";
import { drawFloor, drawGrid } from "./draw/floor";
import { drawNode } from "./draw/node";
import { PALETTE } from "./draw/palette";
import { SCALE_BAR_TEXT, drawScaleBar } from "./draw/scale-bar";
import { DRAWN, boundToSprite, drawBayLines, drawFacility, facilityBox, lineMark, type FacilityBox } from "./draw/facility";
import { MapLabelCache, onCanvas, textColour, vehicleLabels } from "./draw/map-labels";
import { lineHeight } from "./draw/labels";
import { fitCamera } from "./draw/fit";
import { drawOutlinedFill, drawOutlinedFrame, drawYardMark, outlinedSignature, truckBox } from "./draw/holders";
import { LABEL, drawVehicle, vehicleFrame } from "./draw/vehicle";
import { onMap, pickMap } from "./draw/pick";
import { drawHeld, drawWaitLine } from "./draw/traffic";
import { TRAIL_ALPHA, drawTrail } from "./draw/trail";
import {
  drawOverlay,
  drawRouteAhead,
  outlineBays,
  outlineFacility,
  type OverlayContext,
} from "./draw/overlay";
import { focusPoint, overlayFor, ownerOf, strongHolds } from "./map/overlay";
export { Projector, equipment, type Projection, type Glyph } from "./project";
export { motionProgress, motionSpeed } from "./motion";
export {
  detailAt,
  floorMarksAt,
  holderOf,
  OUTLINED,
  positionPoint,
  staticGeneration,
  SYMBOL_PX,
  type Detail,
  type DockShape,
  type FacilityItem,
  type FacilityKind,
  type Fill,
  type LineBatch,
  type LineShape,
  type MapModel,
  type MissionRef,
  type RackShape,
  type Route,
  type Shape,
  type Shown,
  type StagingShape,
  type TrafficSummary,
  type TruckItem,
  type VehicleItem,
  type Wait,
  type WaitLine,
} from "./map/model";
export { overlayFor, type Overlay } from "./map/overlay";
export {
  overview,
  type Overview,
  type OverviewGroup,
  type OverviewLine,
  type OverviewList,
  type OverviewOptions,
} from "./map/overview";
export { describe, type DetailLine } from "./map/describe";
export {
  orderAtDock,
  orderBrief,
  orderOfArea,
  orderProgress,
  ordersOfDock,
  punctuality,
  stageWords,
  type OrderItem,
  type Shipping,
  type YardTruck,
} from "./map/shipping";
export { renderDetail } from "./map/detail-view";
// the map's legend: its entries, and its DOM, whose swatches the map's drawing functions draw on a 2D canvas
export { legendSections, SWATCH_PX, type LegendEntry, type LegendSection, type Swatch, type SwatchLabel } from "./draw/legend";
export { drawSwatch, renderLegend } from "./map/legend-view";
export { CanvasPen, cssColour, type PenContext } from "./draw/canvas-pen";
export { scaleBar } from "./draw/scale-bar";
export { PALETTE } from "./draw/palette";
// a truck and an empty dock as the map draws them, for a legend
export { drawBracket, drawTruck, drawYardMark, YARD_MARK_PX } from "./draw/holders";
export { lineMark };
export interface Camera {
  x: number;
  y: number;
  scale: number;
}
export type TrustedRenderer = (
  graphics: Graphics,
  glyph: Glyph,
  scale: number,
) => void;
export interface EditorPointer {
  phase: 'start' | 'move' | 'end' | 'cancel'; point: Point; id: string | null; shift: boolean;
}
/** The kinds of the map's facilities (a `warehouse` of an older recording is not one: a map skips it, `UNPLACEABLE` in `draw/pick.ts`). */
const FACILITIES = new Set(["buffer", "parking_area", "charging_station"]);
/**
 * Pixels beyond the canvas within which a vehicle's label is placed: the drawing margin of a vehicle (200 by 100)
 * plus a label beside it, up to 32 bold characters (about 250 px), or above or below a large vehicle at true size.
 */
const LABEL_MARGIN_PX = { x: 480, y: 220 };
// Viewer, editor and export scenes can coexist. Pixi's boolean destroy(true)
// also clears global pools; only the last scene may release shared resources.
let liveScenes = 0;
/** Scenes constructed and not yet disposed; disposal-accounting tests read it. */
export const liveSceneCount = (): number => liveScenes;
export class Scene {
  constructor() {liveScenes++;}
  readonly #renderers = new Map<string, TrustedRenderer>();
  /** Only application code can install a renderer; recording data never supplies executable code. */
  registerRenderer(kind: string, renderer: TrustedRenderer): () => void {
    this.#renderers.set(kind, renderer);
    return () => {
      if (this.#renderers.get(kind) === renderer) this.#renderers.delete(kind);
    };
  }
  readonly app = new Application();
  readonly #world = new Container();
  readonly #graphics = new Graphics();
  readonly #background = new Graphics();
  /** Screen space, above the world: the scale bar. */
  readonly #scaleBar = new Container();
  readonly #scaleBarGraphics = new Graphics();
  #scaleBarText: Text | null = null;
  /** World space, above the scale bar: the decorative trails of a map. */
  readonly #front = new Graphics();
  /** The projection comes from a frame with a layout: the scale bar is drawn. */
  #layout = false;
  /** False hides every text: labels, node ids and the length of the scale bar. */
  labels = true;
  readonly #transfers = new TransferTrails();
  #trails: readonly TransferTrail[] = [];
  #transferClock = 0;
  #activeWall = 0;
  #wall = 0;
  #playing = false;
  setPlaying(playing: boolean): void {
    const now = performance.now();
    if (this.#playing) this.#activeWall += Math.max(0, now - this.#wall);
    this.#wall = now;
    this.#playing = playing;
  }
  resetTransfers(): void {
    this.#transfers.reset();
    this.#trails = [];
  }
  #staticSignature = "";
  decorativeTransfers =
    typeof matchMedia !== "function" ||
    !matchMedia("(prefers-reduced-motion: reduce)").matches;
  readonly #labels = new Container();
  readonly #texts = new Map<string, Text>();
  #projection: Projection | null = null;
  #projector: Projector | null = null;
  #selected: string | null = null;
  #camera: Camera = { x: 0, y: 0, scale: 50 };
  #disposed = false;
  #lost = false;
  #resize: ResizeObserver | null = null;
  /** The element the canvas fills when it follows its host's size (`init` without a width), else null. */
  #host: HTMLElement | null = null;
  /** The camera is the fit's: set by `fit`, cleared by a pan, a zoom, a focus or a camera set from outside. */
  #fitted = false;
  /** A refit asked for by `refit`, made again at the next resize of the canvas if the view is still fitted. */
  #refit = false;
  /** Identifies the last `refit`, so that the frames it asked for drop only its own mark. */
  #refitToken = 0;
  #cleanup: (() => void)[] = [];
  onSelect: ((id: string | null) => void) | null = null;
  onEditorPointer: ((event: EditorPointer) => boolean) | null = null;
  /** The map of the last projection; null without a layout or a network. */
  get map(): MapModel | null {
    return this.#projection?.map ?? null;
  }
  screenToWorld(x: number, y: number): Point {
    return {x: (x - this.#camera.x) / this.#camera.scale, y: -(y - this.#camera.y) / this.#camera.scale};
  }
  /** Static editor projections reuse rendering/camera controls without a playback clock. */
  renderProjection(projection: Projection): void {
    if (this.#disposed) return;
    const first = this.#projection === null;
    this.#projection = projection;
    this.#layout = false;
    if (first) this.fit(); else this.draw();
  }
  onError: ((message: string) => void) | null = null;
  get canvas(): HTMLCanvasElement {
    return this.app.canvas;
  }
  get camera(): Camera {
    return { ...this.#camera };
  }
  set camera(value: Camera) {
    if (
      ![value.x, value.y, value.scale].every(Number.isFinite) ||
      value.scale <= 0
    )
      throw new RangeError("Invalid camera");
    this.#camera = { ...value };
    this.#fitted = false;
    this.draw();
  }
  async init(
    host: HTMLElement,
    width?: number,
    height?: number,
  ): Promise<void> {
    await this.app.init({
      width: width ?? host.clientWidth,
      height: height ?? host.clientHeight,
      background: PALETTE.background,
      antialias: true,
      autoStart: false,
      sharedTicker: false,
      preference: "webgl",
      resolution: 1,
      preserveDrawingBuffer: true,
    });
    if (this.#disposed) {
      this.app.destroy({removeView: true, releaseGlobalResources: liveScenes === 0}, { children: true, texture: true });
      return;
    }
    this.app.stage.addChild(this.#world, this.#scaleBar, this.#front);
    this.#scaleBar.addChild(this.#scaleBarGraphics);
    this.#world.addChild(this.#background, this.#graphics, this.#labels);
    host.append(this.canvas);
    this.canvas.setAttribute(
      "aria-label",
      "Simulation scene. Use Fit, zoom and focus controls to navigate.",
    );
    this.canvas.tabIndex = 0;
    const listen = <K extends keyof HTMLElementEventMap>(
      name: K,
      fn: (event: HTMLElementEventMap[K]) => void,
      options?: AddEventListenerOptions,
    ) => {
      this.canvas.addEventListener(name, fn, options);
      this.#cleanup.push(() => this.canvas.removeEventListener(name, fn));
    };
    // `drag` is the last pointer position the camera was panned to; `origin` where the pointer went down
    let drag: Point | null = null,
      origin: Point | null = null,
      moved = false;
    let editing = false;
    const editorEvent = (phase: EditorPointer['phase'], e: PointerEvent): boolean => {
      const rect = this.canvas.getBoundingClientRect(), x = e.clientX - rect.left, y = e.clientY - rect.top;
      return this.onEditorPointer?.({phase, point: this.screenToWorld(x, y), id: phase === 'start' ? this.pick(x, y) : null, shift: e.shiftKey}) ?? false;
    };
    listen("pointerdown", (e) => {
      if (e.button !== 0 && this.onEditorPointer) return;
      editing = editorEvent('start', e);
      drag = editing ? null : { x: e.clientX, y: e.clientY };
      origin = drag;
      moved = false;
      this.canvas.setPointerCapture(e.pointerId);
    });
    listen("pointermove", (e) => {
      if (editing) {editorEvent('move', e); return;}
      if (!drag || !origin) return;
      // a press that has not left a 2 pixel dead zone is a click, whatever the jitter: it pans nothing, so a fitted
      // view stays fitted and the selection it makes leaves the camera alone
      if (!moved) {
        if (Math.abs(e.clientX - origin.x) + Math.abs(e.clientY - origin.y) <= 2) return;
        moved = true;
      }
      this.pan(e.clientX - drag.x, e.clientY - drag.y);
      drag = { x: e.clientX, y: e.clientY };
    });
    listen("pointerup", (e) => {
      if (editing) {editorEvent('end', e); editing = false; return;}
      if (drag && !moved) {
        const rect = this.canvas.getBoundingClientRect();
        this.onSelect?.(this.pick(e.clientX - rect.left, e.clientY - rect.top));
      }
      drag = null;
    });
    listen("pointercancel", (e) => {
      if (editing) editorEvent('cancel', e);
      editing = false;
      drag = null;
    });
    listen(
      "wheel",
      (e) => {
        e.preventDefault();
        const rect = this.canvas.getBoundingClientRect();
        this.zoom(
          Math.exp(-e.deltaY * 0.002),
          e.clientX - rect.left,
          e.clientY - rect.top,
        );
      },
      { passive: false },
    );
    listen("keydown", (e) => {
      if (e.key === "ArrowLeft") this.pan(30, 0);
      else if (e.key === "ArrowRight") this.pan(-30, 0);
      else if (e.key === "ArrowUp") this.pan(0, 30);
      else if (e.key === "ArrowDown") this.pan(0, -30);
      else if (e.key === "+") this.zoom(1.2);
      else if (e.key === "-") this.zoom(1 / 1.2);
      else if (e.key === "Escape") this.onSelect?.(null);
      else return;
      e.preventDefault();
    });
    const lost = (e: Event) => {
      e.preventDefault();
      this.#lost = true;
      this.onError?.("Graphics context lost. Waiting for restoration.");
    };
    const restored = () => {
      this.#lost = false;
      this.#staticSignature = "";
      this.draw();
    };
    this.canvas.addEventListener("webglcontextlost", lost);
    this.canvas.addEventListener("webglcontextrestored", restored);
    this.#cleanup.push(() => {
      this.canvas.removeEventListener("webglcontextlost", lost);
      this.canvas.removeEventListener("webglcontextrestored", restored);
    });
    if (width === undefined) {
      this.#host = host;
      this.#resize = new ResizeObserver(() => {
        if (host.clientWidth && host.clientHeight) {
          this.app.renderer.resize(host.clientWidth, host.clientHeight);
          if (this.#refit && this.#fitted) this.fit();
          else this.draw();
          this.#refit = false;
        }
      });
      this.#resize.observe(host);
    }
  }
  render(
    frame: PreparedFrame,
    options: {
      transferClock?: number;
      transferLifetime?: number;
      resetTransfers?: boolean;
    } = {},
  ): void {
    if (this.#disposed) return;
    const start = performance.now();
    if (!this.#projector)
      this.#projector = new Projector(frame.initialState ?? frame.state);
    const first = !this.#projection;
    this.#projection = this.#projector.project(frame);
    this.#layout = !this.#projection.fallback;
    if (options.transferClock === undefined) this.setPlaying(this.#playing);
    if (options.resetTransfers) this.resetTransfers();
    this.#transferClock = options.transferClock ?? this.#activeWall;
    this.#trails = this.#transfers.update(
      frame,
      this.#projection,
      this.#transferClock,
      options.transferLifetime ?? 200,
    );
    if (first) this.fit();
    else this.draw();
    performance.measure("simulatte.scene", {
      start,
      duration: performance.now() - start,
    });
    performance.clearMeasures("simulatte.scene");
  }
  select(id: string | null): void {
    this.#selected = id;
    this.draw();
  }
  fit(): void {
    const camera = this.#projection
      ? fitCamera(
          this.#projection,
          this.app.screen.width,
          this.app.screen.height,
          (kind) => this.#renderers.has(kind),
        )
      : null;
    if (!camera) return;
    this.#camera = camera;
    this.#fitted = true;
    this.#refit = false;
    this.draw();
  }
  /** Whether the camera is the fit's: nothing has panned, zoomed or focused the view since `fit`. */
  get fitted(): boolean {
    return this.#fitted;
  }
  /**
   * Fits a fitted view again, at the canvas's size now, for a change of the room around the canvas (the map's legend
   * shown or hidden); a view panned, zoomed or focused since its fit is kept. When the canvas follows its host, its size
   * is read from the host first, and the fit is made again at the host's next resize, for a layout that settles later.
   */
  refit(): void {
    if (!this.#fitted || this.#disposed) return;
    const host = this.#host;
    if (host?.clientWidth && host.clientHeight && this.app.renderer)
      this.app.renderer.resize(host.clientWidth, host.clientHeight);
    this.fit();
    this.#refit = this.#host !== null;
    if (this.#refit) {
      // the mark outlives the toggle that set it only if the layout settles later: dropped after two frames, so that a
      // toggle that does not resize the host leaves no mark for a later resize to find
      const token = ++this.#refitToken;
      const frames = globalThis.requestAnimationFrame?.bind(globalThis);
      frames?.(() =>
        frames(() => {
          if (this.#refitToken === token) this.#refit = false;
        }),
      );
    }
  }
  /** Centres on an element: on a map, a vehicle or a facility where its symbol is drawn. */
  focus(id: string): void {
    const map = this.#projection?.map ?? null;
    const point = (map && focusPoint(map, id, this.#camera.scale)) ?? this.#projection?.glyphs.find((g) => g.id === id);
    if (point) {
      this.#fitted = false;
      this.#camera.x = this.app.screen.width / 2 - point.x * this.#camera.scale;
      this.#camera.y =
        this.app.screen.height / 2 + point.y * this.#camera.scale;
      this.draw();
    }
  }
  pan(dx: number, dy: number): void {
    if (dx || dy) this.#fitted = false;
    this.#camera.x += dx;
    this.#camera.y += dy;
    this.draw();
  }
  zoom(
    factor: number,
    x = this.app.screen.width / 2,
    y = this.app.screen.height / 2,
  ): void {
    const scale = Math.max(2, Math.min(400, this.#camera.scale * factor)),
      ratio = scale / this.#camera.scale;
    // a zoom that leaves the scale as it is (a wheel of no delta, the clamp reached) changes nothing, and a fitted view
    // stays fitted
    if (ratio === 1) return;
    this.#fitted = false;
    this.#camera = {
      x: x - (x - this.#camera.x) * ratio,
      y: y - (y - this.#camera.y) * ratio,
      scale,
    };
    this.draw();
  }
  private pick(x: number, y: number): string | null {
    const point = this.screenToWorld(x, y);
    const map = this.#projection?.map;
    if (map)
      return pickMap(map, this.#projection!.glyphs, this.#camera, x, y, (kind) => this.#renderers.has(kind));
    for (const g of [...(this.#projection?.glyphs ?? [])].reverse()) {
      const dx = point.x - g.x,
        dy = point.y - g.y,
        c = Math.cos(g.rotation),
        s = Math.sin(g.rotation);
      if (
        Math.abs(dx * c + dy * s) <= Math.max(g.width / 2, 0.15) &&
        Math.abs(-dx * s + dy * c) <= Math.max(g.depth / 2, 0.15)
      )
        return g.id;
    }
    return null;
  }
  private draw(): void {
    if (this.#disposed || this.#lost || !this.#projection || !this.app.renderer)
      return;
    const { x, y, scale } = this.#camera;
    this.#world.position.set(x, y);
    this.#world.scale.set(scale, -scale);
    this.#labels.visible = this.labels;
    this.#front.clear();
    this.#drawScaleBar(scale);
    const map = this.#projection.map;
    if (map) {
      this.#drawMap(map);
      this.app.render();
      return;
    }
    const signature = JSON.stringify([
      this.#camera,
      this.app.screen.width,
      this.app.screen.height,
      this.#projection.links,
      this.#projection.ports,
    ]);
    const g = this.#background;
    if (signature !== this.#staticSignature) {
      this.#staticSignature = signature;
      g.clear();
      const spacing = 10 ** Math.ceil(Math.log10(35 / scale));
      const left = -x / scale,
        right = (this.app.screen.width - x) / scale,
        bottom = (y - this.app.screen.height) / scale,
        top = y / scale;
      for (
        let gx = Math.ceil(left / spacing) * spacing;
        gx <= right;
        gx += spacing
      )
        g.moveTo(gx, bottom).lineTo(gx, top);
      for (
        let gy = Math.ceil(bottom / spacing) * spacing;
        gy <= top;
        gy += spacing
      )
        g.moveTo(left, gy).lineTo(right, gy);
      g.stroke({ color: 0xe7eae3, width: 1 / scale });
      for (const [a, b] of this.#projection.links) {
        g.moveTo(a.x, a.y)
          .lineTo(b.x, b.y)
          .stroke({ color: 0xc4ccc3, width: 2 / scale });
        const angle = Math.atan2(b.y - a.y, b.x - a.x),
          mx = (a.x + b.x) / 2,
          my = (a.y + b.y) / 2,
          size = 6 / scale;
        g.moveTo(
          mx - size * Math.cos(angle - 0.5),
          my - size * Math.sin(angle - 0.5),
        )
          .lineTo(mx, my)
          .lineTo(
            mx - size * Math.cos(angle + 0.5),
            my - size * Math.sin(angle + 0.5),
          )
          .stroke({ color: 0x89958b, width: 1.5 / scale });
      }
      for (const port of this.#projection.ports)
        g.circle(port.x, port.y, 3 / scale).fill(0x52695c);
    }
    const dynamic = this.#graphics;
    dynamic.clear();
    if (this.decorativeTransfers)
      for (const trail of this.#trails) {
        const dx = trail.to.x - trail.from.x,
          dy = trail.to.y - trail.from.y,
          length = Math.hypot(dx, dy),
          dash = 6 / scale;
        for (let d = 0; d < length; d += dash * 2) {
          const stop = Math.min(length, d + dash);
          dynamic
            .moveTo(
              trail.from.x + (dx * d) / length,
              trail.from.y + (dy * d) / length,
            )
            .lineTo(
              trail.from.x + (dx * stop) / length,
              trail.from.y + (dy * stop) / length,
            );
        }
        dynamic.stroke({
          color: 0x668471,
          width: 2 / scale,
          alpha:
            0.35 *
            Math.max(
              0,
              1 - (this.#transferClock - trail.born) / trail.lifetime,
            ),
        });
      }
    const visible = new Set<string>();
    for (const item of this.#projection.glyphs) {
      const sx = x + item.x * scale,
        sy = y - item.y * scale;
      if (
        sx < -200 ||
        sy < -100 ||
        sx > this.app.screen.width + 200 ||
        sy > this.app.screen.height + 100
      )
        continue;
      this.glyph(dynamic, item, scale);
      if (
        scale > 20 &&
        item.kind !== "job" &&
        (item.kind !== "node" || item.id === this.#selected)
      ) {
        visible.add(item.id);
        let text = this.#texts.get(item.id);
        if (!text) {
          text = new Text({
            text: "",
            style: { fontFamily: "system-ui", fontSize: 12, fill: 0x303d36 },
          });
          text.anchor.set(0.5, 0);
          this.#texts.set(item.id, text);
          this.#labels.addChild(text);
        }
        text.text = `${item.label.slice(0, 160)}${item.queue ? " · " + item.queue + " queued" : ""}${item.badge ? "\n" + item.badge : ""}${item.diagnostic ? "\n" + item.diagnostic : ""}`;
        text.position.set(item.x, item.y - item.depth / 2 - 0.12);
        text.scale.set(1 / scale, -1 / scale);
        text.visible = true;
      }
    }
    for (const [id, text] of this.#texts)
      if (!visible.has(id)) {
        text.destroy();
        this.#texts.delete(id);
      }
    this.app.render();
  }
  /** A glyph is drawn on a map unless its kind has no placement; a registered renderer still wins (`onMap`). */
  #onMap(glyph: Glyph): boolean {
    return onMap(glyph, (kind) => this.#renderers.has(kind));
  }
  #drawScaleBar(scale: number): void {
    this.#scaleBar.visible = this.#layout;
    if (!this.#layout) return;
    if (!this.#scaleBarText) {
      this.#scaleBarText = new Text({ text: "", style: SCALE_BAR_TEXT });
      this.#scaleBarText.anchor.set(0.5, 1);
      this.#scaleBar.addChild(this.#scaleBarText);
    }
    this.#scaleBarText.visible = this.labels;
    drawScaleBar(this.#scaleBarGraphics, this.#scaleBarText, scale, this.app.screen.height);
  }
  /** Draws the map's layers, bottom to top. */
  #drawMap(map: MapModel): void {
    const projection = this.#projection!;
    const { x, y, scale } = this.#camera,
      width = this.app.screen.width,
      height = this.app.screen.height,
      detail = detailAt(map, scale),
      marks = floorMarksAt(map, scale);
    // The facilities drawn as sprites, and among them the outlined kinds (rack, staging area, dock).
    const custom = (kind: string): boolean => this.#renderers.has(kind);
    const spriteFacilities = map.facilities.filter((f) => !custom(f.kind) && DRAWN.has(f.kind)),
      outlinedItems = spriteFacilities.filter((f) => OUTLINED.has(f.kind));
    // Static: the grid, the floor and the frames of the outlined kinds. `held` changes with the frame and is not part
    // of it. The frames enter the signature by the count of builds of the static geometry (`staticGeneration`), the
    // ids of the outlined items and the sizes of their docks, which that count does not see, and the merge factor of each
    // rack, never by their geometry: it costs the same for 2,000 slots as for none.
    const signature = JSON.stringify([
      "map",
      this.#camera,
      width,
      height,
      detail,
      marks,
      map.strips.map((s) => [s.a.x, s.a.y, s.b.x, s.b.y, s.width, s.oneWay]),
      staticGeneration(map),
      outlinedSignature(outlinedItems, scale),
    ]);
    const nodesById = new Map(map.nodes.map((n) => [n.id, n]));
    if (signature !== this.#staticSignature) {
      this.#staticSignature = signature;
      this.#background.clear();
      drawGrid(this.#background, scale, {
        left: -x / scale,
        right: (width - x) / scale,
        bottom: (y - height) / scale,
        top: y / scale,
      });
      drawFloor(this.#background, map.strips, scale, detail, marks);
      for (const item of outlinedItems) drawOutlinedFrame(this.#background, item, scale, detail, nodesById);
    }
    const onScreen = (p: { x: number; y: number }): boolean => {
      const sx = x + p.x * scale,
        sy = y - p.y * scale;
      return sx >= -200 && sy >= -100 && sx <= width + 200 && sy <= height + 100;
    };
    // Vehicles and facilities of the map model are drawn as sprites unless a renderer is registered for their kind;
    // the others (a vehicle without a position, in the unplaced row, a facility of a kind without a sprite) keep their
    // glyph. A part of another item (the stand of a production line) has no glyph of its own.
    const spriteVehicles = custom("agv") ? [] : map.vehicles,
      sprites = new Set([
        ...spriteVehicles.map((v) => v.id),
        ...spriteFacilities.map((f) => f.id),
        ...map.parts.map((part) => part.id),
      ]),
      covered = boundToSprite(spriteFacilities);
    const glyphs = projection.glyphs.filter((g) => this.#onMap(g) && !sprites.has(g.id) && onScreen(g));
    const facilities = glyphs.filter((g) => FACILITIES.has(g.kind)),
      vehicles = glyphs.filter((g) => g.kind === "agv"),
      nodes = glyphs.filter((g) => g.kind === "node"),
      generic = glyphs.filter((g) => !FACILITIES.has(g.kind) && g.kind !== "agv" && g.kind !== "node");
    const dynamic = this.#graphics;
    dynamic.clear();
    // The held tint, under everything but the floor; what the selected vehicle holds, or the selected segment, node
    // or zone, in the stronger tint.
    const overlay = overlayFor(map, this.#selected);
    drawHeld(dynamic, map, scale, detail, strongHolds(map, this.#selected, overlay));
    // the selected element and the related ones carry a selection outline, their labels outside it
    // (a truck or a line's stand is outlined as its dock or line, which are what the map draws)
    const outlined = new Set(overlay ? [this.#selected!, ownerOf(map, this.#selected!)?.id ?? "", ...overlay.related] : []);
    const visible = new Set<string>();
    const label = (item: Glyph): void => {
      if (scale > 20 && item.kind !== "job" && (item.kind !== "node" || item.id === this.#selected))
        this.#text(
          visible,
          item.id,
          `${item.label.slice(0, 160)}${item.queue ? " · " + item.queue + " queued" : ""}${item.badge ? "\n" + item.badge : ""}${item.diagnostic ? "\n" + item.diagnostic : ""}`,
          item.x,
          item.y - item.depth / 2 - 0.12,
          PALETTE.text,
        );
    };
    const boxes = spriteFacilities.map((facility) => facilityBox(facility, map, nodesById, scale, detail));
    // an outlined item is large: any part of its box on the canvas counts
    const reaches = (box: FacilityBox): boolean => {
      const r = Math.hypot(box.hw, box.hh) * scale + 200,
        sx = x + box.x * scale,
        sy = y - box.y * scale;
      return sx >= -r && sy >= -r && sx <= width + r && sy <= height + r;
    };
    // Outlined kinds: fills, trucks and selection outlines (their frames are in the static layer), above the held
    // tint and below the other facilities.
    spriteFacilities.forEach((facility, i) => {
      const box = boxes[i]!;
      if (!OUTLINED.has(facility.kind) || !reaches(box)) return;
      if (outlined.has(facility.id)) outlineFacility(dynamic, box, scale);
      const truck = facility.shape?.kind === "dock" ? facility.shape.truck : null;
      if (truck && outlined.has(truck.id))
        outlineFacility(dynamic, { ...truckBox(facility), mark: { x: facility.x, y: facility.y }, markSize: 0, holds: false }, scale);
      drawOutlinedFill(dynamic, facility, scale, detail, nodesById);
    });
    for (const item of facilities) {
      this.glyph(dynamic, item, scale);
      label(item);
    }
    // bay lines can be long (a buffer beside its node): they are not culled
    spriteFacilities.forEach((facility, i) => drawBayLines(dynamic, facility, boxes[i]!, nodesById, scale));
    // the small kinds, parking areas and charging stations; their texts are placed with the others below
    for (const [i, facility] of spriteFacilities.entries()) {
      const box = boxes[i]!;
      if (OUTLINED.has(facility.kind) || !onScreen(box)) continue;
      if (outlined.has(facility.id)) outlineFacility(dynamic, box, scale);
      drawFacility(dynamic, facility, box, nodesById, scale, detail);
      if (outlined.has(facility.id)) outlineBays(dynamic, facility, nodesById, scale, detail);
    }
    for (const port of projection.ports) dynamic.circle(port.x, port.y, 3 / scale).fill(PALETTE.port);
    if (this.#renderers.has("node"))
      for (const item of nodes) {
        this.glyph(dynamic, item, scale);
        label(item);
      }
    else
      for (const node of map.nodes) {
        const selected = node.id === this.#selected;
        if ((detail !== "true" && !selected) || !onScreen(node)) continue;
        // a node bound to a facility is drawn as its bay or inside it; its id stays
        if (selected || !covered.has(node.id)) drawNode(dynamic, node, scale, selected);
      }
    // Facility names and counts and node ids yield to one another and to the facilities' boxes (`draw/map-labels.ts`):
    // placed over the whole map for this scale, kept while their inputs are unchanged, and drawn when on the canvas.
    if (this.labels) {
      const labelled: readonly MapNode[] = this.#renderers.has("node")
        ? []
        : marks
          ? map.nodes
          : map.nodes.filter((node) => node.id === this.#selected);
      const texts = this.#mapLabels.place({
        map,
        scale,
        detail,
        facilities: spriteFacilities,
        boxes,
        nodesById,
        selected: this.#selected,
        outlined,
        nodes: labelled,
        measure: this.#measure,
      });
      for (const text of texts)
        if (onCanvas(text, this.#camera, width, height)) {
          // a text marking a late order (a dock's or staging area's count, the yard's) is amber, as its mark is
          this.#text(visible, text.key, text.content, text.x, text.y, textColour(text), {
            anchorY: text.anchorY,
            bold: text.bold,
          });
          // the yard's truck, left of its text at true-size level
          if (text.mark) drawYardMark(dynamic, text.mark, scale, text.late);
        }
    }
    const context: OverlayContext = {
      map,
      scale,
      detail,
      boxes: new Map([
        ...spriteFacilities.map((facility, i): [string, FacilityBox] => [facility.id, boxes[i]!]),
        // a truck is drawn inside its dock: a flow to or from it is drawn to its box
        ...spriteFacilities.flatMap((facility): [string, FacilityBox][] =>
          facility.shape?.kind === "dock" && facility.shape.truck
            ? [[facility.shape.truck.id, { ...truckBox(facility), mark: { x: facility.x, y: facility.y }, markSize: 0, holds: false }]]
            : [],
        ),
      ]),
    };
    if (overlay) drawRouteAhead(dynamic, overlay, this.#selected!, context);
    for (const item of [...generic, ...vehicles]) {
      this.glyph(dynamic, item, scale);
      label(item);
    }
    for (const vehicle of spriteVehicles)
      if (onScreen(vehicleFrame(vehicle, scale, detail))) drawVehicle(dynamic, vehicle, scale, detail);
    // Vehicle labels are placed on every frame after the map's texts, against them, the facilities' boxes and one
    // another (`vehicleLabels`); the map's placement is not changed by them. A label keeps the place it held on the
    // previous frame while that place is free; the memory is dropped when the level of detail changes (the places
    // above and below swap order) and holds only the vehicles labelled on this frame. The vehicles labelled are those
    // within a wider margin than those drawn, as a label beside its vehicle reaches further than the vehicle.
    if (this.labels) {
      if (detail !== this.#heldDetail) {
        this.#held = new Map();
        this.#heldDetail = detail;
      }
      const labelled = spriteVehicles.filter((vehicle) => {
        const frame = vehicleFrame(vehicle, scale, detail),
          sx = x + frame.x * scale,
          sy = y - frame.y * scale;
        return sx >= -LABEL_MARGIN_PX.x && sy >= -LABEL_MARGIN_PX.y && sx <= width + LABEL_MARGIN_PX.x && sy <= height + LABEL_MARGIN_PX.y;
      });
      const shown = new Map(labelled.map((vehicle) => [vehicle.id, vehicle.shown]));
      const texts = vehicleLabels(
        { scale, detail, vehicles: labelled, selected: this.#selected, outlined, measure: this.#measure, held: this.#held },
        this.#mapLabels.field,
      );
      this.#held = new Map(texts.map((text) => [text.vehicle, text.candidate]));
      for (const text of texts) {
        const box = { ...text, width: this.#measure(text.content, true, 12), height: lineHeight(12) };
        if (onCanvas(box, this.#camera, width, height))
          this.#text(visible, text.key, text.content, text.x, text.y, LABEL[shown.get(text.vehicle)!], {
            anchorY: text.anchorY,
            bold: true,
          });
      }
    }
    // Wait lines; the selected vehicle's is drawn thicker with the overlay.
    for (const line of map.waitLines)
      if (!overlay?.waitLine || line.agv !== overlay.waitLine.agv) drawWaitLine(dynamic, line, map, scale, detail);
    if (overlay) drawOverlay(dynamic, overlay, this.#selected!, context);
    for (const [id, text] of this.#texts)
      if (!visible.has(id)) {
        text.destroy();
        this.#texts.delete(id);
      }
    this.#front.position.set(x, y);
    this.#front.scale.set(scale, -scale);
    if (this.decorativeTransfers) this.#drawTrails(this.#front, scale);
  }
  /**
   * A label centred on a point of the world, of fixed pixel size: below it, or above it with `anchorY` 1. Keys not
   * added to `visible` are removed.
   */
  #text(
    visible: Set<string>,
    id: string,
    content: string,
    x: number,
    y: number,
    fill: number,
    options: { anchorY?: number; bold?: boolean; size?: number } = {},
  ): void {
    visible.add(id);
    let text = this.#texts.get(id);
    if (!text) {
      text = new Text({
        text: "",
        style: {
          fontFamily: "system-ui",
          fontSize: options.size ?? 12,
          fontWeight: options.bold ? "600" : "normal",
          fill,
        },
      });
      this.#texts.set(id, text);
      this.#labels.addChild(text);
    }
    // the side of a facility's texts and the colour of a vehicle's label change with the level and the state;
    // a style is changed only when it differs
    text.anchor.set(0.5, options.anchorY ?? 0);
    if (text.style.fill !== fill) text.style.fill = fill;
    text.text = content;
    text.position.set(x, y);
    text.scale.set(1 / this.#camera.scale, -1 / this.#camera.scale);
    text.visible = true;
  }
  readonly #mapLabels = new MapLabelCache();
  /** The place each vehicle's label took on the last frame drawn, at the level of detail `#heldDetail`. */
  #held: ReadonlyMap<string, number> = new Map();
  #heldDetail: Detail | null = null;
  readonly #widths = new Map<string, number>();
  readonly #styles = new Map<string, TextStyle>();
  /** The width of a text as `#text` draws it, cached by weight, size and content. */
  readonly #measure = (content: string, bold: boolean, size: number): number => {
    const key = `${bold ? "b" : "n"}${size}\u0000${content}`;
    let width = this.#widths.get(key);
    if (width === undefined) {
      const styleKey = `${bold ? "b" : "n"}${size}`;
      let style = this.#styles.get(styleKey);
      if (!style) {
        style = new TextStyle({ fontFamily: "system-ui", fontSize: size, fontWeight: bold ? "600" : "normal" });
        this.#styles.set(styleKey, style);
      }
      width = CanvasTextMetrics.measureText(content, style).width;
      if (this.#widths.size >= 4096) this.#widths.clear();
      this.#widths.set(key, width);
    }
    return width;
  };
  /** The decorative trails of a map, as the scene draws them without one. */
  #drawTrails(g: Graphics, scale: number): void {
    for (const trail of this.#trails)
      drawTrail(g, trail.from, trail.to, scale, TRAIL_ALPHA * Math.max(0, 1 - (this.#transferClock - trail.born) / trail.lifetime));
  }
  private glyph(g: Graphics, item: Glyph, scale: number): void {
    const custom = this.#renderers.get(item.kind);
    if (custom) {
      custom(g, item, scale);
      return;
    }
    const c = Math.cos(item.rotation),
      s = Math.sin(item.rotation),
      corners = [
        [-1, -1],
        [1, -1],
        [1, 1],
        [-1, 1],
      ].map(([dx, dy]) => ({
        x: item.x + ((dx! * item.width) / 2) * c - ((dy! * item.depth) / 2) * s,
        y: item.y + ((dx! * item.width) / 2) * s + ((dy! * item.depth) / 2) * c,
      }));
    if (item.kind === "node" || item.kind === "job" || item.shape === "circle")
      g.circle(item.x, item.y, Math.max(item.width / 2, 2 / scale));
    else if (item.shape === "diamond")
      g.poly([
        item.x,
        item.y + item.depth / 2,
        item.x + item.width / 2,
        item.y,
        item.x,
        item.y - item.depth / 2,
        item.x - item.width / 2,
        item.y,
      ]);
    else g.poly(corners.flatMap((p) => [p.x, p.y]));
    g.fill(item.color).stroke({
      color: item.id === this.#selected ? 0x315b4b : 0x89958b,
      width: (item.id === this.#selected ? 3 : 1) / scale,
    });
    if (item.kind === "server" && item.status === "Processing")
      g.circle(
        item.x + item.width * 0.32,
        item.y + item.depth * 0.28,
        3 / scale,
      ).fill(0x456f4d);
  }
  dispose(): void {
    if (this.#disposed) return;
    this.#disposed = true;
    liveScenes--;
    this.#resize?.disconnect();
    this.#cleanup.forEach((fn) => fn());
    if (this.app.renderer)
      this.app.destroy({removeView: true, releaseGlobalResources: liveScenes === 0}, { children: true, texture: true });
    this.#texts.clear();
  }
}
