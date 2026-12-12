import { renderLegend } from "@simulatte/scene";

// The map's legend (D1), a dock panel beside the scene that covers nothing of the map: hidden until the user shows it,
// then remembered, as the panel layout is, in local storage. Its entries and swatches come from `@simulatte/scene` (`renderLegend`), which draws each swatch with
// the map's own drawing functions.

/** The key of the remembered choice: "1" shown, "0" hidden. */
export const LEGEND_KEY = "simulatte-map-legend-v1";

type Store = Pick<Storage, "getItem" | "setItem">;
/** Local storage, or null where it is not available (storage is optional for preferences). */
const local = (): Store | null => {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
};

/** Whether the legend was last left shown; hidden by default and when storage cannot be read. */
export function legendRemembered(storage: Store | null = local()): boolean {
  try {
    return storage?.getItem(LEGEND_KEY) === "1";
  } catch {
    return false;
  }
}

export interface MapLegend {
  /** The panel's content, placed beside the scene by its host (the controller's Legend dock panel). */
  readonly element: HTMLElement;
  readonly shown: boolean;
  /** Shows or hides it and remembers the choice; `onChange` is told. */
  show(on: boolean): void;
  /** Whether the recording has a map: its legend, or the trail's alone. */
  setMap(map: boolean): void;
}

/**
 * The legend panel: a heading with a button that hides it, and the legend's entries, written when it is shown and
 * removed when it is hidden (a hidden legend holds no swatch canvas). `onChange` hears every change of `shown`, from
 * `show`, from the panel's button or from Escape inside the panel; after those two, which hide the panel that holds
 * the focus, `onDismiss` is called to give the focus back (to the toolbar's toggle).
 */
export function createMapLegend(
  onChange: (shown: boolean) => void = () => {},
  storage: Store | null = local(),
  onDismiss: () => void = () => {},
): MapLegend {
  const element = document.createElement("aside");
  element.className = "map-legend";
  element.setAttribute("aria-label", "Map legend");
  // the panel scrolls: it takes the focus so that the keyboard can scroll it
  element.tabIndex = 0;
  const header = document.createElement("div");
  header.className = "map-legend-header";
  const title = document.createElement("h3");
  title.textContent = "Legend";
  const close = document.createElement("button");
  close.type = "button";
  close.textContent = "Hide";
  close.setAttribute("aria-label", "Hide the legend");
  header.append(title, close);
  const body = document.createElement("div");
  body.className = "map-legend-body";
  element.append(header, body);
  let shown = legendRemembered(storage),
    map = false;
  const write = () => {
    element.hidden = !shown;
    if (shown) renderLegend(body, map);
    else body.replaceChildren();
  };
  const legend: MapLegend = {
    element,
    get shown() {
      return shown;
    },
    show(on) {
      if (on === shown) return;
      shown = on;
      try {
        storage?.setItem(LEGEND_KEY, on ? "1" : "0");
      } catch {
        /* Storage is optional for preferences. */
      }
      write();
      onChange(on);
    },
    setMap(next) {
      if (next === map) return;
      map = next;
      write();
    },
  };
  const dismiss = () => {
    legend.show(false);
    onDismiss();
  };
  close.onclick = dismiss;
  element.onkeydown = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.stopPropagation();
    dismiss();
  };
  write();
  return legend;
}
