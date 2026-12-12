import type { Graphics } from "pixi.js";

// The map's drawing functions on a 2D canvas: the subset of Pixi's `Graphics` they call (`poly`, `rect`, `circle`,
// `moveTo`, `lineTo`, `arc`, `fill`, `stroke`), with Pixi's rule for a path: `fill` then `stroke` (or the reverse) with
// no shape between them paint the same shapes. The legend draws its swatches through it, so that a swatch is drawn by
// the same code as the map and cannot drift from it. It needs no `Path2D`: each shape is replayed on the context.

/** The part of a `CanvasRenderingContext2D` the pen uses (a test passes a recorder). */
export type PenContext = Pick<
  CanvasRenderingContext2D,
  | "beginPath"
  | "moveTo"
  | "lineTo"
  | "arc"
  | "rect"
  | "closePath"
  | "fill"
  | "stroke"
  | "fillStyle"
  | "strokeStyle"
  | "lineWidth"
  | "lineCap"
  | "lineJoin"
>;

type Step = readonly ["M" | "L", number, number] | readonly ["A", number, number, number, number, number, boolean];
/** One shape of a path: a closed polygon, a rectangle, a circle or an open line. Each is painted on its own, as Pixi does. */
type Shape =
  | { kind: "poly"; points: readonly number[] }
  | { kind: "rect"; x: number; y: number; w: number; h: number }
  | { kind: "circle"; x: number; y: number; r: number }
  | { kind: "line"; steps: Step[] };

interface FillStyle {
  color?: number;
  alpha?: number;
}
interface StrokeStyle extends FillStyle {
  width?: number;
  cap?: CanvasLineCap;
  join?: CanvasLineJoin;
}

/** A colour of the palette (`0xrrggbb`) with an alpha, as CSS. */
export const cssColour = (colour: number, alpha = 1): string =>
  `rgb(${(colour >> 16) & 255} ${(colour >> 8) & 255} ${colour & 255}${alpha < 1 ? ` / ${alpha}` : ""})`;

export class CanvasPen {
  #shapes: Shape[] = [];
  #line: Step[] | null = null;
  /** The shapes the last fill or stroke painted, and which it was: the other one paints them again. */
  #last: { action: "fill" | "stroke"; shapes: Shape[] } | null = null;
  constructor(readonly context: PenContext) {}

  /** This pen where the drawing functions want a `Graphics`. */
  get graphics(): Graphics {
    return this as unknown as Graphics;
  }

  poly(points: readonly number[]): this {
    return this.#add({ kind: "poly", points: [...points] });
  }
  rect(x: number, y: number, w: number, h: number): this {
    return this.#add({ kind: "rect", x, y, w, h });
  }
  circle(x: number, y: number, r: number): this {
    return this.#add({ kind: "circle", x, y, r });
  }
  moveTo(x: number, y: number): this {
    this.#line = [["M", x, y]];
    return this.#add({ kind: "line", steps: this.#line });
  }
  lineTo(x: number, y: number): this {
    if (!this.#line) return this.moveTo(x, y);
    this.#line.push(["L", x, y]);
    return this;
  }
  arc(x: number, y: number, radius: number, start: number, end: number, counterclockwise = false): this {
    if (!this.#line) {
      this.#line = [];
      this.#add({ kind: "line", steps: this.#line });
    }
    this.#line.push(["A", x, y, radius, start, end, counterclockwise]);
    return this;
  }
  fill(style: number | FillStyle): this {
    const { color = 0, alpha = 1 } = typeof style === "number" ? { color: style } : style;
    const shapes = this.#take("fill"),
      g = this.context;
    g.fillStyle = cssColour(color, alpha);
    for (const shape of shapes) {
      this.#trace(shape);
      g.fill();
    }
    return this;
  }
  stroke(style: StrokeStyle): this {
    const shapes = this.#take("stroke"),
      g = this.context;
    g.strokeStyle = cssColour(style.color ?? 0, style.alpha ?? 1);
    g.lineWidth = style.width ?? 1;
    g.lineCap = style.cap ?? "butt";
    g.lineJoin = style.join ?? "miter";
    for (const shape of shapes) {
      this.#trace(shape);
      g.stroke();
    }
    return this;
  }

  #add(shape: Shape): this {
    if (shape.kind !== "line") this.#line = null;
    this.#shapes.push(shape);
    return this;
  }
  /** The shapes a fill or stroke paints: those drawn since the last one, else (Pixi's rule) those the other one painted. */
  #take(action: "fill" | "stroke"): Shape[] {
    const shapes = this.#shapes.length === 0 && this.#last && this.#last.action !== action ? this.#last.shapes : this.#shapes;
    this.#last = { action, shapes };
    this.#shapes = [];
    this.#line = null;
    return shapes;
  }
  #trace(shape: Shape): void {
    const g = this.context;
    g.beginPath();
    switch (shape.kind) {
      case "poly":
        for (let i = 0; i + 1 < shape.points.length; i += 2)
          if (i === 0) g.moveTo(shape.points[0]!, shape.points[1]!);
          else g.lineTo(shape.points[i]!, shape.points[i + 1]!);
        g.closePath();
        break;
      case "rect":
        g.rect(shape.x, shape.y, shape.w, shape.h);
        break;
      case "circle":
        g.arc(shape.x, shape.y, shape.r, 0, 2 * Math.PI);
        break;
      case "line":
        for (const step of shape.steps)
          if (step[0] === "A") g.arc(step[1], step[2], step[3], step[4], step[5], step[6]);
          else if (step[0] === "M") g.moveTo(step[1], step[2]);
          else g.lineTo(step[1], step[2]);
        break;
    }
  }
}
