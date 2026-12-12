import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { LEGEND_KEY, createMapLegend, legendRemembered } from "../src/map-legend";
import { fake, install, type FakeElement } from "./fake-dom";

// The map's legend beside the scene (D1): hidden until shown, remembered in storage, written only while shown, and the
// trail's entry alone for a recording without a map.

let uninstall: () => void = () => {};
beforeEach(() => {
  uninstall = install();
});
afterEach(() => uninstall());

/** A storage of one map, or one whose every call throws (storage is optional for preferences). */
const memory = (initial: Record<string, string> = {}) => {
  const values = new Map(Object.entries(initial));
  return { getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => void values.set(key, value), values };
};
const broken = {
  getItem: (): string | null => {
    throw new Error("denied");
  },
  setItem: (): void => {
    throw new Error("denied");
  },
};

const body = (element: HTMLElement): FakeElement => fake(element).querySelector(".map-legend-body")!;
const sections = (element: HTMLElement): string[] => body(element).querySelectorAll(".legend-section").map((h) => h.textContent);
const entries = (element: HTMLElement): string[] => body(element).querySelectorAll(".legend-entry").map((e) => e.dataset["entry"]!);

describe("the map's legend", () => {
  it("is hidden by default and draws nothing while hidden", () => {
    const legend = createMapLegend(() => {}, memory());
    legend.setMap(true);
    expect(legend.shown).toBe(false);
    expect(fake(legend.element).hidden).toBe(true);
    expect(body(legend.element).childNodes).toEqual([]);
  });

  it("is shown, remembered and told about, and hidden again by its own button", () => {
    const storage = memory(),
      heard: boolean[] = [];
    const legend = createMapLegend((shown) => heard.push(shown), storage);
    legend.setMap(true);
    legend.show(true);
    expect(fake(legend.element).hidden).toBe(false);
    expect(storage.values.get(LEGEND_KEY)).toBe("1");
    expect(sections(legend.element)).toEqual(["Warehouse", "Vehicles", "Pallets", "Traffic", "Scene"]);
    expect(entries(legend.element)).toEqual([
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
    const rack = body(legend.element).querySelector('.legend-entry[data-entry="rack"]')!;
    expect(rack.textContent).toContain("Rack: one rack is the two faces of one aisle");
    expect(rack.textContent).toContain("level 0 (the floor) by the aisle");
    expect(rack.classList.contains("legend-wide")).toBe(true);
    fake(legend.element).querySelector('button[aria-label="Hide the legend"]')!.onclick!();
    expect(legend.shown).toBe(false);
    expect(fake(legend.element).hidden).toBe(true);
    expect(storage.values.get(LEGEND_KEY)).toBe("0");
    expect(heard).toEqual([true, false]);
  });

  it("holds no swatch once hidden, and gives the focus back when it hides itself", () => {
    let dismissed = 0;
    const legend = createMapLegend(() => {}, memory(), () => dismissed++);
    legend.setMap(true);
    expect(fake(legend.element).tabIndex).toBe(0);
    legend.show(true);
    expect(body(legend.element).querySelectorAll("canvas").length).toBeGreaterThan(0);
    // hidden from the toolbar: the focus stays where it is
    legend.show(false);
    expect(body(legend.element).childNodes).toEqual([]);
    expect(dismissed).toBe(0);
    // Escape inside the panel hides it and gives the focus back; another key does nothing
    legend.show(true);
    let stopped = false;
    fake(legend.element).onkeydown!({ key: "a", stopPropagation: () => (stopped = true) });
    expect([legend.shown, stopped]).toEqual([true, false]);
    fake(legend.element).onkeydown!({ key: "Escape", stopPropagation: () => (stopped = true) });
    expect([legend.shown, stopped, dismissed]).toEqual([false, true, 1]);
    expect(body(legend.element).childNodes).toEqual([]);
    // so does its own button
    legend.show(true);
    fake(legend.element).querySelector('button[aria-label="Hide the legend"]')!.onclick!();
    expect([legend.shown, dismissed]).toEqual([false, 2]);
  });

  it("opens shown when it was left shown", () => {
    expect(legendRemembered(memory({ [LEGEND_KEY]: "1" }))).toBe(true);
    expect(legendRemembered(memory({ [LEGEND_KEY]: "0" }))).toBe(false);
    const legend = createMapLegend(() => {}, memory({ [LEGEND_KEY]: "1" }));
    expect(legend.shown).toBe(true);
    expect(fake(legend.element).hidden).toBe(false);
  });

  it("has the trail's entry alone for a recording without a map, and is rewritten when a map comes", () => {
    const legend = createMapLegend(() => {}, memory({ [LEGEND_KEY]: "1" }));
    expect(entries(legend.element)).toEqual(["trail"]);
    legend.setMap(true);
    expect(entries(legend.element)).toContain("rack");
    legend.setMap(false);
    expect(entries(legend.element)).toEqual(["trail"]);
  });

  it("works without storage", () => {
    expect(legendRemembered(broken)).toBe(false);
    const legend = createMapLegend(() => {}, broken);
    legend.show(true);
    expect(legend.shown).toBe(true);
    expect(legendRemembered(null)).toBe(false);
  });
});
