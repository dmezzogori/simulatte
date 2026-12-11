import type { Projection } from "../project";
import { DRAWN } from "./facility";
import { yardReach } from "./map-labels";
import { onMap, type MapCamera } from "./pick";

/** Pixels kept around the map when it is fitted: a facility symbol moved clear of its bay, with its name. */
export const FIT_MARGIN_PX = 64;
/** Pixels kept between the yard's text and the canvas's edge when the margin is widened for it. */
const YARD_EDGE_PX = 8;
/**
 * The most of the canvas's width (or height) a margin widened for the yard takes: a narrow canvas keeps room inside. A
 * half holds the widest text kept room for (`yardReserve`, about 322 pixels past the docks by the estimate) whole on a
 * canvas 660 pixels wide or wider, and `yard · 2 trucks · 2 past appointment` on one 640 pixels wide.
 */
export const YARD_MARGIN_SHARE = 1 / 2;

/**
 * The camera that fits a projection on a canvas of `width` by `height` pixels, as `Scene.fit` sets it; null when
 * there is nothing to fit. On a map the placed glyphs drawn on it and the floor are fitted with a margin in pixels;
 * without one, the placed glyphs with a margin in metres. `custom` says whether a renderer is registered for a kind.
 * On a map with a yard (W100) the margin on a side is widened to hold the widest yard text in its first place beyond
 * the docks (`yardReach`), `YARD_EDGE_PX` clear of the edge, so that the fitted view cuts no text the yard shows at a
 * later frame; the widened margin is at most `YARD_MARGIN_SHARE` of the canvas, so a narrow canvas may cut the text but
 * keeps the map. Nothing is measured with the host's fonts: the fitted camera is the same on every host.
 */
export function fitCamera(
  projection: Projection,
  width: number,
  height: number,
  custom: (kind: string) => boolean = () => false,
): MapCamera | null {
  const map = projection.map ?? null;
  const glyphs = projection.glyphs.filter((g) => !g.unplaced && (!map || onMap(g, custom)));
  if (!glyphs.length && !map?.strips.length) return null;
  let minX = Infinity,
    maxX = -Infinity,
    minY = Infinity,
    maxY = -Infinity;
  for (const glyph of glyphs) {
    const radius = Math.hypot(glyph.width, glyph.depth) / 2;
    minX = Math.min(minX, glyph.x - radius);
    maxX = Math.max(maxX, glyph.x + radius);
    minY = Math.min(minY, glyph.y - radius);
    maxY = Math.max(maxY, glyph.y + radius);
  }
  if (map)
    for (const strip of map.strips)
      for (const end of [strip.a, strip.b]) {
        minX = Math.min(minX, end.x - strip.width / 2);
        maxX = Math.max(maxX, end.x + strip.width / 2);
        minY = Math.min(minY, end.y - strip.width / 2);
        maxY = Math.max(maxY, end.y + strip.width / 2);
      }
  if (!map) {
    const scale = Math.min(width / (maxX - minX + 4), height / (maxY - minY + 4), 120);
    return { x: width / 2 - ((minX + maxX) / 2) * scale, y: height / 2 + ((minY + maxY) / 2) * scale, scale };
  }
  // On a map, symbols and their texts are a fixed number of pixels: the margin is in pixels. The docks' end lies
  // within the fitted bounds, so a margin as wide as the yard's text reaches past it holds the text.
  const margin = { left: FIT_MARGIN_PX, right: FIT_MARGIN_PX, top: FIT_MARGIN_PX, bottom: FIT_MARGIN_PX };
  const docks = map.facilities.filter((f) => f.shape?.kind === "dock" && DRAWN.has(f.kind) && !custom(f.kind));
  const yard = yardReach(map, docks, new Map(map.nodes.map((n) => [n.id, n])));
  if (yard)
    for (const side of ["left", "right", "top", "bottom"] as const) {
      const most = YARD_MARGIN_SHARE * (side === "left" || side === "right" ? width : height);
      if (yard[side] > 0) margin[side] = Math.max(margin[side], Math.min(yard[side] + YARD_EDGE_PX, most));
    }
  const inner = { width: width - margin.left - margin.right, height: height - margin.top - margin.bottom };
  const scale = Math.min(
    Math.max(inner.width, 1) / (maxX - minX + 1),
    Math.max(inner.height, 1) / (maxY - minY + 1),
    120,
  );
  return {
    x: margin.left + inner.width / 2 - ((minX + maxX) / 2) * scale,
    y: margin.top + inner.height / 2 + ((minY + maxY) / 2) * scale,
    scale,
  };
}
