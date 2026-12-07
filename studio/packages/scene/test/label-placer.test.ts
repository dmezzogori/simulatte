import { describe, expect, it } from "vitest";
import {
  LABEL_PAD_PX,
  RectGrid,
  estimateWidth,
  lineHeight,
  overlaps,
  placeLabels,
  type Box,
  type Candidate,
  type LabelRequest,
  type Obstacle,
  type Placed,
} from "../src/draw/labels";

const W = 1200,
  H = 500;
const options = { measure: estimateWidth };
const request = (key: string, candidates: Candidate[], extra: Partial<LabelRequest> = {}): LabelRequest => ({
  key,
  content: key,
  bold: false,
  size: 12,
  owner: null,
  candidates,
  obstacles: true,
  force: false,
  ...extra,
});
const at = (x: number, y: number, anchorY = 0) => ({ x, y, anchorY });
const obstacle = (owner: string, left: number, top: number, right: number, bottom: number): Obstacle => ({
  owner,
  left,
  top,
  right,
  bottom,
});
const keys = (placed: readonly Placed[]) => placed.map((p) => `${p.key}@${p.candidate}`);

/** A seeded generator of numbers in [0, 1) (mulberry32). */
function random(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

describe("the label placer", () => {
  it("places in the order given: a later label that meets an earlier one is hidden", () => {
    const placed = placeLabels([request("first", [at(100, 100)]), request("other", [at(104, 104)])], [], options);
    expect(keys(placed)).toEqual(["first@0"]);
    const swapped = placeLabels([request("other", [at(104, 104)]), request("first", [at(100, 100)])], [], options);
    expect(keys(swapped)).toEqual(["other@0"]);
  });

  it("takes the first candidate that fits", () => {
    const placed = placeLabels(
      [request("a", [at(100, 100)]), request("b", [at(100, 100), at(100, 110), at(100, 114)])],
      [],
      options,
    );
    // a covers 100 to 114: b's second candidate (110 to 124) meets it, its third only touches it
    expect(keys(placed)).toEqual(["a@0", "b@2"]);
    expect(placed[1]).toMatchObject({ top: 114, bottom: 114 + lineHeight(12) });
  });

  it("hides a label none of whose candidates fits", () => {
    const placed = placeLabels([request("a", [at(100, 100), at(100, 200)])], [obstacle("x", 0, 0, 300, 300)], options);
    expect(placed).toEqual([]);
  });

  it("lets a label cover its owner's obstacles and no other's", () => {
    const box = obstacle("own", 50, 90, 150, 130);
    expect(keys(placeLabels([request("a", [at(100, 100)], { owner: "own" })], [box], options))).toEqual(["a@0"]);
    expect(keys(placeLabels([request("a", [at(100, 100)], { owner: "other" })], [box], options))).toEqual([]);
    // a label that ignores obstacles still yields to labels
    const free = request("n", [at(100, 100)], { obstacles: false });
    expect(keys(placeLabels([free], [box], options))).toEqual(["n@0"]);
    expect(keys(placeLabels([request("a", [at(100, 100)]), free], [], options))).toEqual(["a@0"]);
  });

  it("shows a forced label at its first candidate when none fits", () => {
    const placed = placeLabels(
      [request("a", [at(100, 100)]), request("sel", [at(100, 100), at(100, 105)], { force: true })],
      [],
      options,
    );
    expect(keys(placed)).toEqual(["a@0", "sel@0"]);
  });

  it("puts a label beside one placed before, on its line, and skips that candidate when it is hidden", () => {
    const name = request("name", [at(100, 100, 1)]),
      count = request("1 / 2", [at(100, 100, 0), { beside: "name", gap: 6 }]);
    const placed = placeLabels([name, count], [obstacle("x", 0, 100, 300, 300)], options);
    expect(keys(placed)).toEqual(["name@0", "1 / 2@1"]);
    const [n, c] = placed as [Placed, Placed];
    expect(c.left).toBeCloseTo(n.right + 6);
    expect(c.top).toBe(n.top);
    expect(c.anchorY).toBe(1);
    expect(c.right - c.left).toBeCloseTo(estimateWidth("1 / 2", false, 12) + 2 * LABEL_PAD_PX);
    // with the name hidden there is nothing to stand beside
    const hidden = request("name", [at(100, 100, 1)], { owner: "y" });
    expect(keys(placeLabels([hidden, count], [obstacle("x", 0, 0, 300, 300)], options))).toEqual([]);
  });

  it("places every request wherever it lies, and the same way wherever the origin is", () => {
    const requests = [request("far", [at(-50_000, 100)]), request("near", [at(100, 100)]), request("by", [at(104, 100), at(-50_000, 100), at(-50_000, 130)])];
    const placed = placeLabels(requests, [], options);
    expect(keys(placed)).toEqual(["far@0", "near@0", "by@2"]);
    const moved = placeLabels(
      requests.map((r) => ({ ...r, candidates: r.candidates.map((c) => ("beside" in c ? c : at(c.x + 7_777, c.y - 333, c.anchorY))) })),
      [],
      options,
    );
    expect(moved.map((p) => [p.key, p.candidate, p.x - 7_777, p.y + 333])).toEqual(placed.map((p) => [p.key, p.candidate, p.x, p.y]));
  });

  it("gives the same placement for the same input", () => {
    const next = random(7);
    const requests = Array.from({ length: 200 }, (_, i) =>
      request(`label-${i}`, [at(next() * W, next() * H, i % 2), at(next() * W, next() * H, 0)], {
        owner: `f${i % 10}`,
        obstacles: i % 3 !== 0,
      }),
    );
    const obstacles = Array.from({ length: 30 }, (_, i) => {
      const x = next() * W,
        y = next() * H;
      return obstacle(`f${i % 10}`, x, y, x + next() * 80, y + next() * 80);
    });
    const placed = placeLabels(requests, obstacles, options);
    expect(placed.length).toBeGreaterThan(20);
    expect(placeLabels(requests, obstacles, options)).toEqual(placed);
  });
});

describe("the grid of the placer", () => {
  /** A rectangle anywhere in a wide plane, some far out; one in twenty is large enough to be kept aside. */
  const rect = (next: () => number, id: number): Box & { id: number } => {
    const x = next() * 2400 - 1200,
      y = next() * 1800 - 900,
      big = next() < 0.05;
    return { id, left: x, top: y, right: x + next() * (big ? 2000 : 90), bottom: y + next() * (big ? 1200 : 40) };
  };

  it("finds the rectangles that a scan of every pair finds", () => {
    const next = random(42);
    const grid = new RectGrid<Box & { id: number }>(64);
    const inserted = Array.from({ length: 300 }, (_, i) => rect(next, i));
    for (const r of inserted) grid.insert(r);
    let found = 0;
    for (let q = 0; q < 300; q++) {
      const box = rect(next, -1);
      const scan = inserted.filter((r) => overlaps(r, box)).map((r) => r.id);
      const seen: number[] = [];
      grid.hits(box, (item) => {
        seen.push(item.id);
        return false;
      });
      expect(seen.sort((a, b) => a - b)).toEqual(scan);
      expect(grid.hits(box, () => true)).toBe(scan.length > 0);
      found += scan.length;
    }
    expect(found).toBeGreaterThan(100);
  });

  it("places as the greedy rule does with every placed label scanned", () => {
    const next = random(1912);
    const requests: LabelRequest[] = Array.from({ length: 300 }, (_, i) =>
      request(
        `r${i}`,
        [
          at(next() * W, next() * H, i % 2),
          at(next() * W, next() * H, 1),
          ...(i % 4 === 0 && i > 0 ? [{ beside: `r${i - 1}`, gap: 6 }] : []),
        ],
        { owner: `f${i % 7}`, obstacles: i % 5 !== 0, force: i % 50 === 0 },
      ),
    );
    const obstacles = Array.from({ length: 40 }, (_, i) => {
      const x = next() * W,
        y = next() * H;
      return obstacle(`f${i % 7}`, x, y, x + next() * 100, y + next() * 60);
    });
    const expected: string[] = [];
    const placed = new Map<string, Box & { anchorY: number }>();
    for (const r of requests) {
      const w = estimateWidth(r.content, r.bold, r.size) + 2 * LABEL_PAD_PX,
        h = lineHeight(r.size);
      const boxOf = (c: Candidate): (Box & { anchorY: number }) | null => {
        if ("beside" in c) {
          const o = placed.get(c.beside);
          return o
            ? { left: o.right + c.gap, right: o.right + c.gap + w, top: o.top, bottom: o.top + h, anchorY: o.anchorY }
            : null;
        }
        const top = c.y - c.anchorY * h;
        return { left: c.x - w / 2, right: c.x + w / 2, top, bottom: top + h, anchorY: c.anchorY };
      };
      const free = (b: Box) =>
        [...placed.values()].every((p) => !overlaps(p, b)) &&
        (!r.obstacles || obstacles.every((o) => o.owner === r.owner || !overlaps(o, b)));
      let index = r.candidates.findIndex((c) => {
        const b = boxOf(c);
        return b !== null && free(b);
      });
      if (index < 0 && r.force) index = 0;
      if (index < 0) continue;
      placed.set(r.key, boxOf(r.candidates[index]!)!);
      expected.push(`${r.key}@${index}`);
    }
    expect(expected.length).toBeGreaterThan(50);
    expect(keys(placeLabels(requests, obstacles, options))).toEqual(expected);
  });
});
