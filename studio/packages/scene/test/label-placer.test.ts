import { describe, expect, it } from "vitest";
import {
  INSIDE_PX,
  LABEL_PAD_PX,
  LabelField,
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

  it("widens a label by its lead, centred on its anchor", () => {
    const [plain] = placeLabels([request("yard", [at(100, 100)])], [], options);
    const [led] = placeLabels([request("yard", [at(100, 100)], { lead: 22 })], [], options);
    expect(led!.right - led!.left).toBe(plain!.right - plain!.left + 22);
    expect((led!.left + led!.right) / 2).toBe(100);
    // the lead counts as part of the label: an obstacle it alone meets hides it
    expect(placeLabels([request("yard", [at(100, 100)], { lead: 22 })], [obstacle("x", plain!.left - 10, 100, plain!.left - 2, 110)], options)).toEqual([]);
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

describe("a field over a base", () => {
  it("avoids the base's labels and obstacles and leaves the base unchanged", () => {
    const base = new LabelField([obstacle("box", 200, 90, 260, 130)]);
    expect(keys(base.place([request("name", [at(100, 100)])], estimateWidth))).toEqual(["name@0"]);
    const over = () => new LabelField([], base);
    // the name's place, the box, then a free place
    const label = request("v", [at(100, 104), at(230, 100), at(100, 140)]);
    expect(keys(over().place([label], estimateWidth))).toEqual(["v@2"]);
    // a second field over the same base sees what the first saw: the first added nothing to the base
    expect(keys(over().place([label], estimateWidth))).toEqual(["v@2"]);
    expect(base.blocks({ left: 90, top: 140, right: 110, bottom: 150 }, label)).toBe(false);
  });

  it("places the labels of the field against one another", () => {
    const field = new LabelField([], new LabelField());
    const placed = field.place([request("a", [at(100, 100)]), request("b", [at(100, 100), at(100, 114)])], estimateWidth);
    expect(keys(placed)).toEqual(["a@0", "b@1"]);
  });

  it("adds obstacles that later requests avoid and placed labels do not", () => {
    const field = new LabelField();
    expect(keys(field.place([request("a", [at(100, 100)])], estimateWidth))).toEqual(["a@0"]);
    field.add([obstacle("x", 0, 0, 300, 300)]);
    expect(keys(field.place([request("b", [at(100, 200)])], estimateWidth))).toEqual([]);
    expect(keys(placeLabels([request("b", [at(100, 200)])], [obstacle("x", 0, 0, 300, 300)], options))).toEqual([]);
  });

  it("lets a label cover the obstacles that hold its inside point, not one that holds it on an edge", () => {
    const box = obstacle("dock", 100, 100, 200, 140);
    const at120 = (x: number) => request("v", [at(150, 110)], { inside: { x, y: 120 } });
    expect(INSIDE_PX).toBe(1);
    expect(keys(placeLabels([at120(150)], [box], options))).toEqual(["v@0"]);
    expect(keys(placeLabels([at120(101.5)], [box], options))).toEqual(["v@0"]);
    expect(keys(placeLabels([at120(198.5)], [box], options))).toEqual(["v@0"]);
    // on the edge, or less than a pixel inside it, the point is outside
    expect(keys(placeLabels([at120(100)], [box], options))).toEqual([]);
    expect(keys(placeLabels([at120(100.5)], [box], options))).toEqual([]);
    expect(keys(placeLabels([at120(199.5)], [box], options))).toEqual([]);
    // another obstacle beside it still blocks, and so does a placed label inside it
    const other = obstacle("line", 140, 100, 160, 115);
    expect(keys(placeLabels([at120(150)], [box, other], options))).toEqual([]);
    expect(keys(placeLabels([request("t", [at(150, 112)], { obstacles: false }), at120(150)], [box], options))).toEqual(["t@0"]);
  });
});

describe("a forced label clear of labels, and a preferred place", () => {
  it("takes the first candidate that meets no label before its first, only when asked", () => {
    const text = request("text", [at(100, 100)]);
    const box = obstacle("x", 0, 130, 300, 160);
    // first: on the text; second: on the box; third: on the box too
    const v = (extra: Partial<LabelRequest>) => request("v", [at(100, 104), at(100, 135), at(100, 140)], { force: true, ...extra });
    expect(keys(placeLabels([text, v({})], [box], options))).toEqual(["text@0", "v@0"]);
    expect(keys(placeLabels([text, v({ clearOfLabels: true })], [box], options))).toEqual(["text@0", "v@1"]);
    // with every candidate on a label it falls back to its first
    expect(keys(placeLabels([text, request("w", [at(100, 104), at(102, 100)], { force: true, clearOfLabels: true })], [], options))).toEqual(["text@0", "w@0"]);
    // a request that is not forced is still hidden
    expect(keys(placeLabels([text, v({ clearOfLabels: true, force: false })], [box], options))).toEqual(["text@0"]);
  });

  it("keeps a preferred candidate while it is free, else follows the order", () => {
    const v = (prefer: number) => request("v", [at(100, 100), at(100, 200), at(100, 300)], { prefer });
    expect(keys(placeLabels([v(2)], [], options))).toEqual(["v@2"]);
    expect(keys(placeLabels([v(1)], [], options))).toEqual(["v@1"]);
    // the preferred place is blocked: the first free one in order, not the preferred
    expect(keys(placeLabels([v(2)], [obstacle("x", 0, 290, 300, 320)], options))).toEqual(["v@0"]);
    expect(keys(placeLabels([v(2)], [obstacle("x", 0, 90, 300, 120), obstacle("x", 0, 290, 300, 320)], options))).toEqual(["v@1"]);
    // an index out of range is ignored
    expect(keys(placeLabels([v(7)], [], options))).toEqual(["v@0"]);
  });

  it("tries the preferred candidate first among those clear of labels", () => {
    // every candidate meets an obstacle; the first and the third meet no label: the preferred third is kept
    const box = obstacle("x", 0, 0, 300, 400);
    const v = (prefer?: number) =>
      request("v", [at(100, 100), at(100, 200), at(100, 300)], {
        force: true,
        clearOfLabels: true,
        ...(prefer === undefined ? {} : { prefer }),
      });
    const text = request("t", [at(100, 200)], { obstacles: false });
    expect(keys(placeLabels([text, v()], [box], options))).toEqual(["t@0", "v@0"]);
    expect(keys(placeLabels([text, v(2)], [box], options))).toEqual(["t@0", "v@2"]);
    // the preferred one meets a label: the first clear of labels
    expect(keys(placeLabels([text, v(1)], [box], options))).toEqual(["t@0", "v@0"]);
  });

  it("falls back to the preferred candidate, not the first, when every candidate meets a label", () => {
    const texts = [100, 200, 300].map((y) => request(`t${y}`, [at(100, y)]));
    const v = (prefer?: number) =>
      request("v", [at(100, 100), at(100, 200), at(100, 300)], {
        force: true,
        clearOfLabels: true,
        ...(prefer === undefined ? {} : { prefer }),
      });
    expect(keys(placeLabels([...texts, v()], [], options)).at(-1)).toBe("v@0");
    expect(keys(placeLabels([...texts, v(2)], [], options)).at(-1)).toBe("v@2");
    // without clearOfLabels too
    expect(keys(placeLabels([...texts, request("w", [at(100, 100), at(100, 300)], { force: true, prefer: 1 })], [], options)).at(-1)).toBe("w@1");
    // a preferred index out of range: the first
    expect(keys(placeLabels([...texts, v(9)], [], options)).at(-1)).toBe("v@0");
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
