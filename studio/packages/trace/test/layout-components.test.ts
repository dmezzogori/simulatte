import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { isKnownLayoutVersion, openTrace, TraceCorrupted } from "../src/index";
import { buildTrace } from "./build";

// The component kinds of the layout (stand, rack, staging area, dock, production line): schema 1.2, `layered-v3`, `node_ids` for each kind and an
// `outline` for the outlined ones. No component class exists yet: the bundles are the 1.1 bundle of a test model,
// extended by hand with a target.
const INITIAL = { state: { cell: { $kind: "cell", value: 0 } }, cursor: [0, -1], manifest: {} };
const fixture = (name: string) =>
  JSON.parse(readFileSync(new URL(`../../../../tests/fixtures/traces/generated/${name}.expected.json`, import.meta.url), "utf8")) as { layout: Record<string, any> };
const traffic = fixture("layout_traffic"); // schema 1.1, layered-v1
const full = fixture("layout_full"); // schema 1.0, layered-v1
const example = fixture("example_traffic"); // schema 1.0, layered-v2

const SQUARE = [[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]];

/** The 1.1 bundle with a target `bay` of `kind`, as schema 1.2 and `layered-v3`. */
function extended(kind: string, extra: Record<string, unknown> = {}, base = traffic.layout): Record<string, any> {
  const layout = structuredClone(base);
  const node = layout["network"].graph.nodes[0].id as string;
  const target = { kind, explicitly_placed: false, node_ids: [node], ...extra };
  layout["targets"]["bay"] = { ...target, explicitly_named: true };
  layout["auto"].targets["bay"] = target;
  layout["schema_version"] = "1.2";
  layout["algorithms"].auto = layout["auto"].algorithm = "layered-v3";
  return layout;
}
const open = (layout: Record<string, any>) => openTrace(buildTrace({ ...INITIAL, layout }));
const mutate = (layout: Record<string, any>, path: (string | number)[], value: unknown) => {
  let parent: any = layout;
  for (const key of path.slice(0, -1)) parent = parent[key];
  if (value === undefined) delete parent[path.at(-1)!];
  else parent[path.at(-1)!] = value;
  return layout;
};

it("knows the version 1.2 and still refuses to guess later ones", async () => {
  expect(["1.0", "1.1", "1.2"].every(isKnownLayoutVersion)).toBe(true);
  expect(isKnownLayoutVersion("1.3")).toBe(false);
  const opaque = await open({ schema_version: "1.3", future: [1] });
  expect(opaque.layout).toEqual({ schema_version: "1.3", future: [1] });
});

it.each([
  ["stand", {}],
  ["production_line", {}],
  ["rack", { outline: SQUARE }],
  ["staging_area", { outline: SQUARE }],
  ["dock", { outline: SQUARE }],
])("opens a 1.1 bundle extended by hand with a %s target as schema 1.2", async (kind, extra) => {
  const layout = extended(kind as string, extra as Record<string, unknown>);
  const trace = await open(layout);
  expect(trace.layout).toEqual(layout);
  expect((trace.layout?.["targets"] as any).bay.kind).toBe(kind);
  expect(trace.layout?.["schema_version"]).toBe("1.2");
  expect((trace.layout?.["algorithms"] as any).auto).toBe("layered-v3");
});

it("opens a 1.2 bundle that also carries the vehicle sizes and buffers of layered-v2", async () => {
  const layout = extended("stand", {}, example.layout);
  layout["schema_version"] = "1.2";
  expect(Object.keys(layout["targets"]).length).toBeGreaterThan(2);
  await open(layout);
});

it("reads the 1.0 and 1.1 bundles of the trace fixtures as before", async () => {
  for (const [bundle, version, algorithm] of [[full, "1.0", "layered-v1"], [traffic, "1.1", "layered-v1"], [example, "1.0", "layered-v2"]] as const) {
    const trace = await open(bundle.layout);
    expect(trace.layout).toEqual(bundle.layout);
    expect(trace.layout?.["schema_version"]).toBe(version);
    expect((trace.layout?.["algorithms"] as any).auto).toBe(algorithm);
  }
});

it.each([
  ["a 1.1 bundle with a target of a new kind", (l: Record<string, any>) => mutate(l, ["schema_version"], "1.1")],
  ["a 1.0 bundle with a target of a new kind", (l: Record<string, any>) => mutate(l, ["schema_version"], "1.0")],
  ["layered-v2 for a new kind", (l: Record<string, any>) => mutate(mutate(l, ["algorithms", "auto"], "layered-v2"), ["auto", "algorithm"], "layered-v2")],
  ["layered-v1 for a new kind", (l: Record<string, any>) => mutate(mutate(l, ["algorithms", "auto"], "layered-v1"), ["auto", "algorithm"], "layered-v1")],
  ["an unknown algorithm", (l: Record<string, any>) => mutate(mutate(l, ["algorithms", "auto"], "layered-v4"), ["auto", "algorithm"], "layered-v4")],
  ["a name the saved targets do not hold up", (l: Record<string, any>) => mutate(l, ["algorithms", "auto"], "layered-v2")],
  ["a name the auto targets do not hold up", (l: Record<string, any>) => mutate(l, ["auto", "algorithm"], "layered-v2")],
  ["a saved target without node_ids", (l: Record<string, any>) => mutate(l, ["targets", "bay", "node_ids"], undefined)],
  ["an auto target without node_ids", (l: Record<string, any>) => mutate(l, ["auto", "targets", "bay", "node_ids"], undefined)],
  ["an outline on a stand", (l: Record<string, any>) => mutate(l, ["targets", "bay", "outline"], SQUARE)],
  ["an outline on a production line", (l: Record<string, any>) => mutate(mutate(l, ["auto", "targets", "bay", "kind"], "production_line"), ["auto", "targets", "bay", "outline"], SQUARE)],
])("refuses %s", async (_label, change) => {
  await expect(open(change(extended("stand")))).rejects.toThrow(TraceCorrupted);
});

const plain = () => structuredClone(traffic.layout);
it.each([
  ["1.2 with no target of the new kinds", () => mutate(plain(), ["schema_version"], "1.2")],
  ["1.2 whose new target is a buffer", () => {
    const layout = extended("stand");
    layout["targets"]["bay"].kind = layout["auto"].targets["bay"].kind = "buffer";
    layout["algorithms"].auto = layout["auto"].algorithm = "layered-v2";
    return layout;
  }],
  ["layered-v3 without a target of the new kinds", () => mutate(mutate(plain(), ["algorithms", "auto"], "layered-v3"), ["auto", "algorithm"], "layered-v3")],
  ["a 1.2 file layer", () => mutate(plain(), ["layers", "file", "schema_version"], "1.2")],
])("refuses %s", async (_label, build) => {
  await expect(open(build())).rejects.toThrow(TraceCorrupted);
});

it("reads the same bundle as 1.1 when its extra target is not of a new kind", async () => {
  const layout = extended("stand");
  layout["targets"]["bay"].kind = layout["auto"].targets["bay"].kind = "buffer";
  layout["algorithms"].auto = layout["auto"].algorithm = "layered-v2";
  await expect(open(layout)).rejects.toThrow(TraceCorrupted); // still 1.2
  layout["schema_version"] = "1.1";
  await open(layout);
});

it.each([
  ["missing on a rack", { kind: "rack" }, undefined],
  ["missing on a staging area", { kind: "staging_area" }, undefined],
  ["missing on a dock", { kind: "dock" }, undefined],
  ["null", { kind: "rack" }, null],
  ["three points", { kind: "rack" }, SQUARE.slice(0, 3)],
  ["five points", { kind: "rack" }, [...SQUARE, SQUARE[0]]],
  ["a map", { kind: "rack" }, { a: 1 }],
  ["points of two numbers", { kind: "rack" }, SQUARE.map(([x, y]) => [x, y])],
  ["a point with z not zero", { kind: "rack" }, [[0, 0, 1], ...SQUARE.slice(1)]],
  ["a point of strings", { kind: "rack" }, [["0", 0, 0], ...SQUARE.slice(1)]],
  ["a first side of length 0", { kind: "dock" }, [SQUARE[0], SQUARE[0], SQUARE[2], SQUARE[3]]],
  ["a second side of length 0", { kind: "dock" }, [SQUARE[0], SQUARE[1], SQUARE[1], SQUARE[3]]],
  ["all corners equal", { kind: "staging_area" }, [SQUARE[0], SQUARE[0], SQUARE[0], SQUARE[0]]],
  ["a side whose square underflows", { kind: "dock" }, [[0, 0, 0], [1e-200, 0, 0], [1e-200, 2, 0], [0, 2, 0]]],
  ["a side whose square overflows", { kind: "dock" }, [[-1e200, 0, 0], [1e200, 0, 0], [1e200, 2, 0], [-1e200, 2, 0]]],
])("refuses an outline that is %s", async (_label, target, outline) => {
  const layout = extended((target as { kind: string }).kind, { outline: SQUARE });
  for (const where of [layout["targets"]["bay"], layout["auto"].targets["bay"]]) {
    if (outline === undefined) delete where.outline;
    else where.outline = outline;
  }
  await expect(open(layout)).rejects.toThrow(TraceCorrupted);
});

it("refuses an outline held by only one of the two copies of the target", async () => {
  const layout = extended("rack", { outline: SQUARE });
  delete layout["auto"].targets["bay"].outline;
  await expect(open(layout)).rejects.toThrow(TraceCorrupted);
});

it("keeps the trace fixtures' own layouts valid and an older recording's warehouses open", async () => {
  // a warehouse of an older recording is still a bound kind and does not make a bundle 1.2
  const layout = structuredClone(full.layout);
  const facility = { kind: "warehouse", explicitly_placed: false, node_ids: ["a"] };
  layout["targets"]["store"] = { ...facility, explicitly_named: true };
  layout["auto"].targets["store"] = facility;
  layout["algorithms"].auto = layout["auto"].algorithm = "layered-v2";
  await open(layout);
});
