import { describe, expect, it } from "vitest";
import { CanvasPen, cssColour, type PenContext } from "../src/draw/canvas-pen";
import { LEGEND_RACK, legendSections, type LegendEntry } from "../src/draw/legend";
import { drawSwatch } from "../src/map/legend-view";
import { PALETTE } from "../src/draw/palette";

// The map's legend (D1): its entries, its swatches drawn by the map's own functions through `CanvasPen`, and the
// pen's rule for a path, which is Pixi's.

/** A 2D context that records each painted path: its commands, how it was painted and with which style. */
class Recording {
  readonly painted: { kind: "fill" | "stroke"; style: string; width: number; path: (string | number)[][] }[] = [];
  readonly calls: (string | number)[][] = [];
  #path: (string | number)[][] = [];
  fillStyle = "";
  strokeStyle = "";
  lineWidth = 1;
  lineCap: CanvasLineCap = "butt";
  lineJoin: CanvasLineJoin = "miter";
  font = "";
  textAlign: CanvasTextAlign = "start";
  textBaseline: CanvasTextBaseline = "alphabetic";
  beginPath(): void {
    this.#path = [];
  }
  moveTo(x: number, y: number): void {
    this.#path.push(["M", x, y]);
  }
  lineTo(x: number, y: number): void {
    this.#path.push(["L", x, y]);
  }
  arc(x: number, y: number, r: number, a0: number, a1: number): void {
    this.#path.push(["A", x, y, r, a0, a1]);
  }
  rect(x: number, y: number, w: number, h: number): void {
    this.#path.push(["R", x, y, w, h]);
  }
  closePath(): void {
    this.#path.push(["Z"]);
  }
  fill(): void {
    this.painted.push({ kind: "fill", style: this.fillStyle, width: 0, path: this.#path });
  }
  stroke(): void {
    this.painted.push({ kind: "stroke", style: this.strokeStyle, width: this.lineWidth, path: this.#path });
  }
  setTransform(...m: number[]): void {
    this.calls.push(["setTransform", ...m]);
  }
  fillText(text: string, x: number, y: number): void {
    this.calls.push(["fillText", text, x, y, this.textAlign]);
  }
}
const context = (r: Recording): PenContext => r as unknown as PenContext;

/** Every entry of the legend of a recording with a map. */
const ENTRIES: LegendEntry[] = legendSections(true).flatMap((s) => [...s.entries]);
const entry = (id: string): LegendEntry => ENTRIES.find((e) => e.id === id)!;
/** What the swatch of `id` paints, in metres. */
function paint(id: string): Recording {
  const r = new Recording(),
    swatch = entry(id).swatch;
  swatch.draw(new CanvasPen(context(r)).graphics, swatch.scale);
  return r;
}

describe("the pen", () => {
  it("paints a shape filled and then stroked, as Pixi does, and each shape of a path on its own", () => {
    const r = new Recording();
    new CanvasPen(context(r)).graphics
      .poly([0, 0, 1, 0, 1, 1])
      .rect(2, 2, 1, 1)
      .fill({ color: 0x92400e, alpha: 0.5 })
      .stroke({ color: 0xffffff, width: 2, cap: "round" });
    expect(r.painted.map((p) => [p.kind, p.style, p.path.length])).toEqual([
      ["fill", "rgb(146 64 14 / 0.5)", 4],
      ["fill", "rgb(146 64 14 / 0.5)", 1],
      ["stroke", "rgb(255 255 255)", 4],
      ["stroke", "rgb(255 255 255)", 1],
    ]);
    expect(r.lineCap).toBe("round");
  });
  it("starts a new path after a paint: a second fill with no shape paints nothing", () => {
    const r = new Recording();
    const g = new CanvasPen(context(r)).graphics;
    g.circle(0, 0, 1).fill(0x000000).fill(0xffffff);
    g.moveTo(0, 0).lineTo(1, 0).moveTo(0, 1).lineTo(1, 1).stroke({ color: 0x2563eb, width: 1 });
    expect(r.painted.map((p) => [p.kind, p.path])).toEqual([
      ["fill", [["A", 0, 0, 1, 0, 2 * Math.PI]]],
      ["stroke", [["M", 0, 0], ["L", 1, 0]]],
      ["stroke", [["M", 0, 1], ["L", 1, 1]]],
    ]);
  });
  it("writes a palette colour as CSS", () => {
    expect(cssColour(0x2563eb)).toBe("rgb(37 99 235)");
    expect(cssColour(0x2563eb, 0.3)).toBe("rgb(37 99 235 / 0.3)");
  });
});

describe("the legend's entries", () => {
  it("cover the warehouse first (the rack's rule), then the vehicles, pallets, traffic and the trail, for a recording with a map", () => {
    expect(legendSections(true).map((s) => s.title)).toEqual(["Warehouse", "Vehicles", "Pallets", "Traffic", "Scene"]);
    expect(ENTRIES.map((e) => e.id)).toEqual([
      "rack",
      "truck",
      "dock",
      "yard",
      "moving",
      "working",
      "waiting",
      "idle",
      "charging",
      "stranded",
      "loaded",
      "fleets",
      "pallet",
      "reserved",
      "lane",
      "held",
      "wait",
      "trail",
    ]);
  });
  it("hold the trail alone without a map", () => {
    expect(legendSections(false).flatMap((s) => s.entries.map((e) => e.id))).toEqual(["trail"]);
  });
  it("say the rack's rule (D1): its two faces, its levels as rows, level 0 by the aisle", () => {
    const text = entry("rack").text;
    expect(text).toContain("one rack is the two faces of one aisle");
    expect(text).toContain("a band's rows are the rack's levels side by side, level 0 (the floor) by the aisle");
    expect(entry("lane").text).toContain("Its width is nominal");
    expect(text).toContain("over all its levels and both faces, so the two bands of a group show the same fill");
    expect(entry("truck").text).toContain(
      "In a plant the trailer fills by the order the truck serves, the pallets loaded over those the order requires, so a truck about to leave looks full",
    );
    expect(entry("truck").text).toContain("otherwise by the pallets in its bed over its capacity");
    expect(entry("truck").text).toContain("An amber count at a dock names an order past its deadline, and one at a staging area marks that it holds such an order");
    expect(entry("yard").text).toContain("then `· K late` for those whose order is past its deadline: the text and its truck are then amber");
    expect(entry("moving").text).toContain("waiting for service or waiting to charge");
    expect(entry("fleets").text).toContain("the colours repeat after six fleets");
  });
});

describe("the swatches", () => {
  const palette = new Set<string>();
  for (const value of Object.values(PALETTE))
    for (const colour of Array.isArray(value) ? value : [value])
      if (typeof colour === "number" && colour > 1)
        for (const alpha of [1, PALETTE.heldAlpha, PALETTE.heldSelectedAlpha, 0.35, 0.4, 0.6]) palette.add(cssColour(colour, alpha));

  it("paint every entry, in colours of the palette only", () => {
    for (const e of ENTRIES) {
      const r = paint(e.id);
      expect(r.painted.length, e.id).toBeGreaterThan(0);
      for (const p of r.painted) expect(palette.has(p.style), `${e.id}: ${p.style}`).toBe(true);
    }
  });

  it("draw the vehicle states in their colours and the six fleet stripes in order", () => {
    expect(paint("moving").painted[0]!.style).toBe(cssColour(PALETTE.moving));
    expect(paint("waiting").painted[0]!.style).toBe(cssColour(PALETTE.waiting));
    expect(paint("charging").painted[0]!.style).toBe(cssColour(PALETTE.charging));
    expect(paint("loaded").painted.some((p) => p.style === cssColour(PALETTE.pallet))).toBe(true);
    const stripes = paint("fleets").painted.filter((p) => p.kind === "fill" && PALETTE.fleets.some((c) => cssColour(c) === p.style));
    expect(stripes.map((p) => p.style)).toEqual(PALETTE.fleets.map((c) => cssColour(c)));
  });

  it("draw a pallet filled and a reservation outlined in the pallet colour", () => {
    const brown = cssColour(PALETTE.pallet);
    expect(paint("pallet").painted.some((p) => p.kind === "fill" && p.style === brown)).toBe(true);
    const reserved = paint("reserved").painted;
    expect(reserved.some((p) => p.kind === "fill" && p.style === brown)).toBe(false);
    expect(reserved.some((p) => p.kind === "stroke" && p.style === brown)).toBe(true);
  });

  it("draw the held floor and the wait line in their colours", () => {
    expect(paint("held").painted.some((p) => p.style === cssColour(PALETTE.held, PALETTE.heldAlpha))).toBe(true);
    expect(paint("wait").painted.some((p) => p.kind === "stroke" && p.style === cssColour(PALETTE.waitLine))).toBe(true);
  });

  it("draw a truck at a dock in violet and an empty dock as its bracket alone", () => {
    expect(paint("truck").painted.map((p) => p.style)).toEqual(
      expect.arrayContaining([cssColour(PALETTE.dockBracket), cssColour(PALETTE.truck), cssColour(PALETTE.truckCab), cssColour(PALETTE.pallet)]),
    );
    expect(new Set(paint("dock").painted.map((p) => p.style))).toEqual(new Set([cssColour(PALETTE.dockBracket)]));
    // the yard's truck is drawn in outline: no filled block that reads as a battery's terminal
    const yard = paint("yard").painted;
    expect(yard.length).toBeGreaterThan(0);
    expect(yard.filter((p) => p.kind === "fill")).toEqual([]);
    expect(new Set(yard.map((p) => p.style))).toEqual(new Set([cssColour(PALETTE.truckOutline)]));
  });

  it("draw the rack's level 0 by the aisle and its higher levels further out, and label them so", () => {
    const { aisleWidth, depth, levels } = LEGEND_RACK,
      step = depth / levels.length;
    // the filled slots, as the bounds across the aisle of each polygon in the pallet colour
    const across = paint("rack")
      .painted.filter((p) => p.kind === "fill" && p.style === cssColour(PALETTE.pallet))
      .map((p) => p.path.filter((c) => c[0] === "M" || c[0] === "L").map((c) => c[2] as number))
      .map((ys) => [Math.min(...ys), Math.max(...ys)]);
    const within = (level: number, sign: 1 | -1) =>
      across.some(([y0, y1]) => {
        const from = sign * (aisleWidth / 2 + level * step),
          to = sign * (aisleWidth / 2 + (level + 1) * step);
        return y0! >= Math.min(from, to) - 1e-9 && y1! <= Math.max(from, to) + 1e-9;
      });
    // the slots of LEGEND_RACK: left level 0 and 2, right level 0 and 1 (and one reserved)
    expect(within(0, 1)).toBe(true);
    expect(within(2, 1)).toBe(true);
    expect(within(0, -1)).toBe(true);
    expect(within(1, -1)).toBe(true);
    const labels = entry("rack").swatch.labels!;
    const at = (text: string) => labels.filter((l) => l.text === text).map((l) => Math.abs(l.y));
    expect(at("aisle")).toEqual([0]);
    expect(Math.max(...at("level 0"))).toBeLessThan(Math.min(...at("level 1")));
    expect(Math.max(...at("level 1"))).toBeLessThan(Math.min(...at("level 2")));
    // the one pallet at level 2 is a left slot (index 8 = (vertical 1 * 2 sides + side 0) * 3 levels + level 2): it is
    // painted on the side that the label "left face" names, and nothing at level 2 is painted on the other
    expect(LEGEND_RACK.slots[8]).toBe(1);
    expect(LEGEND_RACK.slots.filter((state, i) => i % levels.length === 2 && state !== 0)).toEqual([1]);
    const face = (text: string) => Math.sign(labels.find((l) => l.text === text)!.y);
    expect(within(2, face("left face") as 1 | -1)).toBe(true);
    expect(within(2, face("right face") as 1 | -1)).toBe(false);
    expect(face("left face")).toBe(-face("right face"));
  });

  it("are drawn at the device's ratio, in the map's frame, with their labels in pixels", () => {
    const r = new Recording();
    const canvas = { width: 0, height: 0, style: {} as Record<string, string>, getContext: () => r };
    const swatch = entry("rack").swatch;
    drawSwatch(canvas as unknown as HTMLCanvasElement, swatch, 2);
    expect([canvas.width, canvas.height]).toEqual([2 * swatch.width, 2 * swatch.height]);
    expect(canvas.style["width"]).toBe(`${swatch.width}px`);
    expect(r.calls[0]).toEqual(["setTransform", 2 * swatch.scale, 0, 0, -2 * swatch.scale, swatch.width, swatch.height]);
    const aisle = r.calls.find((c) => c[0] === "fillText" && c[1] === "aisle")!;
    expect(aisle[3]).toBe(swatch.height / 2);
    // a canvas without a 2D context is left blank
    expect(() => drawSwatch({ ...canvas, getContext: () => null } as unknown as HTMLCanvasElement, swatch, 1)).not.toThrow();
  });
});
