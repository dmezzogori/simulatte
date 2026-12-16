/** Data-only layout-v1 metadata. Unknown schema versions remain opaque. No hash verifier or renderer. */
import { validateLayoutDefinition, validateLayoutPatch } from "./layout-schema";
import type { Wire } from "./wire";

export type LayoutBundle = Readonly<Record<string, Wire>> & { readonly schema_version: string };
/** The bundle versions: 1.1 adds `passing` and the zones to the network records, 1.2 is a bundle with a target of a component kind, `KINDS_1_2` (same records as 1.1). */
const VERSIONS: readonly string[] = ["1.0", "1.1", "1.2"];
/** The versions of a layout file, and so of the file layer and the code patches a bundle saves: a file is never 1.2. */
const FILE_VERSIONS: readonly string[] = ["1.0", "1.1"];
/** True for the layout schema versions this reader validates and the viewer draws from the recorded bundle. */
export const isKnownLayoutVersion = (version: unknown): boolean => typeof version === "string" && VERSIONS.includes(version);
const isFileVersion = (version: unknown): boolean => typeof version === "string" && FILE_VERSIONS.includes(version);
/** The names of the automatic placement: `layered-v3` exactly when a target is of a component kind (`KINDS_1_2`), else `layered-v2` exactly when a target carries `size` or `node_ids`. */
const AUTO_ALGORITHMS: readonly string[] = ["layered-v1", "layered-v2", "layered-v3"];
/** The component kinds (the same table as `simulatte.layout.kinds.KINDS_1_2`): each needs `node_ids`, and a bundle with one is schema 1.2. */
const KINDS_1_2: readonly string[] = ["stand", "rack", "staging_area", "dock", "production_line"];
/** The kinds placed by their own outline (`PLACEMENTS` of `simulatte.layout.kinds`): their target carries one, and needs one. */
const OUTLINED_KINDS: readonly string[] = ["rack", "staging_area", "dock"];
const BOUND_KINDS: readonly string[] = ["warehouse", "buffer", "parking_area", "charging_station", ...KINDS_1_2];
const FIELDS = "schema_version algorithms stages topology targets layers dependencies resolved network aliases bindings diagnostics auto leaves required_paths full_hash physical_hash layers_hash".split(" ");
type Map = Readonly<Record<string, Wire>>;
function map(value: unknown): Map {
  if (value === null || typeof value !== "object" || Array.isArray(value)) throw new TypeError("layout requires a map");
  return value as Map;
}
function array(value: Wire | undefined): readonly Wire[] {
  if (!Array.isArray(value)) throw new TypeError("layout requires an array");
  return value;
}
function string(value: Wire | undefined): string {
  if (typeof value !== "string") throw new TypeError("layout requires a string");
  return value;
}
function finite(value: Wire): void {
  if (typeof value === "number" && !Number.isFinite(value)) throw new TypeError("layout numbers must be finite");
  if (value !== null && typeof value === "object") for (const item of Object.values(value)) finite(item);
}

/** Decoded wire maps are already deeply frozen by the trace codec. */
export function layoutOf(value: unknown): LayoutBundle {
  const data = map(value);
  const version = string(data["schema_version"]);
  if (!isKnownLayoutVersion(version)) return data as LayoutBundle;
  if (Object.keys(data).length !== FIELDS.length || FIELDS.some((key) => !(key in data))) throw new TypeError("layout-v1 has missing or unknown fields");
  const algorithms = map(data["algorithms"]);
  if (Object.keys(algorithms).length !== 3 || !AUTO_ALGORITHMS.includes(algorithms["auto"] as string) || algorithms["network"] !== "network-v1" || algorithms["hash"] !== "layout-hash-v1") throw new TypeError("unsupported layout algorithm");
  for (const name of ["full_hash", "physical_hash", "layers_hash"]) if (!/^[0-9a-f]{64}$/.test(string(data[name]))) throw new TypeError(`invalid layout ${name}`);
  for (const name of ["stages", "topology", "targets", "layers", "dependencies", "resolved", "auto", "bindings"]) map(data[name]);
  for (const name of ["aliases", "diagnostics", "leaves", "required_paths"]) array(data[name]);
  const layers = map(data["layers"]);
  if (!isFileVersion(map(layers["file"])["schema_version"])) throw new TypeError("invalid saved file layer");
  const code = array(layers["code"]);
  for (const item of code) {
    const pair = array(item);
    if (pair.length !== 2) throw new TypeError("invalid saved code layer");
    string(pair[0]);
    if (!isFileVersion(map(pair[1])["schema_version"])) throw new TypeError("invalid saved code patch");
  }
  const named = Object.values(map(data["targets"])).map((value) => target(value, true));
  if (algorithmOf(named) !== algorithms["auto"]) throw new TypeError("layout algorithm disagrees with its targets");
  if ((version === "1.2") !== named.some((item) => item.component)) throw new TypeError("layout schema 1.2 is exactly a bundle with a target of kind stand, rack, staging_area, dock or production_line");
  const closure = map(data["dependencies"]);
  if (closure["sealed"] !== true) throw new TypeError("layout dependency closure must be sealed");
  map(closure["bindings"]);
  for (const item of array(closure["queries"])) {
    const query = map(item), descriptor = map(query["descriptor"]);
    if (!["value", "presence", "variant", "membership", "selection"].includes(string(descriptor["kind"]))) throw new TypeError("unknown layout dependency query");
    array(descriptor["path"]).forEach(string);
    const count = query["code_count"];
    if (typeof count !== "number" || !Number.isInteger(count) || count < 0 || count > code.length) throw new TypeError("invalid dependency stage prefix");
    map(query["observed"]); map(query["targets"]);
    if (!["model", "network"].includes(string(query["origin"]))) throw new TypeError("invalid dependency origin");
  }
  if (data["network"] !== null) {
    const network = map(data["network"]);
    for (const name of ["nodes", "edges", "lineage", "adjacency", "weak_components", "strong_components"]) array(network[name]);
    const graph = map(network["graph"]);
    array(graph["nodes"]); array(graph["arcs"]);
    for (const item of array(network["nodes"])) {
      const node = map(item);
      string(node["id"]);
      if (array(node["position"]).length !== 3 || typeof node["enabled"] !== "boolean") throw new TypeError("invalid node definition");
    }
    for (const item of array(network["edges"])) if (![null, "both", "forward", "backward"].includes(map(item)["direction"] as string | null)) throw new TypeError("invalid edge direction");
  }
  details(data);
  finite(value as Wire);
  return data as LayoutBundle;
}

function keys(value: Wire | undefined, required: string, optional = ""): Map {
  const result = map(value), expected = required.split(" "), allowed = (required + " " + optional).split(" ");
  if (expected.some((key) => !(key in result)) || Object.keys(result).some((key) => !allowed.includes(key))) throw new TypeError("invalid layout record fields");
  return result;
}
function strings(value: Wire | undefined): void { array(value).forEach(string); }
function point(value: Wire | undefined): void { validateLayoutDefinition(value, "point"); }
function address(value: Wire | undefined): void { validateLayoutDefinition(value, "address"); }
function patch(value: Wire | undefined): void { validateLayoutPatch(value); }
/** What a target says of the bundle: `versioned` carries an input of `layered-v2` (`size` or `node_ids`), `component` is of a kind of `KINDS_1_2`. */
interface TargetInfo { readonly versioned: boolean; readonly component: boolean }
/** `layered-v3` when one of the targets is of a kind of `KINDS_1_2`, else `layered-v2` when one carries one of its inputs. */
function algorithmOf(targets: readonly TargetInfo[]): string {
  return AUTO_ALGORITHMS[targets.some((item) => item.component) ? 2 : targets.some((item) => item.versioned) ? 1 : 0]!;
}
/** The squared length of the side from `a` to `b`: it must be positive and finite, else the outline is refused. */
function squaredSide(a: Wire, b: Wire): number {
  const [ax, ay] = a as readonly number[], [bx, by] = b as readonly number[];
  const dx = bx! - ax!, dy = by! - ay!;
  return dx * dx + dy * dy;
}
/** Validates a target and says what it carries. */
function target(value: Wire | undefined, named: boolean): TargetInfo {
  const t = keys(value, "kind explicitly_placed" + (named ? " explicitly_named" : ""), "graph_position node_id size node_ids outline");
  validateLayoutDefinition(t["kind"], "id");
  if (typeof t["explicitly_placed"] !== "boolean" || (named && typeof t["explicitly_named"] !== "boolean")) throw new TypeError("invalid target eligibility");
  if (t["graph_position"] !== undefined) {
    if (t["kind"] !== "node") throw new TypeError("graph position requires node target");
    point(t["graph_position"]);
  }
  if (t["node_id"] !== undefined) {
    if (t["kind"] !== "agv") throw new TypeError("bound node requires agv target");
    validateLayoutDefinition(t["node_id"], "id");
  }
  if (t["size"] !== undefined) {
    const size = array(t["size"]);
    if (t["kind"] !== "agv" || size.length !== 2) throw new TypeError("size requires an agv target and a (length, width) pair");
    size.forEach((value) => validateLayoutDefinition(value, "positive"));
  }
  if (t["node_ids"] !== undefined) {
    const ids = array(t["node_ids"]);
    if (!BOUND_KINDS.includes(t["kind"] as string) || ids.length === 0) throw new TypeError("node ids require a facility target and ids");
    ids.forEach((id) => validateLayoutDefinition(id, "id"));
  }
  const kind = t["kind"] as string, component = KINDS_1_2.includes(kind);
  if (component && t["node_ids"] === undefined) throw new TypeError("a target of kind stand, rack, staging_area, dock or production_line requires node_ids");
  if (t["outline"] !== undefined) {
    if (!OUTLINED_KINDS.includes(kind)) throw new TypeError("outline requires a rack, staging_area or dock target");
    const outline = array(t["outline"]);
    if (outline.length !== 4) throw new TypeError("outline must be four points");
    outline.forEach(point);
    for (const [a, b] of [[0, 1], [1, 2]] as const) {
      const length = squaredSide(outline[a]!, outline[b]!);
      if (!(length > 0) || !Number.isFinite(length)) throw new TypeError("outline sides must have positive length");
    }
  } else if (OUTLINED_KINDS.includes(kind)) throw new TypeError("a target of this kind requires an outline");
  return { versioned: t["size"] !== undefined || t["node_ids"] !== undefined, component };
}
function topology(value: Wire | undefined): void {
  for (const group of Object.values(keys(value, "flows shopfloors routings"))) for (const sequence of array(group)) for (const id of array(sequence)) validateLayoutDefinition(id, "id");
}
function nullableDefinition(value: Wire | undefined, name: "capacity" | "positive"): void {
  if (value !== null) validateLayoutDefinition(value, name);
}
function nullableBoolean(value: Wire | undefined): void {
  if (value !== null && typeof value !== "boolean") throw new TypeError("invalid passing flag");
}
function selection(d: Map, o: Map): void {
  const predicate = string(d["predicate"]), members = array(o["members"]), selected: string[] = [], flags = map(o["flags"]);
  strings(members); strings(o["selected"]);
  if (new Set(members).size !== members.length || Object.keys(flags).length !== members.length || members.some((id) => !Object.hasOwn(flags, id as string))) throw new TypeError("invalid selection candidate membership");
  for (const id of members as string[]) {
    const flag = keys(flags[id], predicate === "obstacle" ? "state value" : "state ports"), state = string(flag["state"]);
    if (!["present", "absent", "unset"].includes(state)) throw new TypeError("invalid selection flag state");
    let match: boolean;
    if (predicate === "obstacle") {
      if (state === "present" ? typeof flag["value"] !== "boolean" : flag["value"] !== null) throw new TypeError("invalid obstacle predicate value");
      match = flag["value"] === true;
    } else {
      const ports = map(flag["ports"]);
      if (Object.values(ports).some((v) => !["present", "absent", "unset"].includes(string(v))) || (state !== "present" && Object.keys(ports).length > 0)) throw new TypeError("invalid connector predicate ports");
      match = Object.values(ports).includes("present");
    }
    if (match) selected.push(id);
  }
  if (JSON.stringify(selected) !== JSON.stringify(o["selected"]) || (o["state"] !== "present" && members.length > 0)) throw new TypeError("selection result disagrees with flags");
}
function details(data: Map): void {
  const layers = keys(data["layers"], "code file");
  patch(layers["file"]); patch(data["resolved"]);
  for (const item of array(layers["code"])) patch(array(item)[1]);
  const stages = keys(data["stages"], "stages binders");
  for (const group of Object.values(stages)) for (const item of array(group)) {
    const stage = keys(item, "name reads after");
    string(stage["name"]); strings(stage["after"]);
    for (const value of array(stage["reads"])) {
      const read = keys(value, "kind", "path");
      if (!["value", "graph"].includes(string(read["kind"]))) throw new TypeError("invalid read grant");
      if (read["kind"] === "value") strings(read["path"]);
      address(read);
    }
  }
  topology(data["topology"]);
  const auto = keys(data["auto"], "algorithm data targets topology derived_positions");
  if (!AUTO_ALGORITHMS.includes(auto["algorithm"] as string)) throw new TypeError("unsupported auto algorithm");
  patch(auto["data"]);
  if (auto["algorithm"] !== map(data["algorithms"])["auto"] || algorithmOf(Object.values(map(auto["targets"])).map((value) => target(value, false))) !== auto["algorithm"]) throw new TypeError("auto algorithm disagrees with the bundle");
  topology(auto["topology"]);
  Object.values(map(auto["derived_positions"])).forEach(point);
  const closure = keys(data["dependencies"], "queries bindings sealed");
  for (const value of array(closure["queries"])) {
    const q = keys(value, "descriptor observed code_count targets origin"), d = keys(q["descriptor"], "kind path", "predicate default");
    const kind = string(d["kind"]);
    const fields: Record<string, string> = { value: "state value eligible unset", presence: "state", variant: "state value", membership: "state members", selection: "state members flags selected" };
    const o = keys(q["observed"], fields[kind]!);
    if (!["present", "absent", "unset"].includes(string(o["state"]))) throw new TypeError("invalid dependency state");
    Object.values(map(q["targets"])).forEach(string);
    if (kind === "value") {
      if (typeof o["eligible"] !== "boolean") throw new TypeError("invalid physical eligibility");
      array(o["unset"]).forEach(strings);
    }
    if (kind === "membership") {
      const members = array(o["members"]);
      if (!(members.every((v) => typeof v === "string") || members.every((v, index) => v === index)) || new Set(members).size !== members.length) throw new TypeError("invalid dependency membership");
    }
    if (kind === "selection") {
      if (!["obstacle", "connector"].includes(string(d["predicate"]))) throw new TypeError("invalid selection predicate");
      selection(d, o);
    }
  }
  for (const item of array(data["diagnostics"])) {
    const d = keys(item, "code severity path stage target message related_paths");
    if (!["error", "warning"].includes(string(d["severity"]))) throw new TypeError("invalid diagnostic severity");
    string(d["code"]); string(d["message"]);
    for (const key of ["stage", "target"]) if (d[key] !== null) string(d[key]);
    strings(d["path"]); array(d["related_paths"]).forEach(strings);
  }
  for (const item of array(data["leaves"])) {
    const leaf = keys(item, "path state source schema_default");
    strings(leaf["path"]);
    if (!["present", "absent", "unset"].includes(string(leaf["state"])) || typeof leaf["schema_default"] !== "boolean") throw new TypeError("invalid leaf provenance");
    if (leaf["source"] !== null) {
      const source = keys(leaf["source"], "kind stage");
      if (!["auto", "code", "file"].includes(string(source["kind"]))) throw new TypeError("invalid leaf source");
      if (source["stage"] !== null) string(source["stage"]);
    }
  }
  for (const item of array(data["aliases"])) Object.values(keys(item, "address canonical")).forEach(address);
  for (const item of array(data["required_paths"])) {
    const p = keys(item, "source target path");
    address(p["source"]); address(p["target"]); array(p["path"]).forEach(address);
  }
  if (data["network"] !== null) {
    const network = keys(data["network"], "nodes edges clearance obstacles lineage adjacency weak_components strong_components graph");
    validateLayoutDefinition(network["clearance"], "nonnegative");
    for (const item of array(network["obstacles"])) {
      const obstacle = keys(item, "id owner vertices"); validateLayoutDefinition(obstacle["id"], "id");
      if (obstacle["owner"] !== null) validateLayoutDefinition(obstacle["owner"], "id");
      if (array(obstacle["vertices"]).length !== 4) throw new TypeError("obstacle requires four vertices");
      array(obstacle["vertices"]).forEach(point);
    }
    for (const item of array(network["nodes"])) {
      const node = keys(item, "address id position enabled capacity blockers");
      address(node["address"]); point(node["position"]); strings(node["blockers"]);
      if (node["capacity"] !== null && (typeof node["capacity"] !== "number" || !Number.isSafeInteger(node["capacity"]) || node["capacity"] < 1)) throw new TypeError("invalid node capacity");
    }
    for (const item of array(network["edges"])) {
      const edge = keys(item, "address source target enabled direction speed_limit lineage blockers", "passing");
      for (const name of ["address", "source", "target"]) address(edge[name]);
      array(edge["lineage"]).forEach(address); strings(edge["blockers"]);
      if (edge["enabled"] !== null && typeof edge["enabled"] !== "boolean") throw new TypeError("invalid edge enabled state");
      if (edge["passing"] !== undefined) nullableBoolean(edge["passing"]);
      if (edge["speed_limit"] !== null && (typeof edge["speed_limit"] !== "number" || edge["speed_limit"] <= 0)) throw new TypeError("invalid edge speed");
    }
    for (const item of array(network["lineage"])) {
      const lineage = keys(item, "address children"); address(lineage["address"]); array(lineage["children"]).forEach(address);
    }
    for (const item of array(network["adjacency"])) {
      const adjacency = keys(item, "address edges"); address(adjacency["address"]);
      for (const edge of array(adjacency["edges"])) {
        const pair = array(edge); if (pair.length !== 2) throw new TypeError("invalid adjacency pair"); pair.forEach(address);
      }
    }
    for (const key of ["weak_components", "strong_components"]) for (const group of array(network[key])) array(group).forEach(address);
    const graph = keys(network["graph"], "nodes arcs", "zones");
    for (const item of array(graph["nodes"])) {
      const node = keys(item, "id position capacity"); validateLayoutDefinition(node["id"], "id"); point(node["position"]); nullableDefinition(node["capacity"], "capacity");
    }
    for (const item of array(graph["arcs"])) {
      const arc = keys(item, "source target speed_limit", "passing length"); validateLayoutDefinition(arc["source"], "id"); validateLayoutDefinition(arc["target"], "id"); nullableDefinition(arc["speed_limit"], "positive");
      if (arc["passing"] !== undefined) nullableBoolean(arc["passing"]);
      if (arc["length"] !== undefined) nullableDefinition(arc["length"], "positive");
    }
    for (const item of array(graph["zones"] ?? [])) {
      const zone = keys(item, "id capacity hold_back members"); validateLayoutDefinition(zone["id"], "id"); validateLayoutDefinition(zone["capacity"], "capacity");
      if (typeof zone["hold_back"] !== "boolean") throw new TypeError("invalid zone hold_back");
      for (const member of array(zone["members"])) {
        if (Array.isArray(member)) { if (member.length !== 2) throw new TypeError("invalid zone member pair"); member.forEach((id) => validateLayoutDefinition(id, "id")); }
        else validateLayoutDefinition(member, "id");
      }
    }
  }
}
