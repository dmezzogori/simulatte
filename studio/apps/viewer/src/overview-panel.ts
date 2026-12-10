import type { Overview, OverviewLine, OverviewList, OverviewOptions } from "@simulatte/scene";

// The Overview panel's DOM (spec section 5.6). It uses `createElement` and `textContent` only: a label from a
// trace never reaches the page as markup. Nothing here depends on React.

const STATES = ["stranded", "waiting", "moving", "working", "idle", "charging", "resting", "unknown"] as const;

const el = <K extends keyof HTMLElementTagNameMap>(tag: K, text?: string, cls?: string): HTMLElementTagNameMap[K] => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};

/** What a root last showed: the content signature and the line marked as selected. */
interface Shown {
  signature: string;
  current: string | null;
  /** The structure of the DOM: while a new value has the same one, the texts and marks are written in place. */
  shape: string;
  onSelect: (id: string) => void;
}
const shown = new WeakMap<HTMLElement, Shown>();

function line(entry: OverviewLine, current: string | null, root: HTMLElement): HTMLElement {
  const button = el("button", undefined, "ov-line");
  button.type = "button";
  button.dataset["id"] = entry.id;
  if (entry.shown) button.dataset["shown"] = entry.shown;
  if (entry.id === current) button.setAttribute("aria-current", "true");
  button.append(el("span", undefined, "ov-mark"), el("span", entry.text, "ov-text"));
  button.title = entry.text;
  button.onclick = () => {
    const state = shown.get(root);
    if (state) state.current = entry.id;
    for (const other of Array.from(root.querySelectorAll(".ov-line[aria-current]"))) other.removeAttribute("aria-current");
    button.setAttribute("aria-current", "true");
    shown.get(root)?.onSelect(entry.id);
  };
  return button;
}

function more(hidden: number, hint = " Narrow the list with the filter."): HTMLElement | null {
  return hidden > 0 ? el("p", `${hidden} more not shown.${hint}`, "ov-more") : null;
}

function section(title: string): HTMLElement {
  const node = el("section", undefined, "ov-section");
  node.append(el("h3", title));
  return node;
}

/** The sections of the panel for a value. */
function build(value: Overview, current: string | null, root: HTMLElement): HTMLElement[] {
  const vehicles = section("Vehicles");
  if (!value.vehicles.length) vehicles.append(el("p", "No vehicles", "ov-empty"));
  for (const group of value.vehicles) {
    const counts = countsText(group.counts);
    const heading = el("h4", undefined, "ov-group");
    heading.append(el("span", group.fleet || "No fleet", "ov-fleet"), el("span", counts, "ov-counts"));
    vehicles.append(heading);
    if (!group.lines.length && !group.hidden) vehicles.append(el("p", "No vehicle matches", "ov-empty"));
    for (const entry of group.lines) vehicles.append(line(entry, current, root));
    const rest = more(group.hidden);
    if (rest) vehicles.append(rest);
  }
  const goods = section("Goods");
  // the missions under way, by mission state; a 0.18.0 recording records none, whatever its vehicles carry
  const states = Object.entries(value.goods.counts).map(([state, n]) => `${n} ${state.toLowerCase().replaceAll("_", " ")}`);
  goods.append(el("p", states.length ? states.join(" · ") : "No recorded missions under way", "ov-counts"));
  // the transport requests no vehicle has taken: not elements of the map, so plain text and not selectable lines
  for (const entry of value.goods.requests) goods.append(el("p", entry.text, "ov-request"));
  // the plant's yard and open orders (W100): not elements of the map, so plain text; a recording without them has neither
  const shipping = value.shipping ? [listSection("Yard", value.shipping.yard), listSection("Orders", value.shipping.orders)] : [];
  const traffic = section("Traffic");
  traffic.append(el("p", value.traffic));
  const facilities = section("Facilities");
  if (!value.facilities.length) facilities.append(el("p", "No facilities", "ov-empty"));
  for (const entry of value.facilities) facilities.append(line(entry, current, root));
  return [vehicles, goods, ...shipping, traffic, facilities];
}

/** A section of a summary and its lines of plain text (the filter does not narrow them). */
function listSection(title: string, list: OverviewList): HTMLElement {
  const node = section(title);
  node.append(el("p", list.text, "ov-counts"));
  for (const entry of list.lines) node.append(el("p", entry.text, "ov-order"));
  const rest = more(list.hidden, "");
  if (rest) node.append(rest);
  return node;
}

/** The counts of a group heading, named as the lines name the states: a vehicle at rest on its way is "stopped". */
export const countsText = (counts: Readonly<Record<(typeof STATES)[number], number>>): string =>
  STATES.filter((s) => counts[s] > 0)
    .map((s) => `${counts[s]} ${s === "resting" ? "stopped" : s}`)
    .join(" · ");

/**
 * Whether a refresh of the panel waits for the 250 ms interval: whenever the status is unchanged and not paused
 * (playing, and a live session that follows and reports buffering). A status change and a new frame while paused are
 * written at once.
 */
export const throttled = (status: string, statusChanged: boolean): boolean => !statusChanged && status !== "paused";

type Shape = [string, string, string, Shape[]];
const shapeTree = (node: Element): Shape => [
  node.tagName,
  node.className,
  (node as HTMLElement).dataset["id"] ?? "",
  Array.from(node.children, shapeTree),
];
/**
 * Tags, classes and line ids of a subtree, not its texts: equal shapes can be updated in place. Built as nested arrays
 * through `JSON.stringify`, so that ids holding punctuation cannot make two different trees equal.
 */
export function shapeOf(node: Element): string {
  return JSON.stringify(shapeTree(node));
}

/** Copies the texts and the line attributes of `next` onto `old`, which has the same shape. */
function update(old: Element, next: Element): void {
  if (next.classList.contains("ov-line")) {
    for (const name of ["data-shown", "aria-current", "title"]) {
      const value = next.getAttribute(name);
      if (value === null) old.removeAttribute(name);
      else if (old.getAttribute(name) !== value) old.setAttribute(name, value);
    }
    const text = old.querySelector(".ov-text"),
      replacement = next.querySelector(".ov-text")!.textContent;
    if (text && text.textContent !== replacement) text.textContent = replacement;
    return;
  }
  if (!next.children.length) {
    if (old.textContent !== next.textContent) old.textContent = next.textContent;
    return;
  }
  for (let i = 0; i < next.children.length; i++) update(old.children[i]!, next.children[i]!);
}

/**
 * Writes the panel into `root`. A value equal to the one shown leaves the DOM alone, so a focused line, the scroll
 * position and a text selection survive a refresh. A value with the same lines in the same places only rewrites the
 * texts and marks in place: a click whose press and release straddle a rebuild would be lost. `selected` marks the
 * line of the selected element; without it the mark follows the last click.
 */
export function renderOverview(
  root: HTMLElement,
  value: Overview | null,
  onSelect: (id: string) => void,
  selected?: string | null,
): void {
  const before = shown.get(root);
  const previousShape = before?.shape ?? null;
  const current = selected !== undefined ? selected : (before?.current ?? null);
  const signature = JSON.stringify(value);
  if (before) before.onSelect = onSelect;
  if (before && before.signature === signature) {
    if (before.current !== current) {
      for (const node of Array.from(root.querySelectorAll<HTMLElement>(".ov-line")))
        if (node.dataset["id"] === current) node.setAttribute("aria-current", "true");
        else node.removeAttribute("aria-current");
      before.current = current;
    }
    return;
  }
  const state: Shown = before ?? { signature, current, shape: "", onSelect };
  state.signature = signature;
  state.current = current;
  state.onSelect = onSelect;
  shown.set(root, state);
  const focused = root.contains(document.activeElement) ? (document.activeElement as HTMLElement) : null;
  const focusId = focused?.classList.contains("ov-line") ? (focused.dataset["id"] ?? null) : null;
  const scroll = root.scrollTop;
  const children = value === null ? [el("p", "No map for this trace", "ov-empty")] : build(value, current, root);
  const shape = children.map(shapeOf).join("|");
  if (previousShape === shape && root.children.length === children.length) {
    children.forEach((child, i) => update(root.children[i]!, child));
    return;
  }
  state.shape = shape;
  root.replaceChildren(...children);
  root.scrollTop = scroll;
  if (focusId !== null)
    for (const node of Array.from(root.querySelectorAll<HTMLElement>(".ov-line")))
      if (node.dataset["id"] === focusId) {
        node.focus({ preventScroll: true });
        break;
      }
}

/**
 * The panel with its own controls: a text filter and a "Waiting only" switch. The controls are built once, so they
 * keep their value and focus while `body` is rewritten; `onChange` asks for a refresh.
 */
export function createOverviewPanel(onChange: () => void): {
  element: HTMLElement;
  body: HTMLElement;
  options: () => OverviewOptions;
} {
  const element = el("div", undefined, "overview");
  const controls = el("div", undefined, "ov-controls");
  const filter = el("input");
  filter.type = "search";
  filter.placeholder = "Filter vehicles";
  filter.setAttribute("aria-label", "Filter vehicles");
  const label = el("label", undefined, "ov-switch");
  const waiting = el("input");
  waiting.type = "checkbox";
  waiting.setAttribute("aria-label", "Waiting only");
  label.append(waiting, el("span", "Waiting only"));
  filter.oninput = waiting.onchange = onChange;
  controls.append(filter, label);
  const body = el("div", undefined, "ov-body");
  element.append(controls, body);
  return { element, body, options: () => ({ filter: filter.value, waitingOnly: waiting.checked }) };
}
