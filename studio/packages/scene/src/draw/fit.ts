import type { Projection } from "../project";
import { onMap, type MapCamera } from "./pick";

/** Pixels kept around the map when it is fitted: a facility symbol moved clear of its bay, with its name. */
const FIT_MARGIN_PX = 64;

/**
 * The camera that fits a projection on a canvas of `width` by `height` pixels, as `Scene.fit` sets it; null when
 * there is nothing to fit. On a map the placed glyphs drawn on it and the floor are fitted with a margin in pixels;
 * without one, the placed glyphs with a margin in metres. `custom` says whether a renderer is registered for a kind.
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
  // On a map, symbols and their texts are a fixed number of pixels: the margin is in pixels.
  const scale = map
    ? Math.min(
        Math.max(width - 2 * FIT_MARGIN_PX, 1) / (maxX - minX + 1),
        Math.max(height - 2 * FIT_MARGIN_PX, 1) / (maxY - minY + 1),
        120,
      )
    : Math.min(width / (maxX - minX + 4), height / (maxY - minY + 4), 120);
  return {
    x: width / 2 - ((minX + maxX) / 2) * scale,
    y: height / 2 + ((minY + maxY) / 2) * scale,
    scale,
  };
}
