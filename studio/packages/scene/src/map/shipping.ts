// The plant's yard and open orders (W100), read from its coordinator's recorded state. A plant recorded before W100,
// and every other model, records neither: the map then has no `shipping`.
import { naturalCompare, type MapModel } from "./model";
import { finite, finiteTime, named, object, text, type Fields } from "./read";

/**
 * An open order of the plant (issued, not completed), as its coordinator records it. Lateness is not recorded: `late`
 * is the frame's time past the order's `deadline`.
 */
export interface OrderItem {
  id: string;
  /** As recorded: `issued`, `released`, `assigned`, `in_yard` or `at_dock`; "" when it is not recorded. */
  state: string;
  /** Seconds; null when not recorded. */
  appointment: number | null;
  deadline: number | null;
  release: number | null;
  /** The pallets the order requires; null when not recorded. */
  quantity: number | null;
  /** Drop-offs made for it in its area so far: progress, never decreasing, not what stands in the area now. */
  staged: number;
  /** Pallets dropped off in its truck so far. */
  loaded: number;
  /** Its staging area and dock, from its assignment; null before it. */
  area: string | null;
  dock: string | null;
  /** Its area was freed (all its pallets picked up from it): the area may hold another order. */
  areaFreed: boolean;
  /** Its truck's arrival in the yard; null before it. */
  truckArrival: number | null;
  /** The truck entity at its dock; null before the truck is admitted. */
  truck: string | null;
  /** The frame's time is past its deadline. */
  late: boolean;
}

/**
 * A truck waiting in the yard: its order, when it arrived, the whole seconds it has waited (at least 0), and whether the
 * frame's time is past its order's recorded deadline, as the Overview calls an order late (false when the order or its
 * deadline is not recorded). Not whether it is past its appointment: with no deviation in the arrivals every truck is.
 */
export interface YardTruck {
  order: string;
  arrival: number | null;
  waited: number | null;
  late: boolean;
}

export interface Shipping {
  /** The trucks in the yard, in the order the yard serves them (as recorded: arrival, then order sequence). */
  yard: readonly YardTruck[];
  /** The open orders, in natural order of id. */
  orders: readonly OrderItem[];
  /** Orders completed since the start of the run, and of those the late ones; null when not recorded. */
  completed: number | null;
  completedLate: number | null;
}

/** The kinds of a coordinator: the generic one and, from W100, a plant's (a plant recorded before W100 has a `coordinator`). */
export const COORDINATORS: ReadonlySet<string> = new Set(["coordinator", "plant_coordinator"]);

/**
 * The ids of the frame's coordinators, in natural order: found once per frame by the projector and handed to
 * `shippingOf` and `openRequests`, so that the state is scanned for them once.
 */
export function coordinatorsOf(state: Readonly<Record<string, Fields>>): string[] {
  const ids: string[] = [];
  for (const id in state) if (COORDINATORS.has(String(state[id]!["$kind"]))) ids.push(id);
  return ids.sort(naturalCompare);
}

function orderOf(id: string, v: unknown, time: number): OrderItem {
  const r = object(v);
  const deadline = finite(r["deadline"]);
  return {
    id,
    state: text(r["state"]) ?? "",
    appointment: finite(r["appointment"]),
    deadline,
    release: finite(r["release"]),
    quantity: finite(r["quantity"]),
    staged: finite(r["staged"]) ?? 0,
    loaded: finite(r["loaded"]) ?? 0,
    area: named(r["area"]),
    dock: named(r["dock"]),
    areaFreed: r["area_freed"] === true,
    truckArrival: finite(r["truck_arrival"]),
    truck: named(r["truck"]),
    late: deadline !== null && time > deadline,
  };
}

/**
 * The yard and the open orders of the frame: those of the first coordinator, in natural order of id, that records a
 * `yard` list or an `orders` map (the plant's, W100); null when none does, as in any recording made before W100. A
 * time that is not finite is read as 0, as for the vehicles' waits. `coordinators` are the frame's coordinators in
 * natural order (`coordinatorsOf`).
 */
export function shippingOf(
  state: Readonly<Record<string, Fields>>,
  frameTime: number,
  coordinators: readonly string[] = coordinatorsOf(state),
): Shipping | null {
  const time = finiteTime(frameTime);
  const id = coordinators.find((key) => {
    const fields = state[key]!;
    return Array.isArray(fields["yard"]) || Object.hasOwn(fields, "orders");
  });
  if (id === undefined) return null;
  const fields = state[id]!;
  const orders = Object.entries(object(fields["orders"]))
    .map(([key, record]) => orderOf(key, record, time))
    .sort((a, b) => naturalCompare(a.id, b.id));
  const lateOrders = new Set(orders.filter((o) => o.late).map((o) => o.id));
  const yard = (Array.isArray(fields["yard"]) ? fields["yard"] : []).flatMap((entry): YardTruck[] => {
    const order = named(object(entry)["order"]);
    if (order === null) return [];
    const arrival = finite(object(entry)["arrival"]);
    return [
      {
        order,
        arrival,
        waited: arrival === null ? null : Math.max(0, Math.floor(time - arrival)),
        late: lateOrders.has(order),
      },
    ];
  });
  return { yard, orders, completed: finite(fields["completed"]), completedLate: finite(fields["completed_late"]) };
}

/** The open order whose truck is at the dock `dock` (state `at_dock`); null when none is, or nothing is recorded. */
export const orderAtDock = (model: MapModel, dock: string): OrderItem | null =>
  model.shipping?.orders.find((o) => o.dock === dock && o.state === "at_dock") ?? null;

/** The open orders assigned to an area of the dock `dock`, in natural order of id; freed areas included. */
export const ordersOfDock = (model: MapModel, dock: string): OrderItem[] =>
  model.shipping?.orders.filter((o) => o.dock === dock && o.area !== null) ?? [];

/** The open order the staging area `area` holds: assigned to it and its area not freed; null when none. */
export const orderOfArea = (model: MapModel, area: string): OrderItem | null => heldOrder(model.shipping, area);

/** `orderOfArea` from the yard and orders alone. */
export const heldOrder = (shipping: Shipping | null | undefined, area: string): OrderItem | null =>
  shipping?.orders.find((o) => o.area === area && !o.areaFreed) ?? null;

/** The open order whose truck is the entity `truck`, as a dock's count names it; null when none is, or nothing is recorded. */
export const orderOfTruck = (shipping: Shipping | null | undefined, truck: string): OrderItem | null =>
  shipping?.orders.find((o) => o.truck === truck) ?? null;

/**
 * The share of its order's pallets loaded in a truck, `loaded / quantity` from 0 to 1, by which the trailer fills; null
 * when the quantity is not recorded or is not above 0.
 */
export const loadedShare = (order: OrderItem): number | null =>
  order.quantity !== null && order.quantity > 0 ? Math.min(1, Math.max(0, order.loaded / order.quantity)) : null;

/** The trucks in the yard whose order is late (past its deadline). */
export const lateTrucks = (shipping: Shipping): number => shipping.yard.filter((t) => t.late).length;

const STAGES: Readonly<Record<string, string>> = {
  issued: "issued",
  released: "released",
  assigned: "assigned",
  in_yard: "in the yard",
  at_dock: "at the dock",
};
/** An order's recorded state in words; a state that is not one of the five is printed as recorded. */
export const stageWords = (state: string): string => (Object.hasOwn(STAGES, state) ? STAGES[state]! : state);

/** `<n> / <quantity>`, or `<n>` alone when the quantity is not recorded. */
const outOf = (n: number, quantity: number | null): string => (quantity !== null ? `${n} / ${quantity}` : `${n}`);
/**
 * `staged <s> / <q> · loaded <l> / <q>`: the drop-offs made for the order in its area so far and the pallets in its
 * truck, against its quantity.
 */
export const orderProgress = (order: OrderItem): string =>
  `staged ${outOf(order.staged, order.quantity)} · ${loadedOf(order)}`;
/** `loaded <l> / <q>` (`loaded <l>` without a quantity): the pallets in the order's truck against what it requires. */
export const loadedOf = (order: OrderItem): string => `loaded ${outOf(order.loaded, order.quantity)}`;
/** `late` past the deadline, `on time` otherwise; "" when no deadline is recorded. */
export const punctuality = (order: OrderItem): string => (order.deadline === null ? "" : order.late ? "late" : "on time");

/**
 * The short naming of an order, for a dock, a staging area or a truck: `<id> · staged <s> / <q> · loaded <l> / <q> ·
 * late` (or `on time`, or nothing without a recorded deadline).
 */
export const orderBrief = (order: OrderItem): string =>
  [order.id, orderProgress(order), ...(punctuality(order) !== "" ? [punctuality(order)] : [])].join(" · ");

/** A time in seconds as the panel prints it: whole seconds without decimals, else one decimal. */
export const seconds = (t: number): string => `${Number.isInteger(t) ? t : t.toFixed(1)} s`;
