// The smallest DOM the viewer's panels need under `pnpm test`, which runs in Node without a DOM: elements and text
// nodes with the properties and methods `overview-panel.ts`, `map-legend.ts` and the scene's `renderLegend` use, and
// `querySelectorAll` for one compound selector of a tag, classes and attributes (`.ov-line[aria-current]`; no combinators). A canvas has
// no 2D context, so a swatch is not drawn. `install()` puts a `document` on `globalThis` and returns its removal.

export class FakeText {
  readonly nodeType = 3;
  parent: FakeElement | null = null;
  constructor(public textContent: string) {}
}

type Child = FakeElement | FakeText;

/** The `dataset` key of a `data-*` attribute (`data-entry` is `entry`), else null. */
const dataKey = (name: string): string | null =>
  name.startsWith("data-") ? name.slice(5).replace(/-([a-z])/g, (_, c: string) => c.toUpperCase()) : null;

export class FakeElement {
  readonly nodeType = 1;
  readonly tagName: string;
  className = "";
  readonly dataset: Record<string, string> = {};
  readonly style: Record<string, string> = {};
  readonly attributes = new Map<string, string>();
  childNodes: Child[] = [];
  parent: FakeElement | null = null;
  hidden = false;
  type = "";
  title = "";
  placeholder = "";
  value = "";
  checked = false;
  scrollTop = 0;
  width = 0;
  height = 0;
  onclick: (() => void) | null = null;
  oninput: (() => void) | null = null;
  onchange: (() => void) | null = null;
  onkeydown: ((event: { key: string; stopPropagation(): void }) => void) | null = null;
  tabIndex = -1;
  constructor(tag: string) {
    this.tagName = tag.toUpperCase();
  }
  get children(): FakeElement[] {
    return this.childNodes.filter((c): c is FakeElement => c instanceof FakeElement);
  }
  get firstChild(): Child | null {
    return this.childNodes[0] ?? null;
  }
  get classList() {
    return { contains: (name: string) => this.className.split(/\s+/).includes(name) };
  }
  get textContent(): string {
    return this.childNodes.map((c) => c.textContent).join("");
  }
  set textContent(text: string) {
    this.replaceChildren(...(text ? [new FakeText(text)] : []));
  }
  append(...nodes: (Child | string)[]): void {
    for (const node of nodes) {
      const child = typeof node === "string" ? new FakeText(node) : node;
      child.parent?.childNodes.splice(child.parent.childNodes.indexOf(child), 1);
      child.parent = this;
      this.childNodes.push(child);
    }
  }
  replaceChildren(...nodes: (Child | string)[]): void {
    for (const child of this.childNodes) child.parent = null;
    this.childNodes = [];
    this.append(...nodes);
  }
  // a `data-*` attribute is its `dataset` entry, as in a browser
  setAttribute(name: string, value: string): void {
    const key = dataKey(name);
    if (key) this.dataset[key] = String(value);
    else this.attributes.set(name, String(value));
  }
  getAttribute(name: string): string | null {
    const key = dataKey(name);
    return (key ? this.dataset[key] : this.attributes.get(name)) ?? null;
  }
  removeAttribute(name: string): void {
    const key = dataKey(name);
    if (key) delete this.dataset[key];
    else this.attributes.delete(name);
  }
  hasAttribute(name: string): boolean {
    return this.getAttribute(name) !== null;
  }
  contains(node: unknown): boolean {
    for (let at = node as Child | null; at; at = at.parent) if (at === this) return true;
    return false;
  }
  focus(): void {}
  getContext(): null {
    return null;
  }
  /** Descendants matching a compound selector: an optional tag, then `.class` and `[attr]` or `[attr="value"]` parts. */
  querySelectorAll(selector: string): FakeElement[] {
    const tag = /^[a-z0-9]+/i.exec(selector)?.[0]?.toUpperCase() ?? null;
    const classes = [...selector.matchAll(/\.([\w-]+)/g)].map((m) => m[1]!);
    const attributes = [...selector.matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)].map((m) => [m[1]!, m[2]] as const);
    const found: FakeElement[] = [];
    const walk = (node: FakeElement) => {
      for (const child of node.children) {
        if (
          (tag === null || child.tagName === tag) &&
          classes.every((c) => child.classList.contains(c)) &&
          attributes.every(([name, value]) => child.hasAttribute(name) && (value === undefined || child.getAttribute(name) === value))
        )
          found.push(child);
        walk(child);
      }
    };
    walk(this);
    return found;
  }
  querySelector(selector: string): FakeElement | null {
    return this.querySelectorAll(selector)[0] ?? null;
  }
}

/** Installs a `document` that makes fake elements; returns what puts the old one back. */
export function install(): () => void {
  const before = (globalThis as { document?: unknown }).document;
  (globalThis as { document?: unknown }).document = {
    activeElement: null,
    createElement: (tag: string) => new FakeElement(tag),
    createTextNode: (text: string) => new FakeText(text),
  };
  return () => {
    (globalThis as { document?: unknown }).document = before;
  };
}

/** The element as `HTMLElement`, for the functions under test. */
export const html = (element: FakeElement): HTMLElement => element as unknown as HTMLElement;
/** A fake element as the functions under test return it. */
export const fake = (element: HTMLElement): FakeElement => element as unknown as FakeElement;
