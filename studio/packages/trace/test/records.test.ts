/** Damage both readers report as TraceCorrupted, from traces they share, and malformed operations. */

import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { DeltaError, TraceCorrupted, applyDeltas, openRecording, openTrace } from "../src/index";

type Traces = Record<string, string>;
const { accepted, open, read } = JSON.parse(
  readFileSync(new URL("../../../../tests/fixtures/traces/malformed.json", import.meta.url), "utf8"),
) as { accepted: Traces; open: Traces; read: Traces };
const bytes = (base64: string) => Uint8Array.from(Buffer.from(base64, "base64")).buffer;

describe("the traces of malformed.json, which the Python tests read too", () => {
  it.each(Object.entries(open))("refused when opened: %s", async (name, base64) => {
    const opened = /^(display|samples|scalar)_/.test(name) ? openRecording(bytes(base64)) : openTrace(bytes(base64));
    await expect(opened).rejects.toThrow(TraceCorrupted);
  });

  it.each(Object.entries(read))("refused when read: %s", async (_, base64) => {
    const { trace } = await openRecording(bytes(base64));
    const end = trace.cursorRange![1];
    await expect(trace.prepare(end).then(() => trace.stateAt(end))).rejects.toThrow(TraceCorrupted);
  });

  it("accepts the same trace without damage, and a NaN KPI value", async () => {
    const recording = await openRecording(bytes(accepted["well_formed"]!));
    await recording.trace.prepare([1, 0]);
    expect(recording.trace.stateAt([1, 0])["cell"]!["value"]).toBe(7);
    expect(recording.scalars).toEqual({ "cell/x": 1 });
    expect(recording.seriesDisplay).toEqual({ "scope/x": { interpolation: "linear", missing: "hold" } });
  });
});

describe("malformed operations are rejected like the Python reader rejects them", () => {
  const state = () => ({
    e: Object.assign(Object.create(null), { $kind: "k", text: "ab", list: [1, 2], map: { k: 1 } }),
  });

  it.each([
    ["remove_on_string", ["remove", "e", "text", "a"]],
    ["move_on_string", ["move", "e", "text", "a", 0]],
    ["insert_on_map", ["insert", "e", "map", 0, 1]],
    ["put_on_list", ["put", "e", "list", "k", 1]],
    ["delete_on_list", ["delete", "e", "list", "k"]],
    ["create_with_array_state", ["create", "new", "k", []]],
    ["create_with_number_kind", ["create", "new", 42, {}]],
    ["set_without_value", ["set", "e", "fresh"]],
    ["insert_without_value", ["insert", "e", "list", 0]],
    ["remove_with_extra_item", ["remove", "e", "list", 1, 2]],
    ["fractional_index", ["insert", "e", "list", 0.5, 9]],
    ["boolean_index", ["insert", "e", "list", true, 9]],
    ["number_entity", ["set", 5, "fresh", 1]],
    ["number_field", ["set", "e", 5, 1]],
    ["number_key", ["put", "e", "map", 5, 1]],
    ["number_name", [5, "e"]],
  ])("%s", (_, op) => {
    expect(() => applyDeltas(state(), [op as unknown[]])).toThrow(DeltaError);
  });

  it("accepts integral float indices", () => {
    const s = state();
    applyDeltas(s, [["insert", "e", "list", 1, 9], ["move", "e", "list", 9, 0]]);
    expect(s.e["list"]).toEqual([9, 1, 2]);
  });
});
