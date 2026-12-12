import { CanvasPen, cssColour } from "../draw/canvas-pen";
import { legendSections, type Swatch } from "../draw/legend";
import { PALETTE } from "../draw/palette";

// The DOM of the map's legend (D1). It uses `createElement` and `textContent` only, and nothing here depends on React,
// so the viewer and the offline player share it. Each swatch is a small canvas drawn by the map's own drawing
// functions through `CanvasPen`.

/** Pixels of the text written on a swatch. */
const LABEL_FONT = "10px system-ui, sans-serif";

/** Draws `swatch` into `canvas` at the device's pixel ratio; nothing where the canvas has no 2D context. */
export function drawSwatch(canvas: HTMLCanvasElement, swatch: Swatch, ratio = globalThis.devicePixelRatio || 1): void {
  canvas.width = Math.round(swatch.width * ratio);
  canvas.height = Math.round(swatch.height * ratio);
  canvas.style.width = `${swatch.width}px`;
  canvas.style.height = `${swatch.height}px`;
  const context = canvas.getContext("2d");
  if (!context) return;
  // metres, y up, the origin at the centre: the map's frame
  context.setTransform(ratio * swatch.scale, 0, 0, -ratio * swatch.scale, (ratio * swatch.width) / 2, (ratio * swatch.height) / 2);
  swatch.draw(new CanvasPen(context).graphics, swatch.scale);
  if (!swatch.labels?.length) return;
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.font = LABEL_FONT;
  context.fillStyle = cssColour(PALETTE.text);
  context.textBaseline = "middle";
  for (const label of swatch.labels) {
    context.textAlign = label.align;
    context.fillText(label.text, swatch.width / 2 + label.x * swatch.scale, swatch.height / 2 - label.y * swatch.scale);
  }
}

/** What a root last showed: the legend of a recording with a map, or without one. */
const shown = new WeakMap<HTMLElement, boolean>();

/**
 * Writes the legend into `root`: a heading for each section, then one entry per mark, its swatch beside its title and
 * text (a wide swatch above them). `map` says whether the recording has a map; the legend is rebuilt only when it
 * changes.
 */
export function renderLegend(root: HTMLElement, map: boolean): void {
  if (shown.get(root) === map && root.firstChild) return;
  shown.set(root, map);
  const children: HTMLElement[] = [];
  for (const section of legendSections(map)) {
    const heading = document.createElement("h4");
    heading.className = "legend-section";
    heading.textContent = section.title;
    children.push(heading);
    for (const entry of section.entries) {
      const block = document.createElement("div");
      block.className = entry.swatch.wide ? "legend-entry legend-wide" : "legend-entry";
      block.dataset["entry"] = entry.id;
      const canvas = document.createElement("canvas");
      canvas.className = "legend-swatch";
      canvas.setAttribute("aria-hidden", "true");
      drawSwatch(canvas, entry.swatch);
      const text = document.createElement("p");
      text.className = "legend-text";
      const title = document.createElement("strong");
      title.textContent = entry.title;
      text.append(title, document.createTextNode(`: ${entry.text}`));
      block.append(canvas, text);
      children.push(block);
    }
  }
  root.replaceChildren(...children);
}
