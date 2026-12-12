import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { Projector, overview, type Overview, type OverviewList } from "@simulatte/scene";
import { renderOverview } from "../src/overview-panel";
import { loadFrame } from "../../../packages/scene/test/fixtures";
import { FakeElement, html, install } from "./fake-dom";

// The Overview panel's Yard and Orders sections (W100) as the panel writes them, in the fake DOM: their summary, one
// plain line per truck or order, and, when the list is capped, "N more not shown." without the filter's hint (the
// filter narrows vehicles, not these lists).

let uninstall: () => void = () => {};
beforeEach(() => {
  uninstall = install();
});
afterEach(() => uninstall());

const list = (text: string, lines: string[], hidden: number): OverviewList => ({
  text,
  lines: lines.map((t, i) => ({ id: `order-${i + 1}`, shown: null, text: t })),
  hidden,
});
const value = (yard: OverviewList, orders: OverviewList): Overview => ({
  vehicles: [],
  goods: { counts: {}, requests: [] },
  shipping: { yard, orders },
  traffic: "No vehicle waiting",
  facilities: [],
});

/** The section of the panel whose heading is `title`. */
function section(root: FakeElement, title: string): FakeElement {
  const found = root.querySelectorAll(".ov-section").find((s) => s.querySelector("h3")?.textContent === title);
  if (!found) throw new Error(`no section ${title}`);
  return found;
}
/** The headings of the panel's sections, in order. */
const headings = (root: FakeElement): string[] => root.querySelectorAll(".ov-section").map((s) => s.querySelector("h3")!.textContent);
const texts = (root: FakeElement, selector: string): string[] => root.querySelectorAll(selector).map((e) => e.textContent);

describe("the Yard and Orders sections", () => {
  it("write the summary and one plain line per truck or order, between Goods and Traffic", () => {
    const root = new FakeElement("div");
    renderOverview(
      html(root),
      value(
        list("2 trucks waiting", ["order-2 · waiting 1079 s", "order-3 · waiting 12 s"], 0),
        list("1 open (0 late) · 0 completed (0 late)", ["order-4 · issued · appointment 1800 s · on time"], 0),
      ),
      () => {},
    );
    expect(headings(root)).toEqual([
      "Vehicles",
      "Goods",
      "Yard",
      "Orders",
      "Traffic",
      "Facilities",
    ]);
    const yard = section(root, "Yard");
    expect(texts(yard, ".ov-counts")).toEqual(["2 trucks waiting"]);
    expect(texts(yard, ".ov-order")).toEqual(["order-2 · waiting 1079 s", "order-3 · waiting 12 s"]);
    // plain text: not lines that select an element of the map
    expect(yard.querySelectorAll(".ov-line")).toEqual([]);
    expect(yard.querySelectorAll(".ov-more")).toEqual([]);
    expect(texts(section(root, "Orders"), ".ov-order")).toEqual(["order-4 · issued · appointment 1800 s · on time"]);
  });

  it("say how many lines a capped list does not show, without the filter's hint", () => {
    const root = new FakeElement("div");
    renderOverview(
      html(root),
      value(list("No truck waiting", [], 0), list("5 open (5 late) · 0 completed (0 late)", ["order-1 · released"], 4)),
      () => {},
    );
    expect(texts(section(root, "Orders"), ".ov-more")).toEqual(["4 more not shown."]);
    expect(texts(section(root, "Yard"), ".ov-more")).toEqual([]);
    expect(texts(section(root, "Yard"), ".ov-counts")).toEqual(["No truck waiting"]);
  });

  it("are written from the plant at 2480 s with a cap of one line", () => {
    const frame = loadFrame("plant-yard");
    const map = new Projector(frame.initialState ?? frame.state).project(frame).map!;
    const panel = overview(map, { filter: "", waitingOnly: false, cap: 1 }, frame.state);
    const root = new FakeElement("div");
    renderOverview(html(root), panel, () => {});
    const yard = section(root, "Yard"),
      orders = section(root, "Orders");
    // two trucks wait (orders 2 and 3): one line, and one more not shown
    expect(texts(yard, ".ov-counts")).toEqual(["2 trucks waiting (1 late)"]);
    expect(texts(yard, ".ov-order")).toHaveLength(1);
    expect(texts(yard, ".ov-more")).toEqual(["1 more not shown."]);
    expect(texts(orders, ".ov-order")).toHaveLength(1);
    expect(texts(orders, ".ov-more")).toEqual([`${panel.shipping!.orders.hidden} more not shown.`]);
    expect(panel.shipping!.orders.hidden).toBeGreaterThan(0);
  });

  it("are left out for a recording without the yard and the orders", () => {
    const root = new FakeElement("div");
    renderOverview(html(root), { ...value(list("", [], 0), list("", [], 0)), shipping: null }, () => {});
    expect(headings(root)).toEqual(["Vehicles", "Goods", "Traffic", "Facilities"]);
  });
});
