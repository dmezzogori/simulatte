# Layout files, stages and diagnostics

This page is the reference of the layout beyond the network: layout files and their precedence over code,
stages that build a model from layout values, the hashes, the diagnostics of a `LayoutError`, and the layout
in a trace. Use it when you edit a layout file, read a preparation error or compare two runs' layouts.

[Layouts and networks](../explanation/layouts.md) explains physical and presentation data, which this page
relies on. The network itself is in [Network declarations](network-declarations.md).

## Creating the layout

| Call | Use |
|---|---|
| `env.layout` | the environment's layout, created on first read |
| `Layout(env, file=path, limits=...)` | creates it with a layout file or with limits |
| `Layout.from_dict(env, data, limits=...)` | the same, from a dict in the file's format |

Call the constructor before the first read of `env.layout` and before activation; afterwards it raises
`LayoutError`. In a managed run, with `simulatte run`, Studio or an experiment, the driver creates the layout
and passes it to your `build(env, layout, params)`.

## Placements

`layout.place(entity, **fields)` sets the placement of an entity in code.

| Field | Value |
|---|---|
| `position` | `Point(x, y)`, in metres |
| `rotation` | degrees, counter-clockwise around the centre |
| `footprint` | `Footprint(width, depth)` |
| `obstacle` | true to make a lattice go around it |
| `ports` | port name to `Port(...)` |
| `visual` | a mapping of presentation values, such as `color` and `label` |

`layout.flow([a, b, c])` tells the automatic placement the order in which entities follow each other. It
draws no random number and calls no code of yours.

## Precedence

A value is resolved **automatic, then code, then file**, leaf by leaf: a file changes one field and leaves
the others to the code.

- A list replaces the whole list.
- `{"$unset": true}` in a file removes an optional value set by the code. Required values cannot be unset.
- `layout.load(path)` replaces the file layer. `layout.save(path)` writes the file layer as its author wrote
  it, entries without a target included.
- An unknown key, an unsupported `schema_version` and a number that is not finite fail validation.

```python { .run }
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from simulatte import Environment, Layout
from simulatte.layout import Point
from simulatte.server import Server

with TemporaryDirectory() as directory:
    path = Path(directory) / "layout.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "placements": {"press": {"kind": "server", "position": [4, 2, 0], "visual": {"label": "File label"}}},
            }
        )
    )
    env = Environment(seed=7)
    layout = Layout(env, file=path)
    press = Server(env=env, capacity=1, name="press")
    layout.place(press, position=Point(0, 0), visual={"color": "blue", "label": "Code label"})
    placed = layout.prepare().values.data["placements"]["press"]
    print(tuple(placed["position"]), dict(placed["visual"]))
    env.close()
```

```text
(4.0, 2.0, 0.0) {'color': 'blue', 'label': 'File label'}
```

The file's position and label win; the colour, which the file does not mention, stays the code's.

### Names in a file

A file addresses an entity by its id. Give explicit names to the entities a file controls.

| Case | Result |
|---|---|
| a presentation edit of an entity with a generated id | accepted, with a warning |
| a physical value for an entity with a generated id | rejected |
| a placement whose entity does not exist | kept, with an `orphan-placement` diagnostic |
| a placement of the wrong kind | set aside whole |

No nearby entity is ever guessed as a replacement.

## Stages

A stage is a function that builds part of the model from layout values, so that a file edit can change what
is built. It declares every value it reads.

```python { .run }
from simulatte import Environment, Layout
from simulatte.layout import Footprint, Point
from simulatte.server import Server

with Environment(seed=7) as env:
    layout = Layout.from_dict(
        env,
        {"schema_version": "1.0", "placements": {"hall": {"kind": "server", "footprint": {"width": 9}}}},
    )
    hall = Server(env=env, capacity=1, name="hall")
    layout.place(hall, position=Point(0, 5), footprint=Footprint(6, 2))
    width = layout.ref("placements", "hall", "footprint", "width")
    machines = []

    @layout.stage("machines", reads=[width])
    def make_machines(ctx):
        for i in range(int(ctx.physical(width) // 3)):
            machine = Server(env=ctx.env, capacity=1, name=f"machine-{i:02}")
            layout.place(machine, position=Point(i * 3, 0))
            machines.append(machine)

    layout.prepare()
    print(layout.physical(width), [machine.id for machine in machines])
```

```text
9.0 ['machine-00', 'machine-01', 'machine-02']
```

The code says the hall is 6 m wide and the file says 9, so three machines are built.

| Subject | Rule |
|---|---|
| declaring | `@layout.stage(name, reads=[...], after=[...])`; `layout.ref(*path)` names a value |
| reading | `ctx.physical(ref)`; an undeclared read fails |
| order | stages run in declaration order, after those named in `after` |
| what cannot be read | a stage cannot read its own output, a later stage's, or an automatic value |
| placements | a stage's placements are complete when it ends; a later stage cannot add a field to them |
| names | a non-empty string; `declare` is reserved |

Once a stage reads the graph, later stages may attach components to existing nodes and cannot change what the
network is generated from: the grid, the network, obstacles, connectors, overrides.

`layout.on_bind(name, callback, reads=[...])` registers a hook that runs after validation, with `ctx.physical`,
`ctx.graph` and `ctx.node`. After preparation, `layout.physical(ref)` reads only values that a stage or a hook
declared.

A value read with `physical` is canonical: lengths are floats, rotations are modulo 360, and maps iterate in a
fixed order. Equivalent files therefore give the same model.

## Hashes

| Hash | Identifies |
|---|---|
| `physical_hash` | the physical inputs the model consumed, and the bindings of components to nodes |
| `full_hash` | the effective presentation and network data |
| `layers_hash` | also the layers as their authors wrote them |

They are separate from the digest of the run. Two runs with one `physical_hash` ran on the same floor.

If you give a run a `Provenance.source` hash of your model's files, leave the layout file out of it, so that a
presentation edit does not change the identity of the source.

### Changing presentation after a run

`reresolve_presentation(bundle, file_layer)` applies an edited layout file to the bundle of a run that
exists.

| The edit is | Result |
|---|---|
| presentation only | `requires_rerun` false, and a new `bundle` with the same `physical_hash` |
| physical | `requires_rerun` true, the `changed_paths`, and no bundle |

```python { .run }
from simulatte import Environment
from simulatte.layout import reresolve_presentation
from simulatte.server import Server

with Environment(seed=7) as env:
    layout = env.layout
    cutting = Server(env=env, capacity=1, name="cutting")
    packing = Server(env=env, capacity=1, name="packing")
    layout.flow([cutting, packing])
    result = layout.prepare()
    view = reresolve_presentation(
        result.bundle,
        {"schema_version": "1.0", "placements": {"cutting": {"kind": "server", "visual": {"color": "blue"}}}},
    )
    print("rerun needed:", view.requires_rerun)
    print("same floor:", view.bundle.physical_hash == result.physical_hash)
```

```text
rerun needed: False
same floor: True
```

It runs no code of the model and generates no network. The file layer you pass is complete: an override of
the earlier file that it leaves out is gone.

## Versions

| Version | Of | When |
|---|---|---|
| `1.0` | files and bundles | the base format |
| `1.1` | files and bundles | a [traffic field](network-declarations.md#traffic-fields) is used: `passing`, `length`, `block_length` or `zones` |
| `1.2` | bundles only | the model has a stand, a rack, a staging area, a dock or a production line |

- `save()` writes `1.1` only when a `1.1` field is present. A `1.0` file with a `1.1` field is an error that
  names the field.
- The Python and the Studio readers open all three.
- A bundle's `algorithm` names its automatic placement: `layered-v3` for a `1.2` bundle, `layered-v2` for one
  with a vehicle size or a facility bound to a node, `layered-v1` otherwise.
- A bundle recorded by an older version with a `warehouse` entity is refused by the Python reader, with the
  diagnostic `legacy-warehouse`. Studio still opens it and skips the warehouse.

The JSON Schema of layout files is packaged:
`importlib.resources.files("simulatte.layout.schema").joinpath("layout-v1.schema.json")`.

## Diagnostics

A `LayoutError` is a `ValueError` with a tuple of `diagnostics`. A successful preparation gives its warnings
in `result.diagnostics`. Read the `code`, not the message.

| Field | Holds |
|---|---|
| `code`, `severity`, `message` | what happened |
| `path`, `related_paths` | where, as tuples of keys; an empty path is the whole layout |
| `stage`, `target` | the stage or hook and the entity, when known |

| Code | Raised for |
|---|---|
| `missing-handle`, `foreign-handle` | a handle that resolves to nothing, or a node, a graph or a handle that is not this layout's |
| `blocked-connector` | a connector that cannot reach the network |
| `unreachable-required-path` | a `require_path` pair without a route; its path is `("required_paths", "<index>")`, the index as a string |
| `physical-auto-read` | a physical read of an automatic value |
| `undeclared-physical-read`, `non-prior-stage-read` | a read that a stage did not declare, or of a value not yet built |
| `frozen-layout-input` | during preparation, a change to a value that an earlier stage owns or that was already read |
| `late-network-edit` | during preparation, a change to the grid, the network, an override, an obstacle or a connector after the network was generated |
| `required-input` | a required value that is absent or unset when it is used |
| `generated-override-target` | an override that targets a node or a piece generated by `block_length` |
| `lifecycle-error` | a call at the wrong time, such as a change after preparation or a constructor after activation |
| `schema-error` | invalid file data |
| `legacy-warehouse` | a bundle of an older version with a `warehouse` |
| `invalid-layout` | any other validation failure |

The warnings do not stop preparation:

| Code | Warns of |
|---|---|
| `orphan-placement` | a placement without an entity |
| `kind-mismatch` | a placement whose kind differs from its entity's; it is set aside |
| `non-placeable-target` | a placement of a kind that has no place on the floor, such as a job or a fleet |
| `placement-overlap` | two explicit placements that overlap |
| `node-position-ignored` | a position given for a node: graph coordinates win |
| `unknown-flow-target` | an entry of `layout.flow` that names an entity that is absent or not placed automatically |
| `generated-id-presentation` | a presentation value in a file for an entity with a generated id |
| `stale-zone-member` | a zone member that matches nothing |
| `stale-override` | an override that matches nothing |
| `disconnected-network` | a network of more than one connected part |

A failed preparation runs no simulation event and cannot be retried on the same environment.

## Traces

Every trace, at the `full` and the `kpi` level, holds the layout bundle in its first record, and the run
manifest carries its hashes.

- `Trace.layout` is the bundle. It is `None` for a trace recorded by an older version that had no layout, and
  for one of an environment that was never activated.
- `Trace.check()` recomputes the layout's hashes.
- `env.manifest()` before activation reports the layout as `{"schema_version": "1.0", "status":
  "unresolved"}`.
- The first record has a size limit, `TraceRecorder(max_initial_bytes=)`, 64 MiB by default. A model with
  tens of thousands of entities created before activation can reach it; raise it together with
  `ReaderLimits(max_record=)` on the reading side.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from simulatte import Environment, Trace, TraceRecorder

with TemporaryDirectory() as directory:
    path = Path(directory) / "layout.simtrace"
    with Environment(seed=7) as env:
        layout = env.layout
        TraceRecorder(env, path)
        env.run()
    trace = Trace.open(path)
    trace.check()
    print(trace.layout == layout.prepare().bundle)
```

```text
True
```

This block has no Run button, because Python in the browser cannot write a trace.
