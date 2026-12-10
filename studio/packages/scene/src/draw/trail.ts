import type { Graphics } from "pixi.js";
import type { Point } from "../project";
import { PALETTE } from "./palette";

/** Pixels of a dash of a trail, and of the gap after it. */
const TRAIL_DASH_PX = 6;
/** The opacity of a new trail; it fades to none over its lifetime. */
export const TRAIL_ALPHA = 0.35;
/** Pixels across a trail. */
const TRAIL_PX = 2;

/**
 * A decorative trail of a map (a job's move from one piece of equipment to the next): dashes from `from` to `to`, in
 * `PALETTE.trail` at `alpha`, which fades with the trail's age.
 */
export function drawTrail(g: Graphics, from: Point, to: Point, scale: number, alpha: number): void {
  const dx = to.x - from.x,
    dy = to.y - from.y,
    length = Math.hypot(dx, dy),
    dash = TRAIL_DASH_PX / scale;
  for (let d = 0; d < length; d += dash * 2) {
    const stop = Math.min(length, d + dash);
    g.moveTo(from.x + (dx * d) / length, from.y + (dy * d) / length).lineTo(
      from.x + (dx * stop) / length,
      from.y + (dy * stop) / length,
    );
  }
  g.stroke({ color: PALETTE.trail, width: TRAIL_PX / scale, alpha });
}
