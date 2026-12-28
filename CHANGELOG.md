# Changelog

All notable changes to Simulatte are documented here.

## 0.22.0 — 2026-12-28

### Changed

- `Server` accepts a whole number as capacity, also as a float: `2.0` is kept as 2. The documentation of `preempt` says
  what it does: it breaks a tie among requests of equal priority and entry time, and never interrupts a job in process.
- `simulatte view` starts its server with Studio's settings and no longer trusts proxy headers.
- Both trace readers refuse a trace with the samples of a KPI out of order or with a KPI scalar that is not a number, and
  Studio refuses display rules for a KPI without a series, as `Trace` does. No recorder writes such a trace.

### Changed (breaking)

- `Coordinator.request`, `Coordinator.cancel`, `create_pallet`, `remove_pallet`, `Truck(...)` and `Truck.depart` raise
  `RuntimeError`, with nothing changed, when a subscriber of the event bus calls them, as the commands of a fleet do.
  Before, such a call worked while nobody listened to its events; otherwise the run stopped with the model already
  changed. Make the call from a callback of `env.at_settle`.
- `ProductionJob(...)`, `PreShopPool.add`, `remove` and `release`, and `ShopFloor.add` do the same. A job that a subscriber
  released left the pool and never reached the shop floor when anybody listened, for example a digest.
- `Server(capacity=1.5)` raises `ValueError`. It served two jobs at a time and recorded 1.5.
- `PlantConfig.origin` answers `default` or `computed` for a part of a value with that origin; it answered `given`. A part
  that you set with `replace` is `given`, and the other parts keep their origin, so a configuration saved after such an
  edit lists more origins. The format of the file is the same.

### Removed (breaking)

Nothing in the library used these names.

| Removed | Use |
|---|---|
| `Holder.service_time`, also of `Buffer`, `Rack` and `Truck` | `holder.service(position, pallet, agv, operation)`: its `extra` and the durations of its phases. It reads the present battery level of the vehicle, and a buffer with a sampled time draws from its stream |
| `ShopFloor.job_finished_event` | `ShopFloor(on_job_finished=...)`, or the event `job.finished` |
| `Trace.inspect_events()` | `events()` and `observer_events()`, merged by `(t, seq)` |
| `PresentationResult.original_physical_hash` | `physical_hash` of the bundle you passed |
| `ChargingStation.total_recharges`, `ChargingStation.total_occupied_time` | the events `charging.started` and `charging.ended` |
| `simulatte.model.parameter_schema(spec)` | `spec.schema` |
| `ProjectWatcher.acknowledge_layout` | `configure(baseline=...)` |

### Fixed

- The error output of a worker that ends at its start is no longer lost.
- An error while the files of a managed run are prepared is reported as it is, not as a `PermissionError` of the clean-up.
- The folders of a result's artifacts are forced to disk before the result is published, as its other files are.
- The SQLite log works with a clock of `Fraction` times, and the JSON log writes such a time as a number, not as text.
- `RunManifest.complete` is no longer False because a parameter, the time unit or the layout holds the text
  `"unavailable"`.
- A prepared plant configuration that is switched to manual mode is no longer refused for alphas that nobody gave.
- A value set inside a list that the plant's defaults filled, such as `demand.skus.0.id`, is kept. It was computed again.
  The list then no longer follows `sku_count`.
- `Plant.fleet_of` raises `ValueError` for `"AB"`, as documented, instead of returning a fleet.
- `PlantConfig.from_json` raises `ValueError`, not `TypeError`, for a `form` or a `type` that is a list or an object.
- `layout.graph().outgoing` raises `LayoutNotReady`, which says what to do, instead of `AttributeError`.
- Studio reports a damaged trace in the same way after a step forward as after a seek.

## 0.21.0 — 2026-12-25

### Changed

- `severity` of the plant's `Problem` is `"error"` when it is not given.
- `TrapezoidalProfile.motion` computes its values from the arguments alone. It kept those of the last `travel_time`
  call, so `battery_degradation_fn` and `load_speed_factor_fn` are now called once more when both methods are called
  for one segment.
- `max_states` of `ShortestDistanceRouter` and `FastestRouter` bounds the searches a router keeps on each network, not
  those on all networks together. It changes no route. A router used in one environment keeps as many as before; one
  shared by several environments can keep up to that many for each.
- The built-in routers keep and continue their searches also for a `TrafficView` of your own whose `graph` is one that a
  layout built, such as `fleet.graph`, since they read lengths and speed limits from it. On any other graph each request
  is searched afresh, as before.
- `FreeFlowController` is a subclass of `TrafficController`.
- Studio serves its WebSocket with uvicorn's `websockets-sansio` backend, so a start no longer prints the deprecation
  warning of the older one. The `studio` extra needs `uvicorn>=0.52.1`.
- A full disk while Studio saves a layout, or while it stores the state of a session, is reported like every other storage
  failure of the coordinator: with the status `disk_full`, and at once.
- Studio announces the segments of a recording (`trace_available`) for the interactive run only. The browser ignored
  those of an experiment's replications and of replays.
- A project keeps one archive of the Simulatte that runs its replications, not two: about 6 MB less in `.simulatte` for each
  version.
- A file that changes while a managed run reads it (a source, the layout, an artifact) is refused with one wording:
  "changed before reading", "changed while reading" or "changed after reading".
- While a managed run goes on, its trace is stored once in `.simulatte/staging`, not twice. The files there go when the run has
  ended; those of an interactive run, as in Studio, when the next one starts or the project is closed. They stayed until the
  project was next opened, about as large as all finished results together.
- A coordinator and its workers are always the same version of Simulatte, so they no longer negotiate. The failure codes
  `runtime_mismatch` and `worker_capabilities` of a remote replication are gone. A message that repeats a part of a result
  ends the attempt as `failed`; it was ignored. The files of a running attempt are not forced to disk, since an attempt
  does not outlive its coordinator; those of a published result are, as before.
- `simulatte store prune` also shrinks the index file, `.simulatte/index.sqlite`, to its content. `experiment delete` leaves
  the file at its size, with free space that later results use.
- `build_starvation_avoidance_system` releases one job when a server runs out of work: the oldest job of the pool that
  starts on it. It released every such job at once. The results of this system change: in the default shop over 30 seeds
  it holds about 13 jobs on the floor instead of 24, with the same throughput, and the mean tardiness rises by about a
  third. An arriving job whose first server is idle is released at once, as before.
- `Slar` and `SlarLimit` take a postponed job out of the pool together with the decision, so `psp.exited` comes earlier
  among the events of that instant. The digest of a run under these two policies changes; its schedule and KPIs do not.

### Changed (breaking)

- `validate_event` is in `simulatte.entities` instead of `simulatte.events` and takes the entity registry:
  `validate_event(event, env.entities)`.
- `simulatte.digest.project_event_parts` needs `kinds`, the map from the id of each live entity to its kind. It,
  `project_state` and `DigestAccumulator.feed_state` no longer take `presentation_of=None`: leave the argument out.
- `simulatte.intralogistics.lanes.lane_route` takes `lanes`, a mapping from each node of a lane to its `Lane`, instead of
  `lane_nodes`, a set of nodes: pass `fleet.lanes`, which is new, instead of `fleet.executor.lane_nodes`. For
  staging areas without a fleet it is `{node: lane for lane in area.lanes() for node in lane.nodes}`.
- `simulatte.intralogistics.plant.size` takes the configuration alone, `size(base)`, and reads the demand and the
  targets from it. The pallet shares, needed when SKUs differ in production time, are an argument:
  `size(base, pallet_shares=demand_shares(config))`. The reports are the same. An error in the demand fields it reads
  or in a target raises `ConfigError`, as `DemandSummary.from_config` and `Targets.from_config` did.
- `PlantRules` is built with the plant's coordinator, `PlantRules(coordinator)`, and `PlantRules.bind` is gone.
- `PlantCoordinator` needs `racks`, `areas`, `aisles` and `name`, and no longer takes `max_round_decisions` and
  `label`. `ProductionLine` no longer takes `label`. `build_plant`, which builds both, gives them the same values as
  before. A rack, a staging area or a stand of another class than the plant's is no longer refused with a `TypeError`:
  the annotations name the classes.
- `Fleet.assign`, `Fleet.revoke`, `Fleet.replace_pallet`, `Fleet.send` and `Fleet.charge` raise `RuntimeError`, with
  nothing changed, when a subscriber of the event bus calls them: a subscriber only observes. Before, such a call could
  work while nobody listened to the events of the command. Otherwise it could end the run with the command half applied,
  and with an error that named another cause, as for a mission assigned at `parking.entered`. Give the command from a
  callback of `env.at_settle`.
- `ProductionJob` raises `ValueError` for a routing that visits a server twice. Such a job was accepted, but its times are
  kept by server, so the second visit overwrote the first: `time_in_system` and the queue times were too short, and the
  workload that LUMS COR, SLAR-Limit and continuous release compare with their norms was wrong. A `Router` given such a
  routing stops the run at the first such job. The routings of `simulatte.distributions` never repeat a server.

### Removed (breaking)

- The type aliases `simulatte.typing.Sampler` and `simulatte.typing.DiscreteDistribution`, which nothing in the library
  used. Write `Callable[[], T]` and `dict[K, T]`.
- `simulatte.digest.project_event` and `DigestAccumulator.feed_event_parts`: call `project_event_parts` with the parts
  of the event, and give the result to `DigestAccumulator.feed`.
- `simulatte.events.FIELD_OPS`.
- `simulatte.layout.finalize_layout`: `Layout.prepare()` returns the `ResolvedLayout`.
- The argument `placement` of `simulatte.layout.binding.ComponentKind`: leave it out. It had to repeat what the
  layout's own table says of the kind, which is `None` for a kind of your own.
- `PickUpListener`, `DropOffListener`, `StagingListener` and `LoadingListener` of
  `simulatte.intralogistics.plant.holders`: protocols with one implementer each, the plant's production or its
  coordinator.
- `simulatte.intralogistics.travel.TravelHost`: a `TravelExecutor` runs the travels of a fleet's `MissionExecutor`, the
  only class that had the protocol's members. The attributes `graph`, `router`, `traffic_controller`,
  `lookahead_margin`, `parking_areas` and `service_nodes` that `fleet.executor` had for it are read from the fleet.
- The argument `component` of `simulatte.intralogistics.travel.TravelExecutor`: messages are logged under the name of
  its host's class, as they were without it.
- `MissionExecutor.lane_nodes`: the nodes are the keys of `Fleet.lanes`.
- The argument `algorithm` of `ShortestDistanceRouter` and its attribute, with the A* search (`algorithm="astar"`).
  The router searches with Dijkstra's algorithm, which was the default: it keeps its searches between requests and was
  much faster than A*, which kept none. Both find a route of least length; among routes of equal length they could
  choose differently. The option `--router astar` of `benchmarks/large_fleet.py` goes too.
- `TrafficView.length` and `TrafficView.speed_limit`. Read `view.graph.length(u, v)` and
  `view.graph.arc_between(u, v).speed_limit`. A view of your own that answered other values than its graph must show a
  graph that has them.
- `LayoutGraph.distance` and `LayoutGraph.path_distance`, the straight-line distances. Use `math.hypot` on the
  coordinates of the nodes; `length` and `path_length` give the travelled length.
- `DemandSummary` and `Targets` of `simulatte.intralogistics.plant`: `size` reads both from the configuration. To size
  for another demand or another target, change the configuration.
- `Construction.ranking` and `Construction.notices`: the `report` of `prepare_demand` has a `ranking` and `notices`,
  from the expected shares.
- `bases`, `calibrated_specs`, `class_counts`, `exact_shares`, `fingerprint`, `mono_probability` and `target_shares` of
  `simulatte.intralogistics.plant`, helpers of the preparation of the demand. `demand_shares`, `prepare_demand` and the
  records of `construct_profiles` and `calibrate` hold what they computed.
- `Controller.listens()` and `PlantController.listens()`, which had no effect: the round reads the `listens` of each
  slot. An override in a controller of your own did nothing and can go.
- `PlantView.start_node`: `PlantView.node` takes the same arguments and gives the same node.
- `PlantView.releasable`: compare `order.release` with `view.now`.
- `PlantView.commitment_states`, `COMMITMENT_STATES` and `CommitmentState`: `view.commitment(pallet)` gives the order of
  a pallet, and `pallet.holder` says where the pallet is.
- `ShippingOrder.used`: a position whose pallet has left it again is `order.dropped(position)` with
  `position.pallet is None`.
- `MissionExecutor` is no longer exported by `simulatte.intralogistics`. Each fleet makes its own, as `fleet.executor`,
  which stays; the class is in `simulatte.intralogistics.mission`. Use the commands and queries of `Fleet`.
- Messages of Studio's WebSocket that the browser never sent: `view.select` and with it the field `selected_view` of the
  state, `workers.get`, `layout.validate` and `layout.write`. The state has the workers in `workers`, and a layout is
  checked and saved with `PUT /api/layout/validate` and `PUT /api/layout`.
- The request `GET /api/experiments/<run>/results` of Studio. The message `comparison.get` returns the same report, and
  `simulatte experiment results <run> --json` prints its intervals and comparisons.
- The command `simulatte worker --stdio`. `simulatte run`, `experiment`, `replay` and `studio` start their workers
  themselves, on your machine and on remote ones.

Names of production control that had no effect, or that nothing in the library used. The digests, the KPIs, the events
and the traces do not change. The upgrading note has a table of the replacements.

- `BaseJob` and `JobType` of `simulatte.job`, and `job.job_type`: `ProductionJob` is the class of every job and has all
  the members of `BaseJob`.
- `job.current_server`: the server where a job on the floor waits or is processed is `job.unfinished_routing[0]`.
- `job.rework` and `job.release_evaluations`, which the library never changed: keep such a value in a dictionary of
  your own, by job.
- `job.virtual_lateness`, `job.virtual_tardy`, `job.virtual_early`, `job.virtual_in_window` and
  `job.would_be_finished_in_due_date_window`: compare `job.slack_time`, the time left to the due date.
- `ShopFloor.maximum_wip_value` and `ShopFloor.maximum_shopfloor_jobs`, which were always 0: take the largest value of
  `wip_ts` and `job_count_ts` of a `ShopFloorTimeSeries`.
- `MaterialCoordinator`, the argument and attribute `material_coordinator` of `ShopFloor`, the argument and attribute
  `material_requirements` of `ProductionJob`, and `ProductionJob.get_materials_for_operation`: a before-operation hook
  that waits for the materials, given after the other hooks, gives the same run.
- `ShopFloor.signal_job_finished`: the shop floor triggers `job_finished_event` itself. Register a function with
  `on_job_finished`, or wait for the event.
- `simulatte.shopfloor.Dispatcher`: `ShopFloor.attach_dispatcher` takes any object, as it did.
- The argument `retain_job_history` of `Server`, `Scenario.build_floor` and `build_immediate_release_system`, which
  filled a private list: a function given to `ShopFloor.on_processing_end` receives each job and the server it leaves.
- `pure_job_shop_routing`, `general_flow_shop_routing` and `pure_flow_shop_routing` of `simulatte.distributions`: call
  the classes they returned, `PureJobShopRouting`, `GeneralFlowShopRouting` and `FlowShopRouting`, with the same
  servers.
- `simulatte.distributions.RunningStats`: use the `statistics` module of Python.

### Fixed

- `BuiltinDemand.check`, and so `build_plant`, refuses saved profiles whose construction record was made under other
  parameters also with `profile_mode` `automatic` and `concentration_mode` `advanced`, as `prepare_demand` does. With
  `profile_mode` `manual` it no longer reads a construction record that stays beside the profiles, so a prepared
  configuration switched to manual profiles is accepted after an edit of a construction parameter.
- `LayoutBundle.from_dict` refuses a damaged bundle with `LayoutError`, as documented. Many damages raised a `KeyError`, a
  `TypeError`, an `AttributeError`, an `OverflowError` or a plain `ValueError`. A target's `graph_position` with two numbers
  is refused too; it was read as if the third were 0.
- `BuiltinDemand.check` and `prepare_demand` report saved `profiles` that are not a list, in automatic mode too, as the problem
  `profile_record`. The first accepted them, the second raised a `TypeError`.
- `ParkingArea` refuses a `capacity` that is not a whole number. With 0.5 the area had no place.
- `Fleet.assign` accepts a mission from a position of a holder of your own, whose `approach` is the position's node
  alone, into a staging row, when that node is a junction of the row. It was refused as `unreachable`.
- A layout file, and `reresolve_presentation`, accept a presentation edit of an entity with a generated id when the
  network reads that entity: an obstacle, or a port with a connector. The edit was refused as a physical override, or,
  with `passing` on the connector, as a field that schema 1.0 does not allow. Physical edits are refused as before.
- A worker's heartbeat for the previous attempt that arrives after the next one has started no longer ends the next
  attempt as `failed`.
- A replay requested right after another one, on a coordinator with one free slot, no longer fails with "Every compatible
  slot is busy; replay again when one is idle". An attempt is over when its result is published, before its slot has
  removed the attempt's files; the slot counted as busy until then. The new replay now waits for the slot to finish.
  It still fails when every slot has an attempt in progress or a request waiting.
- A release rule of your own beside `Slar` or `SlarLimit`, called when an operation or a job ends, no longer stops the run
  with `ValueError: ... not found in the pre-shop pool`: it could release a job that the policy had already postponed.
- `ConWIP` releases in order of due date also when a job arrives. After `wip_cap` was raised during a run, the next arriving
  job took a free place although jobs with an earlier due date waited. The arrival now fills all free places. Runs with a
  constant cap do not change. A direct call of `ConWIP.on_arrival_release(job, psp)` can release other jobs than the one
  passed.
- `Server.average_queue_length` counts the jobs waiting now, up to the current time. It left out the time since the queue last
  changed, so it was too low while jobs waited: by about 0.6 % on average in runs of 100 time units and 0.01 % in runs of
  5000. A request withdrawn while it waits is counted until it leaves, no longer until the next change of the queue.
- No vehicle rests at a holder that is built late: a `Buffer` or a holder of your own class built during the run, and any
  holder built in an `env.on_activate` callback that runs after the fleet's. Its nodes are service nodes of the fleets, like
  those of a holder built before. `fleet.send(agv, node, "rest")` to them is refused (`target_is_service_node`), and with a
  `ReservationController` the stock rest slots move an idle vehicle off them. Vehicles rested there, and the next one waited
  until they made way. A rest slot of your own that leaves a vehicle there fails the run (`stay_on_service_node`), as at
  every other service node. A holder class of your own must set `self.env` before it makes its positions.
- A `StagingArea` built in an `env.on_activate` callback that runs after the traffic controller or a fleet has read the rows
  raises `RuntimeError`. The area was built, but the fleets did not know its rows: `fleet.executor.lanes` left them out, a
  route could lead through a row, and a vehicle could start in one. Register the callback before you build the traffic
  controller and the fleets, or build the area before activation.
- `Runner.run` accepts an `extract_fn` that returns None. It raised `RuntimeError: Missing simulation result` after all
  runs had ended.
- The SQLite log stores every warning of a trace recorder; the second one ended the run with `IntegrityError`. In the
  column `seq` these rows count down from -1. `env.log_db.query()` returns such a warning at the place where it was
  written, no longer before all other records of the same time.
- A worker whose name begins with `_`, `.` or `-` runs replications. The first one sent to it stopped the experiment, local
  replications included, with `Invalid slot name`. A name that is too long for the names of its slots is refused when
  `workers.toml` is read.
- A remote worker without uv, or without its copy of Simulatte, is always reported with the code `uv_missing` or
  `runtime_missing` and the message that says what to do. When the remote command ended very fast, the failure said only
  "Worker channel closed".
- A run no longer fails when another program connects first to the local port that Simulatte opens for a moment to start a
  model. Tools that look at every new port do so now and then. The attempt ended as `failed`, for example with "Expecting
  value: line 1 column 1 (char 0)", and a replication was not tried again. A connection without the token of the start is
  now closed.
- The failure of a worker that ends at its start keeps the end of what the worker printed, as documented. That text could be
  missing or cut.
- When `uv sync` fails on a remote worker, the failure keeps what uv printed. Text from ssh, such as the banner that many hosts
  show at login, replaced it.
- `simulatte experiment status`, `results`, `resume`, `cancel` and `delete` say that the store has no run with the given id.
  They printed only the id.
- The utilization series of a `FleetTimeSeries` that is attached after the run has started is right: each point is the mean of
  the vehicles' `utilization()`. The collector counted the time between its creation and its attachment to the wrong state.
- Each plot of `ShopFloorTimeSeries`, `ServerTimeSeries` and `FleetTimeSeries` has a figure of its own. With a backend whose
  `show()` leaves the figure in place, such as Agg, or with `plt.ion()`, a plot was drawn over the one before. An empty figure
  that you have prepared, for example with `plt.figure(figsize=...)`, is used as before.
- Studio refuses to save an experiment file under a name that not every system accepts, such as `night?`. A project that
  held one could no longer be scanned, so Studio listed no experiment file.
- Studio goes on passing events to the browser after one that fails, and reports the failure among the diagnostics. Before,
  no later event arrived until Studio was started again.
- Studio's notice that experiment files changed names every file that was added, edited or removed. It could leave out one
  that was edited just before a scan of the project.

## 0.20.0 — 2026-12-18

The reference plants have vehicles with a body, and passing on a two-lane arc can cost time: a passing speed, off
unless you set it, slows a vehicle where it passes an oncoming one. Studio draws two-lane traffic in two lanes. The
site is rewritten as user documentation, and the plant's rules have plain names. The results of the transverse and
the load reference plant change, and so do the values of `Problem.rule`; see "Changed (breaking)" and the upgrading
note.

### Added

- **A passing speed.** `ReservationController(passing_speed=None)`: with a speed given, a vehicle granted a segment
  of an arc declared `passing=True` while another vehicle holds it in the opposite direction crosses that segment
  under a lower speed cap, the one that covers a stretch of the mean of the two vehicles' length plus gap at the
  passing speed and the rest at its usual speed. The decision is taken at the grant and travels with it as
  `Granted.passings`, a tuple of the new `Passing(segment, stretch, speed)`. `None`, the default, changes nothing.
  Routers, estimates, the sizer and energy reserves do not anticipate passing.
- **Bodies in the plant.** `network.passing_speed` (m/s, optional, off when absent, no default) and
  `fleets.<f>.vehicle_width` (m, optional, for drawing only; under shared management A and B must agree on it).
  `validate` gives two new warnings: `vehicle_blocks_junction`, for a fleet whose `vehicle_length + min_gap` is
  above the distance from a service point it uses to its junction, and `passing_speed_unused`, for a passing speed
  while every vehicle is a point.
- `benchmarks/plant_reference_table.py` and `benchmarks/plant_deadlock_survey.py` take `--point-vehicles`, which
  runs the reference plants with the point vehicles of 0.19.0 (refused with `--family swap`).

### Changed

- **Studio draws two-lane traffic in two lanes.** At true size a vehicle on an arc where vehicles can pass is drawn
  half a lane to the right of the line of nodes in its direction of travel; a vehicle at rest about to take such an
  arc is drawn already turned towards it; vehicles at rest on one node of such a strip are drawn side by side. Its
  label, ring, wait line, route, picking and focus follow. Node ids and the marks of two-way lanes appear from the
  zoom at which a metre is as long as a vehicle symbol, and not before true size, so a map whose vehicles are
  longer than 1 m opens at true size without them.

### Changed (breaking)

- **The reference plants have vehicles with a body.** In `sr01_config()` to `sr04_config()` every vehicle is 2.0 m
  long and 0.8 m wide with a gap of 0.5 m, and `network.passing_speed` is 0.5 m/s. Their configuration hashes
  change, and so do the results of the plants where vehicles share the floor: the transverse plant and the load
  plant, whose traffic waits rise, and the published table of reference results. The plant examples build the
  same vehicles. The printed output of `plant_realistic.py` and of the program of the how-to "Size a plant"
  changes; that of `plant_mini.py`, `plant_reference.py`, `plant_warehouse.py` and `plant_user_policy.py` does
  not, and the recording of `plant_mini.py` shows the new vehicles. The overrides
  `fleets.<f>.vehicle_length = 0`, `fleets.<f>.min_gap = 0`, `fleets.<f>.vehicle_width = None` for A, B and C,
  and `network.passing_speed = None` give back the configurations and results of 0.19.0.

- Every `Problem.rule` of the plant is a plain name (`invalid_value`, `high_utilization`, ...), also in the
  bracketed label of `str(problem)` and of `ConfigError`. The plant's configuration reference lists them and the
  upgrading note maps the old values.
- Messages of the plant, of the fleet and of lane zones, and the plant's KPI descriptions, state their rule in words
  and carry no identifier. The messages for a file written by an older version say so and what to do.
- The plant benchmarks name their scenarios `sr01`, `sr02`, `sr03a-constant` and `sr04`; `--sr04-observation` is
  `--load-observation` and `--policy as-first-worded` is `--policy no-aisle-reservation`. The Studio bench reads
  `STUDIO_BENCH_TIMEOUT_MS`.

### Removed (breaking)

- `PLANT_RULE_IDS` and the `rule_id` key of the inputs of a plant diagnosis: the rule name is the identifier.

### Fixed

- A contained process whose descendants have all exited but are not yet reaped no longer fails with `Invalid child
  exit status` on macOS: the guardian took the `EPERM` that macOS gives for a signal to such a group as an error.

### Documentation

- The site is rewritten as user documentation in nine sections (Get started, Production control, Intralogistics,
  Plant warehouse, Observe and experiment, Studio, Reference, Project), with a Studio section with screenshots, an
  API reference that shows members, and reference pages that state the rules of the plant and of the fleet layer.
  Old addresses redirect.

## 0.19.0 — 2026-12-12

The intralogistics package moves individual pallets with missions, and every decision of the fleet is taken by a slot
that you fill and that the library checks. Stock is pallets in the positions of holders; a `Fleet` carries out missions
and takes no decision; a `Coordinator` asks a `Controller` of three slots at the end of each instant. Nothing of
0.18.0's aggregate model remains. The times of travels, motion and routing do not change by the move to buffers, but
results, digests, fixtures, KPIs and traces of intralogistics models do; see "Changed", "Removed" and "Migration". The
minimum Python is 3.12.

### Added

- **Pallets and holders.** `Pallet` (id `pallet-<n>`, `sku`, `tags`, `holder`), `Position` (`free`, `reserved` or
  `occupied`, with an exit reservation for the mission that will take its pallet), `Holder` (the base of the entities
  that own positions: `service`, `service_time`, `service_lock`, `check_reachable`, `approach`, `picked_up`,
  `dropped_off`), `Service` and `Phase` (a service in phases: `extra`, `before`, `after`, and `leave`, a timed phase at
  the holder in the mission state `leaving`; an optional exclusive lock), `create_pallet`, `remove_pallet`,
  `live_pallets`, and `Buffer`, the generic holder (positions served from one node, with an optional endless source or
  sink). Conservation holds after every event: each pallet is at exactly one position or on exactly one vehicle. A
  position changes at the physical event, so `pallet.moved` comes at the end of a service.
- **Missions and the fleet.** `Mission` (`mission-<n>`; states `confirmed`, `unloaded_travel`, `picking_up`,
  `loaded_travel`, `dropping_off`, `leaving`, `concluded`, `revoked`), `Fleet` (the vehicles of one `AGVType`) with five
  commands, `assign`, `revoke`, `replace_pallet`, `send` (purposes `rest`, `make_way`, `charging`) and `charge`, each
  validated completely before it changes anything and raising `InvalidDecision(rule, message)` with nothing changed,
  `MissionExecutor`, and `MissionRules`, the hook with which a layer above adds checks inside a command and
  notifications after it. A revocation emits `mission.revoked` and no `mission.state_changed`.
- **The coordinator and its decision round.** `Coordinator` (one per environment) owns the fleets, the open
  `TransportRequest`s (`request`, `cancel`) and a decision round that runs on `env.at_settle` at each instant at which a
  `Trigger` was raised, after every physical update of the instant. `Controller(charging=, dispatch=, rest=)` asks its
  slots in that order; a slot answers a decision (`Assign`, `Revoke`, `ReplacePallet`, `Send`, `Charge`, `Stay`),
  `Wait(until)` (one pending retry per slot) or `None`, and every decision is validated against the state before it is
  applied. A vehicle a `Stay` was applied for is left out of `View.idle_vehicles` until the round's decisions end, so a
  slot that keeps no memory of its answers stops asking about it. A vehicle without a node is listed neither by
  `View.idle_vehicles` nor by `View.ready_vehicles`, and the stock rest slots leave it where it is, as 0.18.0's policies
  skipped it. `View`, the read-only view the slots receive (28 queries, among them `route_cost`, `energy`,
  `standard_target`, `made_way_from`, `move_returned`, `move_ended` and `delayed`). Hooks of a layer above:
  `Coordinator.before_round`, `apply` and `inputs`, `register_rules`, triggers that are members of any `StrEnum`.
  `InvalidDecision` carries the rule and the slot.
- **Stock slots.** Dispatch: `NearestIdle`, `RoundRobin`. Rest: `StayInPlace`, `NearestParking` (both move a charged
  vehicle off its station under any traffic controller; both decide rest once, when a vehicle ends a mission or a
  charge, not at the end of a move of `Fleet.send`, whatever its purpose, `View.move_ended`). Charging:
  `ThresholdThenFull(threshold=0.2, until=1.0)`, `EnergyAware(reserve=0.0, until=1.0)`.
- **Asking again at a release.** A vehicle that must move and for which a stock rest slot finds no move is kept, and
  asked again only when another vehicle releases what blocks it, or a place is freed: `ReservationController` tells the
  coordinator of every release (`Coordinator.released(agv, resources)`), which raises `Trigger.WAY_FREED` for each kept
  vehicle the release concerns; only the stock rest slots listen to it. A traffic controller of your own that controls
  occupancy owes the same notice, or its kept vehicles are asked again only at a `PLACE_FREED`.
- **Typed failures.** `RunFailure` with a kind (`invalid_decision`, `deadlock`, `battery_depleted`, `stalled`) and a
  `Diagnosis` (the instant, vehicles, missions, positions, held and requested resources, and for an invalid decision the
  slot, the decision, the rule and the view's inputs); `fail`, `Environment.failure` and the event `run.failed`.
  Experiments record the kind, the instant, the KPIs up to the failure and the diagnosis (`Missing.diagnosis`) of a
  failed replication, keep it out of every mean and interval, and report counts by kind (`failures_by_kind`, `removed_by_failure`).
- **The settle hook.** `Environment.at_settle(callback, *, describe=None)` runs a callback once the events of each
  instant are processed, before time advances; `Environment.settle_limit` (default 1,000) and
  `Coordinator(max_round_decisions=10_000)` are hard caps, and one more pass or decision fails the run as `stalled`.
  Stepping costs what it did before when no callback is registered.
- **Parking and charging places.** A place is reserved when a move towards it is decided (`ParkingArea.reserve`,
  `ChargingStation.reserve`), taken on arrival (`arrive`) and freed when the vehicle leaves the node (`leave`);
  `ParkingArea.release` gives back a reservation that ends without an arrival. A charge at a full station joins the
  station's first-in-first-out queue (`ChargingStation.request`) and reserves nothing; the vehicle waits in
  `CHARGING_WAIT`, and when a place is freed the oldest request gets it. A charged vehicle keeps its place until it leaves
  the station's node. `StationUse` summarises a station.
- **Interrupted moves.** `assign` and `charge` may name a vehicle on a rest or make-way move: the move stops at the node
  its deceleration allows (`TravelExecutor.stop_node`, `Fleet.start_node`), its parking reservation is released, and the new
  work starts there.
- **Traffic.** `TrafficWait` (the `Wait` of 0.18.0's traffic module), `WaitOnly` (every blocked vehicle waits, no
  deadlock is broken, no idle vehicle is asked to make way) and `StayIdle`; `StandardTrafficPolicy(max_give_ups=3,
  retry_after=1.0)`; `GiveUp(retry_after)` carries a positive delay. An unloaded travel that gives up returns its
  mission to the head of the vehicle's queue; the vehicle stands out the delay in `TRAFFIC_WAIT`, and may be moved out
  of the way meanwhile (the delay keeps running). A charge's travel may give up too, as in 0.18.0: the charge keeps its
  reserved place and counts the give-up against `max_give_ups`, and the vehicle stands out the delay in `CHARGING_WAIT`
  where it stopped, may be moved out of the way, and goes on to the station when the delay or such a move ends; the
  stock rest slots leave a vehicle in a retry delay where it is (`View.delayed`). The give-ups of a vehicle's rest and
  make-way moves count against `max_give_ups` until one of its moves arrives or one of its missions concludes, so a rest
  slot cannot repeat a deadlock without end: past the bound, unless another reaction of the policy resolves the
  deadlock, it stands and the run fails with `RunFailure(deadlock)`. `TrafficKPIs.give_ups`.
- **Vehicles.** The eight exclusive states (`IDLE`, `UNLOADED_TRAVEL`, `LOADED_TRAVEL`, `SERVICE`, `TRAFFIC_WAIT`,
  `OPERATIONAL_WAIT`, `CHARGING_WAIT`, `CHARGING`); `AGVType(compatible=)`, `AGVType(lift=)` with `LiftSpeeds`, and
  `AGVType(battery_capacity=None)`, which switches the battery off (nothing drains, `agv.battery` is `None`, `charge` is
  refused with `no_battery`); `agv.pallet`, `agv.mission` and `agv.queue`; `Battery.consume`.
- **KPIs.** `FleetKPIs`: the time of the fleet's vehicles in each of the eight states (`time_idle`, ...,
  `time_charging`, summing to 1) and `utilization`; `missions`, `throughput`, `mission_time`, `empty_leg_time`,
  `loaded_leg_time`, `mission_distance` (arcs travelled plus the distance of service phases), `request_wait`,
  `energy_consumed`, `energy_charged` and `charges`. `FleetTimeSeries`: `open_requests_ts`, `buffer_fill_ts`,
  `plot_open_requests()` and `plot_buffer_fill()`. A run that fails reports its KPIs over the window up to the failure.
- **Layout.** Components register their kinds with the layout (`register_kind`, `ComponentKind`), instead of the layout
  listing classes; the kinds `buffer`, `stand`, `rack`, `staging_area`, `dock`, `parking_area`, `charging_station`,
  `agv`, `fleet` are registered by their modules. The `buffer` kind is placed beside its node, as a warehouse was.
  `Layout.validate_fleet` is public.
- **Stands, racks, staging areas, docks and trucks.** New holders on the interface above. `Stand` is one position at
  one node. `Rack` has slots by span, place, side and level along an aisle, served from the aisle node of each vertical:
  one exclusive service for each vertical, a `lift` phase before the vehicle's base time and a `descent` after it at the
  vertical speeds of the type (`AGVType(lift=LiftSpeeds(...))`), none at height 0, and the rule `no_lift` for a type
  without `lift` above the floor; it records the vehicle serving each slot (`serving`). `StagingArea` is a grid of rows
  that are lanes, entered and left by the same end (`drop_off` and `pick_up` sides), with the rules `lane_blocked` and
  `lane_conflict`. `Dock` is the place of one truck and `Truck` a holder of `capacity` positions all served from the
  dock's node: a drop-off is a `travel_in` phase with the pallet along half the bed, the base time and the `leaving`
  phase `travel_out`, one vehicle inside at a time (`truck.inside`), with times from the type's speed profile (`v_max`
  of `limits`, else `travel_time`) at the vehicle's battery level, `no_pick_up` for a pick-up, an emptied battery failing
  the run `battery_depleted`, and `depart()`, which removes the pallets and retires the truck, refusing (`ValueError`,
  nothing changed) while a mission has reserved a position, a vehicle is inside or a pallet has an open request. The
  events `truck.arrived` and `truck.departed`, the trigger `Trigger.TRUCK_ARRIVED`, and the rules `no_lift`,
  `lane_blocked`, `lane_conflict` and `no_pick_up`. `RackSlot`, `RackSide`, `Lane` and `Side` describe addresses. A
  `Stand`, `Rack`, `StagingArea` or `Dock` built after the environment's activation raises `RuntimeError`, as `Coordinator`
  does; a `Truck` may be built during a run.
- **Lanes.** Each row of a staging area is a zone of capacity 1 with `hold_back` over its position nodes and its two
  access nodes, declared with the network; the area checks the declaration at activation and refuses any other, a row
  joined to another row, and a node of another staging area's row. A vehicle that finds the row held waits on the node
  before the row's junction, which is a service node, so the way out stays free. The `ReservationController` derives no
  corridor with a node of a row among its nodes, so the row's zone alone governs it (a model without a staging area
  keeps its corridors), nor with a node named in its new keyword `no_corridor` (node ids, empty by default; the
  warehouse plant passes the nodes of its rack aisles, each a zone of capacity 1 with `hold_back`). An unknown id raises
  `ValueError` at activation, whether or not corridors are derived, and a single string raises `TypeError`. Routers
  know nothing of rows: every router call of the fleet layer composes the router's route outside the rows with the
  row's path (`lanes.lane_route`), keeps the plain route when it already has that shape, and a vehicle leaves a row by
  the end it entered; `Fleet.revoke` checks the routes of a mission that follows the revoked one
  from the start it would get (`unreachable`). The stock dispatch slots now also ask the origin's and the destination's
  `check_reachable`, and `View.first_free` answers `None` for a holder that is no longer live (a departed truck), so
  they are usable with every holder. Known limits: through traffic toward a vehicle waiting for a row on a two-way aisle
  can close a cycle (a deadlock under `WaitOnly`); lanes are fixed at activation. A step aside by a vehicle whose travel
  enters a row never stops on either junction of that row, and a mission that interrupts a rest or make-way move does
  not start on a junction of the row its first travel enters while the move's route has a later node: the move goes on
  to the first later node that is not one (`Fleet.start_node(agv, pick_up=)` and `View.node(agv, pick_up=)` give it).
- **Layout kinds and schema 1.2.** The placement `"outlined"`: a rack, a staging area and a dock carry an `outline`
  (four corners the component computes from its nodes) and are placed at its centre, with the rectangle's rotation and
  footprint; a stand is placed beside its node. A bundle with a target of kind `stand`, `rack`, `staging_area`, `dock` or
  `production_line` is schema 1.2 and its placement is named `layered-v3`; layout files keep 1.0 and 1.1, and a `truck` is
  never placed. An outline whose heading is not a multiple of 90 degrees takes its corners from libm `cos` and `sin`
  (and a derived heading and the rotation from `atan2`), so its corners, centre, footprint, rotation and hash are not
  pinned across platforms.
- **Events.** `pallet.created`, `pallet.moved`, `pallet.removed`, `position.reserved`, `position.released`,
  `mission.confirmed`, `mission.started`, `mission.state_changed`, `mission.revoked`, `mission.concluded`,
  `service.started`, `service.phase`, `service.ended` (only for a service with a phase or a lock), `request.opened`,
  `request.closed`, `decision.applied`, `charging.reserved`, `charging.requested`, `charging.left`, `parking.reserved`,
  `parking.released`, `run.failed`. The state of a vehicle records its `pallet`, `mission` and `queue`; a buffer records its
  `pallets`, `skus`, `reserved`, `exits` and `capacity`; a coordinator records its open `requests`. The plant model adds
  `order.staged` and `order.loaded` (a pallet dropped off in an order's staging area, and into its truck), and
  `request.opened` and `request.closed` touch the `requests` of both coordinator kinds. An entity class with a kind of its own
  takes the touches declared for the kinds of the classes it derives from (`simulatte.entities.base_kinds`), so a
  `Coordinator` subclass of its own kind opens and closes requests in debug mode; the catalog is unchanged.
- **`build_simple_system`** returns a `SimpleSystem` (`coordinator`, `fleet`, `agvs`, `source`, `sink`,
  `charging_station`, `parking_area`, `graph`) built on two buffers; `system.transfer(sku)` opens a request and raises
  `ValueError` naming the SKU and the source when the source has no pallet of it left.
- **Studio.** The map draws buffers with their fill, a vehicle's pallet and its mission's arrow from origin to
  destination, the eight vehicle states, and in the Overview's Goods section counts of missions by state and the
  transport requests nobody has taken. Studio's reader
  still opens recordings of 0.18.0 and skips their warehouses and orders. A rack, a staging area and a dock are drawn
  to scale at their footprint with their fill (a rack per vertical and, at true size, per slot; a dock with the
  truck inside it), a stand and a production line as small footprints (a line's stand as its output square), and a
  truck entity is drawn only inside its dock (the yard's small truck at true size is a symbol, not a truck entity), as
  a truck seen from above: a violet trailer that fills with brown from the cab
  as pallets are loaded, and a cab at the dock's closed end; an empty dock is its bracket alone. The Overview has a line and the click detail a description for each of them,
  and a selection relates the vehicles whose mission starts or ends at one of a holder's positions. A frame budget for
  100 vehicles and 2,000 rack slots is measured (about 6 ms at the 95th percentile of the scene's work, against 16.7 ms).
  A recorded frame of the small reference plant (`sr01_config()`) is a fixture and a compared screenshot; a rack whose verticals stand
  closer than its bay, as the plant's do, has its cells meet halfway between them. The experiment's table of missing
  replications shows a failed replication's kind, instant and diagnosis, and the message a replication in error ended
  with. The map's texts are placed so that they do not overlap: facility names, counts and node ids give way to one
  another and to the facilities' boxes and are hidden rather than overprinted, and vehicle labels give way to them,
  to one another and to the vehicles, keep their place while a vehicle moves as long as that place is free (or, with
  none free, as long as it is still the best left), and are never hidden. A parking area and a charging station count
  the places held, taken or reserved for a vehicle on its way, on the map and in the Overview; their Overview line gives
  the count of reserved places and the click detail names the vehicles that hold them and a station's queued requests.
  A plant's yard and orders are shown: the count `yard · N trucks` beyond the closed ends of the docks (and a small
  truck in outline beside it at true size), with how many of its trucks serve a late order, one past its deadline
  (`yard · 2 trucks · 1 late`, then in amber; the fit keeps room for the widest yard text, estimated rather than
  measured with the host's fonts, so the fitted view is the same on every host, and a seek cuts no yard text except on
  a canvas under about 487 pixels wide, where the widened margin is at most half the canvas, or with 100 or more
  trucks waiting), a dock's count that names the order its truck serves and its progress (`order-1 · 4 / 5`; the
  Overview's line of the dock gives the same, `D2 · T1 · order-1 · loaded 4 / 5`, and the truck's bed capacity only
  for a truck that serves no order), a trailer that fills by that progress, so a truck whose order is complete looks
  full, a dock's or staging area's count in amber while its order is past its deadline, and in the Overview a Yard
  section (the trucks waiting, for how long, and which are late) and an Orders section (the open orders with their
  state, appointment, area, dock, pallets staged and loaded and whether they are late, and the orders completed so
  far); the click detail of a dock, a staging area and a truck names their orders. The map has a **Legend**, a panel
  beside the map that the toolbar's button shows and hides (remembered by the viewer; the offline player has it too; a
  map fitted to the window is fitted again when it is shown or hidden, so it hides nothing of the map), whose swatches
  are drawn by the map's own code: the rack and its two faces, a truck at a dock, an empty dock, the yard, the vehicle
  states, the fleet stripes, pallets and reservations, lanes, held floor, wait lines and the dashed trail. A rack's
  detail says how it is drawn (one rack, two faces, a band on each side of its aisle, whose rows are the levels seen
  from above) and, where the map draws its bands and rows, its occupancy by level.
- **The plant warehouse model** (`simulatte.intralogistics.plant`; neither `import simulatte` nor `import simulatte.intralogistics`
  loads it). The finished-goods warehouse of a production plant, built from one configuration, run with the policies you
  write, and measured by one set of KPIs: production lines, a block of multi-level racks, staging areas whose rows are
  lanes, docks with trucks, and three fleets (A from the lines into the racks, B from the racks into staging, C from
  staging into the trucks), a first version of a warehouse benchmark environment. `PlantConfig` is a frozen tree
  (`demand`, `production`, `docks`, `warehouse`, `network`, `fleets`, `energy`, `run`) with the origin of each value
  (given, default or computed), read from and written to JSON (schema `simulatte.plant-config`, numbers as decimal
  text; a hand-edited dependent default, `skus`, `parking_capacity`, `aspect_ratio` or `mono_sku_percentage`, is
  recomputed unless its entry of `origins` is removed); `validate` lists every problem with its rule id, and warns of a
  transverse warehouse under congestion with `cross_aisle_capacity` 1; `size(demand, targets, base)` computes
  the counts and `k` the configuration leaves out in exact fractions, reports every intermediate value, and warns
  (never an error; `sizing.UTILIZATION_WARNING_THRESHOLD`, 0.85) for each nominal utilisation at or above 0.85 that the
  formulas guarantee neither punctuality nor the absence of queues, as a plant sized with 0.90 for its docks and 0.98 for
  fleet C was late under the named policies. The staging areas counted from the release (`staging`, the
  `AssignAtRelease` assumption) are reported and not warned: the value is 1.246 in the small reference plant by design and 2.2255 in the
  realistic example as first written (an order every 600 s, `k` of 4 hours, counts chosen by hand), which had 1 late
  order of 707 under `AssignAtRelease` on five seeds of a day (2.2713 in the example as it now stands). Two utilisations are
  added and warned, each warning saying what it assumes: the staging areas from the retrieval start
  (`staging_from_retrieval`, a lower bound of the time an area is held; `AssignAtRetrievalStart` holds one longer, from
  its own `T_B(q)`, 1.47 to 1.93 times the sizer's `T_B` in the small reference plant, the load plant and the realistic example,
  plus its margin, one more `T_B(q)` in the reference set)
  and the rack aisles (`aisles`, one active mission per aisle as the named missions policies keep). The realistic
  example as first written with `k` left to the sizer, whose rack of 120 slots has two aisles and which completed 59 of
  138 orders due in a day on seed 101, 56 late, is at 2.471 on its aisles and warned, that example as given at 0.959
  (the example as it now stands is at 0.657, and at 2.06 with `k` left to the sizer);
  `plant_geometry` and `plant_network` give the geometry and the network by one procedure for both orientations (node ids with `:`,
  two-lane backbones, each staging row a lane zone and each rack aisle one capacity-1 hold-back zone with no corridor
  over it, every aisle node a service node). `build_plant(env, config, controller=, demand=)` runs a preflight that
  refuses, naming the slot, a class given instead of an instance and an object without the slot's interface
  (`TypeError`), lists every required slot the controller leaves empty (`PreflightError`), builds the components, the fleets and the
  plant coordinator (the entity kind `plant_coordinator`, id `coordinator`, which records the open `requests`, the
  trucks in the `yard` with their arrivals, the open `orders` with their state, appointment, area, dock, truck and the
  pallets `staged` and `loaded` so far, and the counts `completed` and `completed_late`, so that a trace shows the yard and
  the orders at any instant; only what has happened is recorded, never a truck's arrival before it
  happens), and returns a `Plant`; it uses the environment's seed, and `plant_environment(config)` makes an
  environment with the configuration's seed and warm-up. The plant applies the fixed rules (production of each batch on a
  free line chosen at random, the columns of a staging area, the yard and the dock's admission in the order of
  assignment, commitment at the confirmation of a B mission, departure) and leaves every other decision to a slot:
  `PlantController` holds area assignment, storage and retrieval (helpers the missions slots ask through the view), missions A
  and B, missions C, rest, charging, traffic (a policy of the traffic controller) and routing (a router); the round asks area
  assignment, charging, missions A and B, missions C and rest, in that order, each slot sees `PlantView`, may read the demand's laws from
  `view.config` and never a realisation before its event, and an invalid decision fails the run with the plant's inputs in
  its diagnosis (a storage or retrieval helper's refused answer is shown as the ids it answered). A policy reads only the view's listed queries and the documented fields of what they return; the
  environment, other attributes reached through them and state-changing calls outside an answer are outside the
  benchmark, and the links of the plant's racks, staging areas and line stands, of a fleet and of the plant's rules to
  the coordinator or the production are private; `forbidden_reads(source)` lists the direct forms of the reads
  this forbids in the text of a policy module (an attribute `env` or `coordinator`, another object's private attribute,
  a `getattr` by a computed name), the check the suite holds the reference policies to. Demand is a factory (`DemandGenerator`, `DemandContext`, `check_order`; a violation is a `DemandError`,
  which is not a `RunFailure`; the times are checked as a generator computes them, `appointment >= issue + k`, so
  that `issue + L` with `L = k` always passes) or a `DemandTrace`, a canonical JSON Lines file whose SHA-256 identifies it, which a run
  writes as it issues orders (under `env.artifacts_dir`) and another run replays with no generator. `Plant.attach_kpis()`
  attaches `PlantKPIs` (orders and lateness, with `orders_completed`, a plain count of the orders completed in
  the window beside `orders_due_completed`, which counts the orders whose deadline is in it, yard waits and dock stays, throughput, utilisation of docks, racks and
  staging areas, missions by type, occupancy of the fleets, the time each production line waits for a pick-up as a share
  of the window, `<line id>:pickup_wait_share`, and their mean over the lines, `pickup_wait_share`, and, to show a
  plant that stopped, the age of the oldest traffic wait open at the window's end and the time since the last mission
  concluded) with `FleetKPIs` and
  `TrafficKPIs` of each fleet; a run that fails reports its KPIs over the window up to the failure, and an experiment
  counts it apart by kind and keeps it out of every mean. A run that stands still to its horizon is not a failure in this
  release: the guide shows how to find such replications and exclude them before averaging. Events: `order.*`, `batch.*`, `production.*`, `column.*`, `area.freed`, `commitment.*`, `truck.yard_arrived`,
  `truck.admitted`, `dedication.*`; `production_line` is a layout kind (schema 1.2). Known limits, written out in the
  guide: three or four vehicles on one backbone can deadlock under `WaitOnly` (two examples are pinned) and a policy that
  queues vehicles for one rack aisle or staging row meets that limit (the view answers `row_of`, `vehicle_row` and
  `held_rows` beside `aisle_of`, `vehicle_aisle` and `held_aisles`, a vehicle counted by the node its motion goes to,
  and the example's and the guide's policies keep one active mission per row, for fleet C as for fleet B, and per aisle:
  without the row rule two C vehicles deadlock on the dock node of a dock with one staging area); the parking and
  station swap (two vehicles of one fleet with an active battery, one leaving its station to park while the other leaves
  the parking area to charge) deadlocks under `WaitOnly` at a low rate per charge and is resolved under
  `StandardTrafficPolicy` (pinned by a test); a route that crosses a rack aisle can deadlock under `WaitOnly` with a vehicle
  waiting for that aisle (`aisle_crossing`: 2 of 266 congested `WaitOnly` worlds of the legality benchmark run with
  `AssignAtRelease`, 3 of 30 two-day runs of the load plant (`sr04_config()`) with four shared AB vehicles; no rule is added for it); the same
  1,000 worlds run with the area assignment drawn (456 draw `AssignAtRetrievalStart` as the reference set then had it, with no
  margin and the first free area) had 5
  `WaitOnly` deadlocks, none under `StandardTrafficPolicy` and none illegal, 4 of them under `AssignAtRetrievalStart`,
  one of them `aisle_crossing` at a two-place node: two vehicles on a two-place backbone node waiting for a rack aisle
  that a third, which waits for a place on that node to leave by, holds (it deadlocks under `AssignAtRelease` too, in
  another world, and completes under `StandardTrafficPolicy`; in the review's run over 300 fresh worlds `WaitOnly` deadlocked in 2 of 66
  congested worlds under `AssignAtRelease` and 3 of 66 under `AssignAtRetrievalStart` with no margin and the first free
  area, the standard policy in 0 of 82);
  `StayInPlace` is not among the plant's
  named rest policies (every plant mission ends on a service node, where a `Stay` is invalid under congestion; the
  stock slot sends the vehicle to the standard search's node instead, and under free flow the rule is not checked);
  the length of a vehicle against the rows' junctions and last legs is not checked.
- The plant's built-in demand generator: orders composed from weighted SKU profiles with a concentration per profile,
  profiles constructed from the shares of three SKU classes, the share of mono-SKU orders calibrated, and expected and
  observed summaries (`builtin_demand`, `prepare_demand`, `demand_shares`, `DemandReport`).
- Custom composers for the built-in generator, with the arrival and truck-time draws unchanged when the composer changes.
- A short form of the built-in demand and public reference configurations. `Profiles.automatic(...)` is a composition
  in automatic mode with every value it needs given (four profiles, code shares 0.2, 0.3 and 0.5, pallet shares 0.5, 0.3 and
  0.2, `profile_seed` 9960710, each a keyword), written into the record with origin given; `Profiles(profile_mode=
  "automatic")` alone is refused as before; a keyword that is no field of `Profiles`, or `profile_mode`, raises `TypeError`
  naming `Profiles.automatic()`. `concentration_mode` defaults to `simplified`; `advanced` must be named, and
  profiles of your own that give an `alpha` with no mode named are refused by validation, so that the default never
  discards a concentration you gave. The reference plants are importable: `sr01_config()`, `sr02_config()`,
  `sr03a_config()`, `sr03b_config()` and `sr04_config()` return a new `PlantConfig` each (test data, not a recommended
  plant; none names a policy), and `FixedComposer` is the composer they name.
- The built-in generator draws with the methods of `random.Random`: its demand for a seed was measured equal on CPython
  3.12 to 3.15 and PyPy 3.12 on one platform (macOS arm64) and differs between macOS and Linux in about one stream in 14
  of 400 orders, from one order on, because `math.log` differs in the last place between their maths libraries.
  It is not guaranteed equal across platforms, and a change of interpreter version is not promised either. To compare
  runs across machines, record a demand trace and replay it, and name its hash (`sha256`, which `experiment results`
  lists for each replication) in a published comparison.
- Named reference policies for every plant slot (`REFERENCE_POLICIES`, `policy`, `plant_controller`); no slot has a default.
  - `WaitOnly` stays the reference traffic policy of the reference plants; name `StandardTrafficPolicy` for larger fleets and
    for fleets that charge: over 943 measured runs, which ran `AssignAtRelease`, it failed none, where `WaitOnly` failed 38
    (four vehicles in each fleet, four shared AB vehicles, a small battery).
  - The order of service reserves, within one question, the aisles of a request passed over for the aisle rule against
    younger requests: under `AssignAtRelease` the single line of the small reference plant waits about 77 % longer for a pick-up (1529.3 s
    against 865.9 s over 50 runs; `coordinator/line-L1:pickup_wait_share` 0.425 against 0.241) while completing slightly more orders; it costs
    nothing measurable on the load plant.
  - `AssignAtRetrievalStart(margin_factor=1)`, the reference set's area assignment (`AssignAtRelease`
    stays named, so the registry holds eighteen names in nine slots). An order gets its area once `now >= max(release,
    appointment - (T_B(q) + margin_factor x T_B(q) + margin))`, evaluated left to right (`margin_factor` 1 and `margin` 0
    by default and by the registry's name), `T_B(q)` being a nominal estimate of fleet B's work for the order's pallets, so that the pallets wait in the
    rack and not in the staging areas: under `AssignAtRelease` the racks of a plant the sizer computed for a truckload never
    held more than 6 of 96 pallets. The estimate is not a bound: with no margin (the policy as first built) the load plant's rack held a
    mean of 45.6, 47.2 and 45.8 pallets against 13.7, 14.7 and 15.2 over its three seeds, but about a quarter of its orders
    were staged after their appointment (201 of the 778 staged on its first seed; none late, its allowance being two
    hours), and where lateness is not zero it rose
    (the tutorial's experiment of ten replications: mean lateness 19.5, 16.9 and 16.8 s against 11.7, 10.0 and 10.2 s, and
    11.8, 11.0 and 10.7 s with the margin below, a rise not established: +0.08 s [-0.34, 0.51], +1.02 s [-1.19, 3.24]
    and +0.53 s [-1.14, 2.20] paired by replication; in the transverse plant (`sr03a_config()`)
    under random demand no rise is established: +0.13 ± 0.61 s of mean lateness over 200 paired seeds). So the reference
    set has a margin of one more `T_B(q)`: of the factors 0, 0.25, 0.5 and 1, measured against `AssignAtRelease`
    on ten seeds with the first free area (before the dock rule below, the factors below 1 not measured with it), 1 is
    the smallest whose yard wait in the load plant is within noise (+2.9 s [-2.8, 8.6], 95 % interval of the paired difference),
    and it keeps a rack-stock gain there; `margin` in seconds adds to it. In the realistic plant no
    factor up to 3 was within noise, and the cause was the area chosen, not the margin: with the first free area by
    (dock, area), a late assignment finds many areas free and gives order after order to the lowest dock, whose trucks
    queue in the yard. So `AssignAtRetrievalStart` takes a free area of the dock with the fewest orders assigned and not
    departed (the new query `PlantView.dock_of(area)`); `AssignAtRelease`, which assigns at the release when the
    areas are scarcer, keeps the first free area by design, though its use of the load plant's two docks is uneven and costs it
    yard wait. At factor 1 with the dock rule, against `AssignAtRelease` on the same
    seeds (ten for the choice and ten others to confirm), the late share is the same and the mean yard wait shorter:
    the load plant by 28.7 and 34.3 s, the realistic plant by 12.9 s (interval [-7.1, 32.9], within noise) and 32.5 s; the rack
    holds 25 % to 40 % more on average. The acceptance runs under it: the transverse plant's survey failed 0 of 201 runs at constant demand and
    0 of 200 under random demand; the load plant to `t_1` ran to the end on its three seeds with no failure and no stuck wait
    (with no margin there were 3 on the first seed), 8, 42 and 22 orders staged after their appointment against 8, 41
    and 21 under `AssignAtRelease`, and a mean yard wait of 37.0, 32.5 and 48.9 s against 51.5, 59.0 and 89.4 s.
    `benchmarks/plant_reference_table.py`, `plant_deadlock_survey.py`, `plant_load.py` and `plant_realistic_seeds.py`
    take `AssignAtRetrievalStart:F` for that factor, and the reference table gives the rack stock. The hand-derived chronology of the small reference plant and the pinned regressions name `AssignAtRelease`,
    figures measured before the policy are labelled as `AssignAtRelease`'s, and `plant_policy_safety.py`,
    `plant_deadlock_survey.py` and `plant_load.py` take `--area-assignment`.
  - `EnergyAware` by its registry name takes a reserve that `build_plant` derives from the plant's network, the
    energy of four travels between two charging decisions (a move, a mission's two travels, the way to a station), each
    bounded on the network, with the truck's bed: a mission given to a vehicle on a rest move is not seen by its check
    before a mission, and with the class's reserve of 0 it emptied a battery in 9 of the 278 legality worlds that drew
    it, against none with the derived reserve. A battery too small for that reserve is refused by `build_plant`
    (`ValueError`, whose message gives `E_max`, the bound's metres with D, W and the bed, and the least `E_max` that
    passes, or the `until` to raise when that is the small term, each checked against the refusal's own test). The
    threshold of refusal is not a size to run at, and the refusal says so: a derived reserve above half of `until` warns
    with a `BatteryWarning`, before the build, that the battery is too small to run at (in the realistic plant as first written, with an order every 600 s and a rack of
    seven aisles, 0.05 kWh, a reserve of 0.79, deadlocked under `StandardTrafficPolicy`). `EnergyAware()` given as an object keeps the reserve of 0; give it a reserve of your own when
    vehicles make rest or make-way moves between charges.
- Plant examples and the plant tutorial. `plant_mini.py` is a first plant that is copied and run as it stands: the small
  reference plant and its orders, the reference set by name, three hours, recorded for Studio; the plant guide's first plant is the same
  script and prints `orders_due_completed` beside `orders_completed`. `plant_reference.py` runs the built-in demand
  with named policies, `plant_user_policy.py` one slot of your own among named ones with a demand trace replayed, and
  `plant_realistic.py` a plant of 1,080 rack slots with an active battery, sized from target utilisations: the
  targets that gave the counts it once had by hand (0.7, 0.6 and 0.45 for fleets A, B and C, 0.5 for the docks), each
  one step of 0.05 lower, the lines' target 0.85, a rack of nine aisles (`aspect_ratio=4`, `search_radius=0`) and an
  order every 720 s, so that the sizer counts 4 lines, 6, 8 and 8 vehicles and 6 docks, with `k` of 5 hours given (left
  to the sizer, `k` gives a rack of two aisles) and the reference set's area assignment by name, `AssignAtRetrievalStart`
  with its margin factor 1 and dock rule (with `StandardTrafficPolicy` and `EnergyAware` where the reference set names
  `WaitOnly` and no charging); it prints the sizer's warnings in full. Measured on seeds 3001 to 3010, which tuned
  nothing, a day each: no order late of 1,169 due under the script or with `AssignAtRelease` in its place, nor of 1,275
  with 10 % more orders; against `AssignAtRelease` on the same seeds, the script kept 179 more pallets in the rack on average
  [170, 189] and its trucks waited 23.7 s less in the yard [-44.5, -3.0] (-13.1 s [-28.0, 1.9] with 10 % more orders),
  its lines waiting about 0.03 of the day longer for a pick-up; the examples page gives the table and the three lines
  that record the run for Studio. `benchmarks/plant_realistic_seeds.py` runs the script on seeds (3001 to 3010 by
  default) and prints a Markdown row a seed and totals, with each line's idle share and wait for a pick-up;
  `--area-assignment NAME` and `--interarrival MEAN` run it with another area assignment or with more orders.
  `benchmarks/plant_realistic_compare.py` prints the examples page's tables from two `--json` files of those runs: each
  KPI of both and their difference paired by seed with its 95 % t interval (`simulatte.statistics.paired`).
- A reference table of the named policies in the plant guide: the small reference plant, the one with batteries, the transverse
  plant in four variants and the load plant, on three seeds, under `AssignAtRelease` and under `AssignAtRetrievalStart` (a column of each part, one pair of rows
  for each scenario and seed), with each run's demand trace `sha256`, platform and interpreter, the orders and lateness,
  the missions' times, the production line's wait for a pick-up, the fleets' utilisation, the traffic waits and deadlocks
  and the energy, printed by `benchmarks/plant_reference_table.py` (twenty-four runs in a fresh process each, at most three
  at once, 268 s; the load plant to 1,209,600 s, its warm-up and a window of seven days, `--sr04-observation 2592000`
  for the window of its configuration; `--area-assignments` selects the policies) so that it can be regenerated.
- Known limits of this release, deferred to the one after it:
  - Studio's map draws a vehicle at rest like a moving one (the legend says so), and at true size covers the staging
    cells with node ids and chevrons, prints a line's `L1` inside its output square and sets a parking area's `P` on its
    corner (fitted to the window, the plant reads well).
  - Studio's results panel shows neither `failures_by_kind` nor `removed_by_failure`, and its "Missing pairs (n)" counts
    replications; the Events panel does not follow the cursor; every `simulatte studio` start runs the model again.
  - A stuck wait that lasts to the horizon is not a `stalled` failure, and the triggers that would raise one are not reviewed: no measured
    criterion tells a stuck wait that would clear from one that would not.
  - `benchmarks/layout_safety.py` reports 163 of 600 reservation runs of the generic random worlds in an unresolved
    deadlock under `StandardTrafficPolicy`, as in the measurement made before the plant model; "resolved in every run" is the plant's result only.
  - The load plant is at its ceiling of service, so the named policies differ there on the line's wait for a pick-up, vehicle time
    and yard wait and not on the orders completed; a loaded variant is not added.
  - The `stood_still` label of `plant_deadlock_survey.py`, `plant_policy_safety.py` and `plant_load.py` follows the
    standstill rule as first written and labels demand lulls (71 of the 72 labelled runs of the survey); only the
    guide's filter and `plant_reference_table.py` use the amended rule.
  - The sizer's utilisations are nominal and a warning is a prompt, not a boundary: the rack aisles' value leaves out
    the B vehicle's way out of the aisle, the A vehicle's stay in it after its mission and the moves that cross an
    aisle, and the staging areas' values take the sizer's nominal `T_B`.
  - `plant_reference_table.py` shows each run's demand trace hash and does not write the traces, so a user on another
    platform cannot replay the table's demand; the load plant's drawn demand may differ there.
  - The reference policies' aisle rule counts a vehicle that stands on a cross-aisle node inside an aisle as out of it
    (`PlantView.vehicle_aisle` reads the node a motion goes to), so a second mission can be given into an aisle that is
    still occupied; it is the cause of the `aisle_crossing` deadlock of seed 9961320 under `WaitOnly`, and it predates
    the reference set. The first question of `AssignAtRetrievalStart` computes `T_B(q)` and takes about 2.5 s in the
    realistic plant; an instance that has been asked a question cannot be pickled, so build one for each run.
  - `initial_charge=0.01` of a vehicle empties its battery at 13 s and is neither refused nor warned of; two messages of the
    check on concentrations do not name the cause well (a filled file whose origin is `default` with an `alpha` added by hand, and an
    edited computed alpha).
  - Studio's map: a vehicle's label can lie over a truck's filled trailer, a late staging area is not marked at the
    fitted zoom, the yard is text and cannot be clicked, the Orders list is sorted by id, the legend does not show
    staging areas, parking areas, charging stations, stands and production lines, and the offline player draws a box
    for a trace with no KPIs (`{"kpis": {}}`).
  - Ctrl-C on `simulatte view` ends with a traceback instead of a quiet exit (`cli.py`, around the call of `serve`).
  - The layout knows the kinds that are not placed (the coordinators among them) by name, so a `Coordinator` subclass of
    a kind of its own is placeable, with a 1 x 1 m footprint where a file or code layer places it; a rule by the kind's
    bases would depend on the classes a process has imported, and the layout is also resolved where no model is.
  - Some exports have no API directive in `docs/api/`: 10 of `simulatte.intralogistics` (among them `BUSY_STATES`,
    `Operation`, `create_pallet`, `remove_pallet`, `live_pallets` and `register_rules`) and 22 of
    `simulatte.intralogistics.plant` (its trigger, slot and trace constants such as `PERMITTED` and `REFERENCE_POLICIES`,
    and `BatchState`, `LineState`, `MissionType` and `NodeRole`).
- **Windows.** CI runs the intralogistics, layout and plant tests, the five plant examples as scripts and the docs'
  runnable blocks on Windows with CPython 3.12, 3.14 and 3.15 (the lane `release-windows`, two parts, no coverage, a limit
  of 90 minutes, the longest part measured in the five runs that have the 3.12 jobs, 58 min 43 s, times 1.45). The installation page and the plant tutorial give the commands
  in PowerShell, with a table of what differs from the POSIX ones; a step of the lane in PowerShell runs the tutorial's
  commands for a checkout (a project, the editable install, `Copy-Item`, an example and the here-string piped to
  `uv run python -`), and the docs tests execute the installation page's `record.py`. Text files are read and written as UTF-8: the layout schema and Studio's
  bundled manifests, which Windows read in the system's code page on Python 3.12 to 3.14, and the tests' own files. The
  benchmarks that bound a run by wall-clock time in its own process (`plant_load.py`, `plant_deadlock_survey.py`,
  `plant_policy_safety.py`, `layout_safety.py`, `lane_safety.py`) use `SIGALRM` and run on POSIX only;
  `plant_reference_table.py` and `plant_realistic_seeds.py` run each seed in a spawned process that the parent
  terminates at its limit and that ends itself when the parent is gone (`benchmarks/bounded_runs.py`), so they run on Windows too, and their tests no longer skip
  there. A run cut by the limit is listed as `cut` with no figures, since its process is stopped with what it had
  computed.
- **Documentation.** Two guides, [Pallets, positions and missions](docs/guides/pallets-and-missions.md) and
  [Decision slots, the coordinator and the controller](docs/guides/decisions.md), the intralogistics guide and API
  revised, the four examples, the building tutorial and both agent skills rewritten for the new layer; the guides
  describe the new holders and lanes, the layout guide the kinds and schema 1.2, a fifth example,
  `examples/intralogistics_components.py`, runs a model with a stand, a rack, a staging area and a dock, and a sixth,
  `examples/plant_warehouse.py`, runs the plant model with a policy of your own for every slot. A third guide,
  [The plant warehouse model](docs/guides/plant.md), writes out the plant's configuration, sizer, geometry, fixed rules,
  slots, demand and trace, KPIs, failures, experiments and known limits, and opens with a first plant of about 46 lines
  that prints what a first run shows and why two counts of completed orders differ; the API page has a plant section.

### Changed

- **The minimum Python is 3.12, and `simpy>=4.1.2`.** The floor of SimPy is raised because a run that stopped at
  `run(until=t)` applies the decisions of that instant when it continues, which needs 4.1.2 (it reschedules the stopping
  event) and not 4.1.1. Users of an older SimPy upgrade. The CI matrix, the classifiers and the ruff target follow.
- The PyPy lane of CI and the PyPy row of the `bench` job run on PyPy 3.12 instead of PyPy 3.11, which PyPy no
  longer updates ([pypy/pypy#5838](https://github.com/pypy/pypy/issues/5838)). PyPy 3.11 is no longer tested. NumPy no
  longer supports PyPy and does not install on PyPy 3.12, so the `plot`, `rl` and `all` extras are unavailable there; on
  PyPy the `bench` job installs the branch without extras and `simulatte==0.12.0` without matplotlib and gymnasium,
  which the benchmarks never import. See "Running on PyPy".
- **Travels do no energy planning.** A run plans to its claim horizon whatever the battery: the runs cut by estimated
  energy, the diversion to a charger during a travel, the critical-level stop and the stranded state are gone. Whether and
  where a vehicle charges is the charging slot's decision, at two points: when a vehicle becomes idle and before a queued
  mission starts. A drain that would take the level below zero fails the run with `RunFailure("battery_depleted")` at that
  event: no clamping at 0. The default speed profile still slows a vehicle in proportion to its battery level, so an
  undersized battery shows as a slow vehicle before it shows as a failure.
- **An emptied battery or a level of exactly 0 fails the run when a decision looks at the vehicle's route**, whatever the
  router: a route query of the view (`route_cost`, `energy`), the route checks of a fleet command, a make-way request, the
  standard search for a rest move (`standard_target`), or a travel that finds no route. The causes in the diagnosis are
  `arc`, `idle`, `service` and `empty`. A route query (`route_cost`, `energy`, the fleet's route checks) about a vehicle at
  0 on the node of a charging station of its fleet does not fail (it can charge there) and answers that no route leads
  elsewhere; a request to move it (a make-way request, `standard_target`, a travel that finds no route) fails. A vehicle that nothing looks at keeps the lazy
  accounting of idle power. This changes runs under the default router too.
- **An unresolved deadlock fails the run** with `RunFailure("deadlock")` after `traffic.deadlock` with the action
  `unresolved`; `env.run()` no longer returns with the vehicles waiting. A long wait is not a deadlock: `traffic.wait_stuck`
  stays an event and a count and does not fail the run.
- **Decisions are taken at the end of the instant.** Dispatch, rest and charging are asked after every event of an instant
  has been processed, so the order of events within one instant changes in models that moved to the coordinator; times of
  travel, motion and routing are unchanged. Digests, pinned fingerprints and recorded fixtures of intralogistics models
  change.
- **No vehicle rests on a service node** (a holder's service node, or a charging station's node) under a traffic controller
  that controls occupancy. For a vehicle from which the standard search finds a node, `Stay` there is an invalid decision
  (`stay_on_service_node`), and a controller that decides rest and leaves idle there a vehicle raised `VEHICLE_IDLE` in
  that round fails the run; a vehicle with no way off at that instant stays, and a later instant does not check it again.
  A vehicle whose last rest move ended at this instant where it started (`Fleet.move_returned`) may stay for that instant;
  the stock rest slots do not send the same move again at it, and keep a vehicle with no way off until another vehicle
  releases what blocks it or a place is freed (no timer: the stock rest slots answer no `Wait`, and the `retry_after`
  of their development versions is gone). Moving a vehicle off a service node, which `clear_service_nodes` did, is the rest slot's decision.
- **Make-way goes through the coordinator.** `Coordinator.make_way` serves the traffic controller. A vehicle with decided
  work, its charge queued or a mission's retry delay, is not moved to a node from which the router finds no route to that
  work. A chain of make-way moves ends when the vehicle starts a mission or is idle where it blocks no wait and may stay,
  off a service node, and while it lasts the nodes it made way from are no rest target (`View.made_way_from`). A vehicle
  queued at a full station is moved only off a service node and never sent to park.
- **The idle search answers at once for a vehicle with no way out.** Under `ReservationController` with its own view
  (those exact types), an idle search (a rest or make-way move, `standard_target` with `idle=True`) whose vehicle has a
  blocked resource on every arc leaving its node answers None before step 1: no router is asked, of any type, no route
  is checked and no user code those checks reach is called. Where the whole search would raise (a router that raises,
  or an invalid route of a router of your own) it answers None instead. Under that controller and view an examined
  candidate's first claim is tested for a blocked resource right after its route is checked, once per distinct claim.
  A search that is not idle, and every search under another controller or view, is as before. On the first simulated
  hour of the 100-AGV benchmark, 1,698 of the 3,005 idle searches end this way.
- **`pallet.moved` comes at the end of a service**, after the base time and the holder's `before` phase. A pick-up's
  pallet is on the vehicle from that instant, and a drop-off's pallet is in the position from it.
- **Charging.** `ChargingStation.recharge(agv, target_pct)` charges a vehicle that holds a place (`ValueError`
  otherwise). `charging.ended` means only the end of a charge at a place: it carries no delta and frees no place, and
  the vehicle keeps its place until `charging.left`, when it leaves the station's node; an interrupted charge emits
  none. A vehicle waiting for a place is in `CHARGING_WAIT`, where idle power drains. `ChargingStation(n_slots=)` below 1
  raises `ValueError` naming the station.
- **A router that finds no route** for a travel that the fleet validated raises `ValueError` naming the router (a defect
  of the router or the model), where 0.18.0 ended the travel with `NO_ROUTE`.
- **Layout bundles.** A bundle whose targets include a `buffer` with `node_ids` is named `layered-v2` as one with a
  warehouse was; other bundles keep `layered-v1`, with the same hashes. A bundle with a stand, rack, staging area or dock
  is schema 1.2 and `layered-v3` (see "Added").
- **The Python reader refuses what 0.18.0 wrote with a warehouse.** `LayoutBundle.from_dict` raises `LayoutError` (code
  `legacy-warehouse`) naming the kind `warehouse` for a bundle whose targets have a `warehouse` with `node_ids`, and
  `Trace.open` raises `TraceCorrupted` wrapping it for a trace of 0.18.0 that has one; both messages say that simulatte
  0.18.0 wrote the file, that this version does not read it, and what opens it. Studio's TypeScript reader still opens
  such traces, draws their network, vehicles and facilities, and skips the warehouses and the orders without an error.
- `build_simple_system` takes `source_capacity` and `sink_capacity` where it took inventories and capacities of
  warehouses; the default `Controller` of its coordinator charges at 60 % (a vehicle of the default 100-unit battery fails
  the run after four deliveries with the default threshold of `ThresholdThenFull()`, 0.2).
- **The counts of the fleet collectors are 0, not absent, for a window that was observed.** `TrafficKPIs` reports
  `blocked_time`, `waits`, `stuck_waits`, `deadlocks_resolved`, `deadlocks_unresolved`, `reroutes`, `make_way_moves`
  and `give_ups` in every run that reaches the end of the warm-up, 0 without the event (in 0.18.0 each was left out
  until its first event, so a fleet under `FreeFlowController` reported none), and `FleetKPIs` reports `missions` and
  `charges` also over a window closed at the warm-up (a run that fails at that instant). An experiment's mean of a
  count is now over all the completed replications, a replication without the event counting as 0, where it was over
  those that had one. A run that stops before the warm-up ends reports none of them. Code that read a missing count
  as 0 is unaffected.
- **`simulatte experiment results` names the failures, and `simulatte replay` names an unknown request.** The text
  output lists each replication without a result with its failure kind and the instant of the failure (`-` for another
  error) under a line that counts the failures by kind, where it showed the configuration index, the status and the
  attempt only. `simulatte replay` of an id that the store does not hold exits 2 with `No request <id> in the run store
  of <project>; replay takes the request id of a replication`, and names the request when the id is an attempt id,
  where it printed the bare id (`simulatte run --reproduce` says the same). A replication that ended in an error shows
  the exception's text: `Missing.error`, `error` in `--json`, and an `errors:` section of the text output.
  `build_plant`'s message for a warm-up that differs from `run.warm_up` also says what to set in an experiment.
- **`simulatte experiment results` shows each replication's artifacts by hash and reads a failed replication
  plainly.** Each entry of `replications` in `--json` carries `artifacts`, the SHA-256 of every file the
  replication published (`{"demand-trace.jsonl": "sha256:..."}`, the form of `DemandTrace.sha256`, so a plant's demand
  trace names the demand it faced), and `artifacts_total`; the text output lists the hashes by replication index with a
  line per artifact that says whether the configurations agree at each index. The text names the configuration of a
  replication without a result and of an error by its label, where it printed its index; an error keeps its type
  (`KeyError: 'my bug on order order-6'`, where it printed `'my bug on order order-6'`; `Missing.exception`,
  `exception` in `--json`); the paired table's `missing` column holds the number of missing indices, as Studio shows,
  where it held the indices (still listed in `--json`), and a `removed_by_failure` column follows it; and a line under
  the first table says when its rows are over different replications (`same_replications` false in `--json`).

### Fixed

- `simulatte view` and `simulatte studio` print their address, the line on how to stop them and, with `--no-browser`,
  the one-use link at once when their output is a pipe; before, Python buffered those lines until the server stopped,
  so a program that read the output through a pipe got nothing while the server ran.

### Removed

- The aggregate model: `Warehouse`, `TransferOrder`, `OrderStatus`, the `warehouse` and `order` entity kinds with their
  events, layout placement kind and Studio renderer, and the production kind `order`.
- `FleetCoordinator` and everything that hung from it: `create_order`, `submit`, `cancel`, `add_replenishment_policy`,
  `best_bay`, `agv_report`, `fleet_utilization`, `fleet_time_allocation`, the lifecycle hooks (`on_order_submitted`,
  `on_order_dispatched`, `on_pickup_complete`, `on_delivery_complete`, `on_battery_low`, `on_low_battery`,
  `on_charging_started`, `on_charging_complete`, `on_agv_idle`, `on_cargo_dropped`), `clear_service_nodes`,
  `max_traffic_requeues`, `max_dispatch_retries`, `pending_retry_delay`, `default_metrics` and the pending retry loop.
- The strategies and policies of the old coordinator: `DispatchStrategy`, `DispatchContext`, `NearestIdleStrategy`,
  `RoundRobinStrategy`, `RepositioningPolicy`, `RepositioningContext`, `NearestParkingPolicy`, `StayInPlace.reposition`,
  `ReplenishmentPolicy`, `ReorderPointPolicy`, `LoadRecoveryStrategy`, `ReturnToOrigin`, `ResumeDelivery`, `ranking_route`.
- `OrderEMACollector`, `FleetTimeSeries.plot_pending_orders` and `plot_inventory` (with `pending_orders_ts` and
  `inventory_ts`), and the order KPIs of `FleetKPIs` (`fulfillment_time`, `dispatch_delay`, `travel_time_empty`,
  `travel_time_loaded`, `late_fraction`, `pending_orders`).
- From the vehicle: `AGV.current_load`, `AGV.order`, `AGV.can_carry`, the state fields `load` and `order`;
  `AGVType.weight_capacity`, `volume_capacity`, `compatibility_fn`, `low_battery_threshold`, `critical_battery_threshold`;
  `Battery(low_threshold=, critical_threshold=)`, `is_low`, `is_critical`, `deplete` and `drain`; `AGVState.STRANDED`,
  `Disposition.STRANDED`, the event `agv.stranded` and the stranding branches; the seven states of 0.18.0 (see below).
- From the facilities: `ParkingArea.enter` and `available_capacity`; `ChargingStation.recharge(on_granted=)` and the
  slot wait it served; battery swapping, the last use of the slot protocol of 0.18.0 (`supports_swap`, `swap_pool_size`,
  `swap_time`, `swap_recharge_time`, `total_swaps`, the station's SimPy slot resource and its pool, and the module
  `intralogistics/_resources.py`), with the station's state field `swap_pool` and the field `mode` of `charging.started`
  and `charging.ended`; the `TravelOutcome.NO_ROUTE` outcome; the purpose `clear_node` of a route request and the reason
  `clear_node` of `agv.routed`; the module `intralogistics/warehouse.py` and `order.py`.
- The events `order.status_changed`, `order.assigned`, `order.unassigned`, `fleet.pending_changed`,
  `warehouse.inventory_changed`, `warehouse.slot_changed` and `agv.load_changed`, and their classes (`OrderStatusChanged`,
  `OrderAssigned`, `OrderUnassigned`, `FleetPendingChanged`, `WarehouseInventoryChanged`, `WarehouseSlotChanged`,
  `AgvLoadChanged`). `TrafficKPIs.requeued_orders`. The event `charging.pool_changed` (`ChargingPoolChanged`).

### Migration

| Removed | Replacement |
|---|---|
| `FleetCoordinator` | `Fleet` (vehicles, parking areas, charging stations, traffic controller, router, `lookahead_margin`) and `Coordinator` (the controller and the decision round); `Fleet(vehicles=)` where `fleet=` was, and no `warehouses=` |
| `TransferOrder`, `create_order`, `submit`, `cancel`, `OrderStatus` | `Coordinator.request(pallet, destination)` (a pallet and a destination, one request per pallet; `request.mission` is the mission it was closed with, `Coordinator.cancel` closes it) or `Fleet.assign(pallet, destination, agv)` when you choose the vehicle; the mission's `state` and times (`confirmed_at`, `picked_up_at`, `dropped_off_at`, `concluded_at`) replace the order's status and timestamps |
| `Warehouse` (inventory per SKU, bays, slots, `pick_time=`, `put_time=`) | `Buffer`: pallets in positions served from one node, `capacity`, `initial=`, `source=`, `sink=`, `pick_time=(pallet)`, `put_time=(pallet)`. A warehouse that was both an origin and a destination becomes two buffers on its node (a source and a sink), or one plain buffer with `initial=`; a warehouse with several bays becomes a buffer on each bay a mission uses. `Warehouse.get_inventory_level(sku)` is `len(buffer.pallets(sku))`; `inventory` and `nearest_*_bay` have no equivalent |
| `DispatchStrategy.select(order, fleet, context)`, `NearestIdleStrategy`, `RoundRobinStrategy`, `DispatchContext` | the dispatch slot: `NearestIdle`, `RoundRobin`, or your own object with `listens` and `decide(view)` returning an `Assign`; `View.route_cost(agv, origin, destination, ...)` replaces `context.cost` |
| `RepositioningPolicy`, `RepositioningContext`, `NearestParkingPolicy`, `StayInPlace.reposition` | the rest slot: `NearestParking`, `StayInPlace`, or your own, returning `Send(agv, target, "rest")` or `Stay(agv)` |
| `on_low_battery`, `AGVType.low_battery_threshold`, `critical_battery_threshold`, `Battery.is_low`, `is_critical` | the charging slot: `ThresholdThenFull(threshold=, until=)`, `EnergyAware(reserve=, until=)`, or your own returning `Charge(agv, station, until)` |
| `ReplenishmentPolicy`, `ReorderPointPolicy`, `add_replenishment_policy` | a process of yours that opens transport requests when stock falls (the advanced example has one) |
| `LoadRecoveryStrategy`, `ReturnToOrigin`, `ResumeDelivery` | none: a loaded vehicle never abandons its pallet, and a travel with a pallet never gives up |
| `clear_service_nodes` | the rest slot moves a vehicle off a service node; the round checks it (`stay_on_service_node`) |
| `max_traffic_requeues` | `StandardTrafficPolicy(max_give_ups=3, retry_after=1.0)`; the give-up returns the mission to the head of the vehicle's queue |
| `max_dispatch_retries`, `pending_retry_delay`, the pending queue | none: a request that no vehicle can serve stays open and a slot is asked again at the next trigger or `Wait` |
| the lifecycle hooks of the coordinator (`on_order_submitted`, `on_pickup_complete`, ...) | events: subscribe to `mission.confirmed`, `mission.state_changed`, `mission.concluded`, `request.closed`, `decision.applied`, `charging.*` on `env.bus` |
| `FleetCoordinator.best_bay`, `agv_report`, `fleet_utilization`, `fleet_time_allocation` | `View.route_cost`; `agv.battery_level_now()`, `agv.state`, `agv.utilization()` and `FleetKPIs` |
| `AGVState.STRANDED`, `Disposition.STRANDED`, the event `agv.stranded` (`AgvStranded`) | `RunFailure("battery_depleted")` (the run ends; nothing is stranded) |
| `TravelOutcome.RETRY_FROM_CURRENT_POSITION`, `TravelOutcome.BATTERY_STRANDED` (the outcomes of a travel cut by estimated energy) | none: a travel plans to its claim horizon whatever the battery, so a travel ends `ARRIVED` or `GAVE_UP`, and an emptied battery ends the run with `RunFailure("battery_depleted")` |
| `Battery.deplete(distance, load_weight, speed)`, `Battery.drain(amount)` | `Battery.consume(amount)` (the vehicle's drains go through it: a drain below zero fails the run, with no clamping at 0); `Battery.estimate_energy` keeps the energy of a distance |
| `Battery(low_threshold=, critical_threshold=)`, `Battery.is_low`, `Battery.is_critical` | none on the battery: the thresholds are parameters of the charging slot (`ThresholdThenFull(threshold=)`, `EnergyAware(reserve=)`) |
| `GiveUp()` without a delay, the give-up hook of a travel without one | `GiveUp(retry_after=1.0)`, positive and finite (`ValueError` otherwise); the delay is passed to the travel's give-up hook and kept by the mission |
| `ranking_route` (the ranking of a candidate by its route's cost, which refused a negative or NaN cost) | `View.route_cost(agv, origin, destination, ...)`, which returns the cost as given (`inf` without a route); the stock slots raise `ValueError` naming the router for a negative or NaN cost |
| `FleetCoordinator(default_metrics=, ema_alpha=)` and `coordinator.metrics` (an `OrderEMACollector` attached by default) | no collector is attached by default: `FleetKPIs(fleet).attach(env)`, `TrafficKPIs(fleet).attach(env)` and `FleetTimeSeries(fleet).attach(env)` |
| `AGVState.TRAVELING_EMPTY`, `TRAVELING_LOADED`, `WAITING_LOAD`, `WAITING_UNLOAD`, `CHARGING` (waiting for a slot, then charging) | `UNLOADED_TRAVEL`, `LOADED_TRAVEL`, `SERVICE`, `SERVICE`, and `CHARGING_WAIT` then `CHARGING`; new: `TRAFFIC_WAIT`, `OPERATIONAL_WAIT` |
| `Wait` of `simulatte.intralogistics.traffic` | `TrafficWait` (`Wait` is now the decision of a slot) |
| `NO_ROUTE` (`TravelOutcome`) | `ValueError` naming the router, for a travel its fleet validated |
| `ParkingArea.enter`, `available_capacity` | `reserve`, `arrive`, `leave` and `release`; `available` |
| `ChargingStation.recharge(agv, target_pct, on_granted=)` | the station's places and queue: `reserve` or `request`, `arrive`, `recharge(agv, target_pct)` on the place, `leave`; `Fleet.charge` does all of it |
| `ChargingStation.swap(agv)`, `ChargingStation(supports_swap=, swap_pool_size=, swap_time=, swap_recharge_time=)`, `total_swaps`, the event `charging.pool_changed` | none: a vehicle charges on a place with `recharge`; `charging.ended` is only the end of such a charge |
| `AGV.current_load`, `AGV.order`, `AGV.can_carry(sku, quantity)`, `AGVType.weight_capacity`, `volume_capacity`, `compatibility_fn` | `AGV.pallet`, `AGV.mission`; `AGVType(compatible=)`, a predicate over a pallet or a position, asked with the pallet and with the destination |
| `OrderEMACollector`, `FleetKPIs` order KPIs, `FleetTimeSeries.pending_orders_ts`, `inventory_ts`, `plot_pending_orders`, `plot_inventory`, `TrafficKPIs.requeued_orders` | `FleetKPIs` mission KPIs (`mission_time`, `empty_leg_time`, `loaded_leg_time`, `request_wait`, ...), `FleetTimeSeries.open_requests_ts`, `buffer_fill_ts`, `plot_open_requests`, `plot_buffer_fill`, `TrafficKPIs.give_ups`; `FleetKPIs(fleet)` and `TrafficKPIs(fleet)` take the fleet |
| events `order.*`, `fleet.pending_changed`, `warehouse.*`, `agv.load_changed` | `mission.*`, `request.*`, `pallet.*`, `position.*`, `service.*`, `decision.applied` |
| `build_simple_system` returning `(coordinator, agvs, wh_a, wh_b, graph)`, with `agv_weight_capacity`, `agv_volume_capacity`, `initial_inventory_a`, `initial_inventory_b` | a `SimpleSystem` (`system.coordinator`, `fleet`, `agvs`, `source`, `sink`, ...) with `source_capacity`, `sink_capacity`; `system.transfer(sku)` |
| `agv.routed` reason `clear_node` | `rest` (a rest slot's move off a service node) |
| Python 3.11 | Python 3.12 |
| `simpy>=4.0.1` | `simpy>=4.1.2` (a run stopped at `run(until=t)` applies that instant's decisions when it continues, which needs 4.1.2) |

- Recordings: a trace or layout bundle of 0.18.0 that has a warehouse is not read by the Python reader of 0.19.0 (see
  "Changed"); Studio opens it. Re-record such models on buffers.
- Models whose vehicles had equal types built apart share one `AGVType` object; a fleet has one type, and a model whose
  vehicles really differ builds one fleet per type, under one coordinator.
- A model with charging and no rest slot keeps charged vehicles on their stations: a charged vehicle takes no mission
  until it leaves the station's node, and leaving is the rest slot's decision. Under free flow or `WaitOnly` nothing
  else moves it: under the stock dispatch slots it stands on its station to the end, and nothing fails the run. Under
  `ReservationController` with `StandardTrafficPolicy` a make-way request moves it off and it is idle again; with idle
  power and a battery emptied meanwhile, that request fails the run with `battery_depleted`. Give the controller
  `StayInPlace` or `NearestParking`.
- A `Fleet` command called before `env.activate()` raises `LayoutNotReady`; `Coordinator.request` before activation is
  decided at time 0.
- An `Assign` of a pallet that has an open request must name the request (`Assign(..., request=request)`), else the round
  fails with `request_mismatch`. A request closed by an `Assign` stays closed if its mission is revoked.
- Results, digests, pinned fingerprints, layout hashes of models with buffers and recorded fixtures of intralogistics
  models change; re-record and re-pin them.

## 0.18.0 — 2026-11-30

AGV traffic control, motion and routing for the intralogistics subpackage, and a layout for every model. Travel times
and semantic digests of intralogistics models change with this release, and models are built through the layout only;
see "Changed", "Removed" and "Migration".

### Added

- `ReservationController`: AGVs move on claims over nodes, lane segments, zones and corridors, granted all or
  nothing, in priority and request order, with a fairness rule for opposite directions. Corridors and dead-end
  branches are derived from the graph; vehicles hold what their body covers, from `AGVType.length` and `min_gap`.
  Segments, zones and corridors are `segment` and `zone` entities in traces.
- Waits, deadlocks and their resolution: the `TrafficPolicy` protocol, `StandardTrafficPolicy(reroute_after=30.0,
  max_detour=1.5, max_resolutions=8)` and the reactions `KeepWaiting`, `Reroute`, `StepAside` and `GiveUp`.
  Deadlocks are detected when an AGV starts to wait, and again among the waits left when a member of an unresolved
  deadlock stops waiting (a member whose wait opened into the set and is then in no deadlock gets `on_blocked` and its
  reviews from that instant), and are reported with `traffic.deadlock`; waits that nothing can end are reported with
  `traffic.wait_stuck`. An AGV that gives up a travel before pickup re-queues its order
  (`FleetCoordinator(max_traffic_requeues=3)`, reason `traffic_requeued`).
- Idle AGVs make way for waiting ones (`FleetCoordinator.make_way`, `TrafficController.idle`), move off bays and
  charger nodes (`FleetCoordinator(clear_service_nodes=True)`) and take parking slots when they are sent to a parking
  area. The search for a place to rest skips a node inside a zone or corridor that is closed to the AGV now, so idle
  AGVs do not make way to such a node and around a loop without end. The coordinator also calls
  `TrafficController.idle` when an AGV strands, and the waits it blocks are reviewed at once: the standard policy
  reroutes around it, and a wait that stays is reported stuck even when the stranding released nothing.
- `ChargingStation.n_slots`, `ParkingArea.capacity` and `FleetCoordinator.service_nodes` (the bays of the fleet's
  warehouses and the nodes of its charging stations).
- `Zone(id, members, capacity=1, hold_back=False)` for authored zones; the protocol values `Claim`, `ClaimItem`,
  `ClaimRequest`, `Segment`, `Corridor`, `WaitHooks`, `Wait`, `Blocker`, `Disposition`, `Granted`, `Rerouted`,
  `SteppedAside` and `GaveUp`; `TrafficView` with `branch_root`, `blockers` and `mean_hold` (an exponential average
  of the observed hold times of each resource).
- Motion through nodes: a speed profile with `limits(load_weight, battery_level) -> Kinematics` (as
  `TrapezoidalProfile` has) moves in runs and passes nodes at speed, with claims held one arc plus the braking
  distance ahead (`FleetCoordinator(lookahead_margin=0.0)`). The motion curve `piecewise` describes such runs in
  traces and Studio.
- `AGVType.corner_speed` and `turn_time` (a turning model from the heading change at a node), `AGVType.idle_power`
  (energy drained per unit time outside charging, accounted lazily) and `AGV.battery_level_now()`. The AGV state has
  a `heading` field.
- Routers: the `Router` protocol with `RouteRequest` and `Route`, `ShortestDistanceRouter(algorithm=...)` (the
  default), `FastestRouter` (by travel time) and `CongestionAwareRouter` (a heuristic that penalises busy legs).
  Every route assignment emits `agv.routed`.
- `ShortestDistanceRouter` (Dijkstra) and `FastestRouter` keep the search from each origin and continue it for the next
  destination asked from there; every route, its cost and its `None` and exception cases are those of a search for the
  request alone. A search is kept only for a layout-built graph, an empty `avoid`, a built-in view and the graph's own
  origin node; A* and a request of `CongestionAwareRouter` that carries a penalty are searched on their own.
  `ShortestDistanceRouter(max_states=)` and `FastestRouter(max_states=)` bound the number of searches a router keeps
  (default 1024, the least recently used discarded; 0 turns keeping off). The default bound is a count, not an amount
  of memory: up to about 25 MB per 1,000 nodes for searches by length (CPython 3.14), more with a turning model, and a
  `FastestRouter` whose limits follow the battery (the default `TrapezoidalProfile`) fills it with searches used once;
  a lower `max_states` lowers it. On the benchmark `benchmarks/large_fleet.py` (100 AGVs, 2,562 nodes, reservation
  control) 8 simulated hours take 544 s on a Ryzen 7 3800X; the intralogistics guide gives the figures.
- `LayoutGraph.outgoing(node)`: the arcs leaving a node, each with its target, in the order of `neighbors`.
- `DispatchContext` (`graph`, `router`, `view`, `cost`), the `RepositioningContext` fields `router` and `view` and its
  `cost`, and `FleetCoordinator.best_bay`.
- `Arc.length` (the travelled length, never shorter than the chord) and `Arc.passing` (opposite traffic may pass);
  `LayoutGraph.length`, `path_length` and `subdivide(max_length)`. `subdivide` and the layout's `block_length` split
  an arc into the same number of pieces (without the piece that float noise in the quotient would add) of the same
  length (the parent's length over the number of pieces), so a subdivided graph and its layout twin are the same
  network to the float.
- `TrafficKPIs`: blocked time, waits, stuck waits, resolved and unresolved deadlocks, reroutes, make-way moves and
  re-queued orders of a fleet.
- Layout schema 1.1: `passing`, `network.block_length` (with the address kinds `block_node` and `block_edge`) and
  `network.zones`. Readers accept 1.0 and 1.1.
- `Environment.unschedule(event)` removes a scheduled event from the queue.
- `Explicit(graph, capacities={"N1": 2})` gives single nodes of an explicit graph a capacity, by node id. In
  `Explicit(zones=...)` a member may be a node id or a pair of ids, the segment between the two nodes. Explicit arcs
  keep their `length` (schema 1.1 reads an optional `length` on explicit arcs; see "Changed").
- `build_simple_system(traffic_controller=None, router=None, agv_length=None, agv_width=None)`.
- The example `examples/intralogistics_traffic.py` and a traffic section in the intralogistics guide.
- Studio draws an intralogistics recording as a map: the floor to scale with strips for lanes, a sprite for each kind
  of element, the floor held by traffic, wait lines, a scale bar, an Overview panel and a readable click detail, all read
  from the recorded state at the cursor (see [the Studio map](docs/guides/studio-map.md)). The map has no lane width of
  its own: lanes are drawn at a nominal width from the widest vehicle.
- `AGVType.width` (keyword-only) and `AGVType.size`: the vehicle's size, written to its layout target and used as its
  placement footprint.
- State recorded for the map, kept without subscribers: the `agv` fields `wait` and `route` and `battery_capacity`, a
  parking area's `capacity`, a charging station's `slots`, and the `fleet` counters `waits`, `stuck_waits` and
  `deadlocks`. `agv.routed`, `traffic.wait_started`, `traffic.wait_ended`, `traffic.wait_stuck`, `traffic.deadlock` and
  `agv.move_interrupted` carry deltas for them, and `agv.move_ended` and `agv.state_changed` clear `route` where the
  travel ends (see the intralogistics guide). `count_traffic`, `counter_deltas` and `TrafficCounter` in
  `simulatte.intralogistics.traffic` keep the counters for a custom traffic controller.

### Changed

- **Travel times and digests of intralogistics models change.** A vehicle whose profile reports kinematic limits
  (every `TrapezoidalProfile`) passes intermediate nodes at speed instead of stopping at each, so travel times over
  more than one arc are shorter under both controllers. A profile without `limits` keeps its rest-to-rest timings.
  The durations of a run's arcs are correctly rounded sums (`math.fsum`), so event times are the same floats on
  CPython 3.11, PyPy and CPython 3.12 and later.
  The new `agv.routed` event and the `heading` field enter semantic digests. Recorded results of intralogistics runs
  are not comparable with earlier releases.
- **Layout hashes of models with sized vehicles or node-bound facilities change, and facilities are placed at their
  nodes.** A warehouse, parking area or charging station with no explicit position is placed at the node it is bound
  to instead of in the automatic grid (a warehouse beside its first input bay and away from the network; a parking area
  or charging station centred on its node with a 3 m by 3 m footprint), and an AGV whose type declares a `length` has
  that length by its `width` as its footprint. The layout saves a vehicle's `size` and a facility's `node_ids` in the
  bundle's `targets`, and names the algorithm `layered-v2` exactly when a target has one of them: such bundles have new
  full, physical and layers hashes (the algorithm name is part of all three). Every other bundle keeps `layered-v1`,
  its output and its hashes. Both readers accept both names and the two fields. A facility's position is not part of
  `physical_hash`.
- The semantic digest of every run with AGVs changes: the `agv`, `parking_area`, `charging_station` and `fleet` state
  schemas have the fields above, so they are in the initial state and, for the waits, routes and counters, in the
  deltas. Runs without intralogistics components keep their digests.
- An interrupt received while an AGV moves takes effect at the first node where it can come to rest, with the energy
  of the arcs covered charged; one received while it waits for a claim takes effect at once.
- A critical battery found on arrival at the goal no longer interrupts the travel: it returns `ARRIVED`, and the
  energy check before the next arc handles the battery. An AGV that arrives at its charger with a critical battery
  therefore charges; before, the travel returned a retry and the charge was skipped.
- `agv.move_interrupted` names the node where the AGV came to rest (before, the node it had left), carries no deltas
  (`agv.move_ended` already cleared the motion), and is also emitted for an interrupt received while the AGV waits for
  a claim.
- A run is planned only over arcs whose estimated energy fits the battery and ends at the first node, other than the
  goal, where the estimated level turns critical, so an AGV does not pass a charger at speed with a battery it knows
  will be critical.
- Dispatch, bays, chargers and parking areas are ranked by the fleet's router's cost of the travel that follows. With
  the default router a ranking gives the earlier decision for the same fleet state, except on a graph with an arc
  whose explicit `length` exceeds its chord: the rankings now sum arc lengths where they summed chords. A run as a
  whole can still differ, because the fleet states differ (see the parking slots below). The reachable-charger estimate uses
  the route the router gives and the battery level now. `Warehouse.nearest_input_bay` and `nearest_output_bay` keep
  the chord ranking and are no longer used by the coordinator.
- `DispatchStrategy.select(order, fleet, graph)` is now `select(order, fleet, context)`, and
  the context of `RepositioningPolicy.reposition(agv, context)` gains `router`, `view` and `cost`; `RepositioningContext`
  is frozen. Custom dispatch
  strategies must be updated (see "Migration"). A custom dispatch strategy receives the whole fleet,
  including AGVs that are making way.
- The coordinator takes a parking slot when it sends an AGV to a parking area and gives it back when the AGV leaves,
  under both controllers: `parking.entered`, `parking.left` and the areas' `parked` state now appear in free-flow
  traces and digests. Under free flow `NearestParkingPolicy` therefore sees areas fill and sends AGVs elsewhere, or
  nowhere, so repositioning targets and the dispatches after them change. A custom repositioning policy that names a
  full area gets no move.
- A repositioning that charges on its way and ends elsewhere than its target no longer ends with the AGV idle where
  it charged when no order is pending: the trip is not resumed, and the AGV is asked once where to rest, as an AGV
  that ends a mission there is (the repositioning policy, then the clearance of a service node); a trip of that
  decision that charges again ends where the AGV charged. The same holds for a clearance and a make-way move.
- `order.status_changed` with reason `travel_failed` now means that the router found no route.
- `traffic.reserved` and `traffic.released` carry `resources` (entity ids) instead of `node`; `traffic.wait_started`
  carries `resources`, `blockers` and the reason `occupied`; `traffic.wait_ended` has the reasons `granted`,
  `rerouted`, `stepped_aside`, `gave_up` and `interrupted`; `agv.battery_changed` is also emitted for idle power
  accounted outside a move.
- A `FreeFlowController` serves the network of one environment: registering a fleet of another environment raises
  `ValueError`, and fleets of different environments each take their own controller, as they do by default.
- `Arc.speed_limit`, when given, must be positive and finite (`ValueError` at construction). The kinematic limits a
  run samples are validated when the run starts: a value that is not finite, a negative `decel`, or a `decel` of 0
  for a vehicle that can move raises `ValueError` naming the profile.
- A layout controller is validated by the layout's record of registered resource owners, not by its class.
- The free-flow benchmark (`benchmarks/intralogistics.py`, see `benchmarks/intralogistics-baseline.md`) runs slower
  than in the previous release, because planning runs through nodes costs more per arc than one travel time per arc.
- **Every model is built through its layout.** Every environment has exactly one layout. `env.layout` returns it and
  creates it on first read; activation creates one if nothing did. `Layout(env, file=..., limits=...)` and
  `Layout.from_dict` stay as the way to give the layout a file layer or limits, and must come before the first read of
  `env.layout` and before activation. A script of servers, a shop floor or a production builder needs no layout code,
  and its ids, event order and semantic digest do not change.
- **Traces always carry the layout.** The INITIAL record and the manifest of every trace written by this version carry
  the resolved layout, production-only models included; `env.manifest()` before activation reports
  `{"schema_version": "1.0", "status": "unresolved"}` as its `layout`. `Trace.layout` is `None` only for traces of
  earlier versions, which stay readable by the Python reader, the TypeScript reader and Studio; Studio draws them on
  its fallback grid.
- **The transport network is declared on the layout.** `env.layout.set_network(Explicit(graph) | Lattice(...) |
  Lanes(...))` is the only way to give a model a network. Before preparation a second call replaces the first (the
  last declaration wins, so several regions are declared as their union in one call); after preparation it raises
  `LayoutError`. An environment has one network and at most one controller that controls occupancy; fleets share
  them.
- **Components take handles.** `FleetCoordinator(graph=)`, `ReservationController(graph=)`, `Warehouse(input_bays=,
  output_bays=)`, `AGV(initial_node=)`, `ChargingStation(node=)`, `ParkingArea(node=)` and the `nodes=` mapping of
  `build_simple_system` accept only `layout.graph()`, `layout.node(id)`, `layout.node_at(address)` and
  `layout.port(entity, name)`. A concrete `LayoutGraph` or `Node` raises `LayoutError` (code `foreign-handle`) with a
  message that names what to write.
- **Physical fields exist after preparation.** `agv.current_node`, `fleet.graph`, `controller.graph`, a warehouse's
  bays, `station.node` and `area.node` raise `LayoutNotReady` before `env.layout.prepare()` or `env.activate()`, and
  are read-only afterwards (bays are tuples). The objects are the canonical nodes and graph of the resolved network.
  The nodes are equal to the ones you declared and are different objects, so compare nodes with `==`. The graph is not
  equal to the one you declared, and its arcs are one-way: an arc declared `bidirectional=True` (the default) is two
  arcs of the resolved graph, `arc_between(u, v)` and `arc_between(v, u)`, each with `bidirectional` false and not equal
  to the declared arc; test for the way back with `graph.arc_between(v, u) is not None`. `agv.current_node = node`
  takes a canonical node of the resolved network only. `repr()` of a component never raises.
- **The layout is finalized at activation.** Declaring the transport network after `env.activate()` or the first
  `env.run()` raises `LayoutError`. That includes `build_simple_system(env)`, which declares one, and a component given
  a node handle or `layout.graph()` (a first fleet, for one) when no network was declared before activation. On a
  network declared before activation, an `AGV`, `Warehouse`, `ParkingArea` or `ChargingStation` with handles may still
  be built later and resolves at once, and so may a fleet on the default `FreeFlowController`. A `ReservationController`
  built after preparation raises `LayoutError`, and a fleet on a `ReservationController` built after activation raises
  `RuntimeError`: build it before activation. `env.on_activate(env.step)` now raises `LayoutError` where it raised
  `RuntimeError`.
- `Explicit` keeps `Arc.length`: a length that differs from the chord of the arc's nodes is recorded (schema 1.1 reads
  an optional `length` on explicit arcs, which enters the physical hash), so an arc longer than its chord keeps its
  length, and a graph from `LayoutGraph.subdivide` keeps the lengths of its pieces. With `block_length` the pieces of an
  arc are its recorded length over their count, and a split that would put two block nodes at one position raises.
  Bundles of explicit networks whose lengths are all chords do not change.
- Node capacities and zones are declared with the network: `ReservationController(capacities=, zones=)` are gone, and
  `node_capacity=` stays as the fallback capacity. The zones of a controller are ordered by zone id, and the `members`
  of a `zone` entity list nodes first in id order, then segments.
- `build_simple_system(env)` uses `env.layout` and returns a `GraphRef` as its fifth value. Its AGVs are named
  `vehicle-<i>` (`<prefix>agv-<i>` with a prefix); without a prefix the builder used to leave generated `agv-<n>` ids
  when no layout was in use. Digests of builder models change because of these ids. An `AGV` constructed directly keeps its
  generated `agv-<n>` id unless `agv_id` is given.
- An arc between two nodes at the same position cannot be declared. A lift or a transfer point is modelled with a small
  offset between its nodes and an explicit `length` on the arc. The offset gives the arc a direction, where an arc of
  length 0 left the heading unchanged: with `corner_speed` or `turn_time` on the vehicle type, put the offset along the
  direction of travel, so that the lift adds no turn (an offset across the lane or against it costs a turn).
- Entities created before activation, jobs and orders included, are layout targets with an automatic placement. More
  than `LayoutLimits.max_placements` (100,000) of them raise `LayoutError` at preparation, naming the limit and
  `Layout(env, limits=...)`. The INITIAL record of a recorded run is limited by the 64 MiB of
  `TraceRecorder(max_initial_bytes=)`: 99,990 jobs of two operations on ten servers take about 35 MiB of it (the trace
  file is about 37 MB, or about 63 MB when the recorder is attached before the jobs are created). Entities created
  during the run are not targets.
- A model pays nothing per event for its layout. Activation of a production model takes about 0.5 ms at 10 servers and
  about 50 ms at 1,600 (timings on a development machine). `ResolvedLayout.bundle` and the hashes are built when
  first read: a recorded run builds them once, at INITIAL, and a run that nobody records and whose manifest nobody
  reads never builds them. A model error still raises at preparation.
- A stage or binder name must be a nonempty string without NUL or a lone surrogate; any other name raises
  `LayoutError` where it is declared.
- `env.step()` on an environment that was not activated raises and names `env.activate()`, for every environment.
- `simulatte.intralogistics` loads its names on first use: after a bare `import simulatte.intralogistics` its
  submodules are not attributes (import the submodule or the name), and its event types are registered when the first
  name is used. `import simulatte` still imports neither the layout nor the intralogistics graph.
- `ReservationController(priority_fn=)`, which carries over from 0.17.0, must be a pure function of the model's state,
  and the number of times it is called is not specified. The idle search (`standard_target`, which clears a service
  node, makes way and steps aside) asks the router about every candidate node and then examines the candidates from
  the cheapest up, stopping at the first that passes, so the `priority_fn`, a custom view or controller, and
  `next_claim` are called for the examined candidates only. In a run of this work's acceptance a `priority_fn` that
  draws from a random generator of its own gave a different run in 15 of 20 random worlds, and one of the AGV alone
  gave the same run in all 20. `travel_time` of a profile without `limits` must now be pure, like `limits`,
  `depletion_fn`, `corner_speed` and `turn_time`, since the routers keep searches that used it.

### Fixed

- `env.run()` without `until` ends at the last finite event when an AGV is stalled (an arc with an infinite travel
  time); no timer is left at infinity.
- A run with a serviceable backlog and no AGV that can become idle now ends: the retry loop of the pending queue
  ticks only while a pending order is unserviceable with the built-in dispatch strategies. A run whose last event
  was a retry tick ends earlier, and the time of a `retries_exhausted` failure can move by up to
  `pending_retry_delay`, because the loop restarts when it is needed again.
- An order cancelled at the instant of its dispatch to an AGV already on its origin stays cancelled.
- `agv.stranded` after a charging diversion names the node where the AGV stands, not the node where the diversion
  started, and gives the reason `insufficient_after_charging` only when the AGV charged on the way; an AGV that
  stopped before it reached the charger strands with the new reason `charger_not_reached`.

### Removed

- The node-reservation traffic managers, the path planners and the module `intralogistics/pathfinding.py`, without
  aliases; see the table under "Migration".
- The wait reasons `node_occupied`, `path_delay`, `deadlock_backoff`, `cancelled` and `elapsed`.
- Models built with concrete objects, without aliases: a `LayoutGraph` or a `Node` passed to a component, mutable bay
  lists, `ReservationController(capacities=, zones=)`, a `build_simple_system` that returns a `LayoutGraph`, a second
  network in one environment, and `env.layout is None` as a test for a layout (every environment has one).

### Migration

| Removed | Replacement |
|---|---|
| `TrafficManager`, `PathCheckResult` | `TrafficController`, `Claim`, `ClaimRequest` |
| `FreeTrafficManager` | `FreeFlowController` |
| `ResourceBasedTrafficManager(graph=, env=, node_capacity=, deadlock_timeout=, priority_fn=)` | `ReservationController(graph=, env=, node_capacity=, priority_fn=)` (keyword-only; these four carry over; `priority_fn` must be a pure function of the model's state and the number of times it is called is not specified, see "Changed"); `deadlock_timeout` has no equivalent, see `StandardTrafficPolicy.reroute_after` |
| `PathPlanner` | `Router` |
| `DijkstraPlanner`, `AStarPlanner` | `ShortestDistanceRouter(algorithm="dijkstra")` (the default), `ShortestDistanceRouter(algorithm="astar")` |
| `FleetCoordinator(traffic_manager=, path_planner=)` | `FleetCoordinator(traffic_controller=, router=, clear_service_nodes=, lookahead_margin=)` |
| `DispatchStrategy.select(order, fleet, graph)` | `select(order, fleet, context)` |

`graph=` and every node argument of these replacements take handles of `env.layout`; see the second table below.

- `AGVType.length` is required with `ReservationController`: `register_fleet` raises `ValueError` naming a vehicle
  type without one. `FreeFlowController`, the default, does not need it. With a length of 0 (and no `min_gap`) a node is
  released the instant the AGV leaves it.
- A custom dispatch strategy reads the graph from `context.graph` and can rank AGVs with `context.cost(agv, node)`. A
  custom repositioning policy can use `context.router`, `context.view` and `context.cost(agv, node)`. Code that
  constructs a `RepositioningContext` must pass `router` and `view`; the context is frozen.
- Code that read `agv.battery.level` with idle power should read `agv.battery_level_now()` for the level now.
- Results, digests and recorded fixtures of intralogistics models change (see "Changed"); re-record them. Layout
  files of schema 1.0 load unchanged, and old traces stay readable.
- Pinned fingerprints of intralogistics runs change with the new state fields, and the layout hashes of models with
  sized vehicles or node-bound facilities change with `layered-v2`; re-pin them. A model with no declared vehicle
  `length` and no warehouse, parking area or charging station bound to a node keeps its layout hashes.
- Facilities that were in the automatic grid are now at their nodes. To keep a place you chose, declare it with
  `layout.place(entity, position=...)`, or in a layout file; an explicit position is never moved. Inside a lattice a
  warehouse can cover part of a lane: give it a position.
- `AGVType.width` is keyword-only. `AGVType(..., 1.2, 0.6)` sets `length` and `min_gap`, as before, and not the width;
  write `width=0.6`. A `length` of 0 or `None` means no size is declared.
- An AGV's `wait` is maintained by `ReservationController` only: a custom traffic controller that emits
  `traffic.wait_started` leaves it null, in the state and in the deltas alike. To count waits, stuck waits and
  deadlocks, such a controller calls `count_traffic` at each `traffic.wait_started`, `traffic.wait_stuck` or
  `traffic.deadlock` it emits and adds `counter_deltas` to its deltas, whether or not the event is wanted; the AGVs'
  `fleet` must be a `FleetCoordinator` (or None). If it does not, the counters stay at 0, again consistently.

Models built with concrete objects no longer run. Build them through the layout:

| Before | After |
|---|---|
| `graph = LayoutGraph(nodes, arcs)` passed to components | `from simulatte.layout import Explicit`, then `env.layout.set_network(Explicit(LayoutGraph(nodes, arcs)))`, then `graph = env.layout.graph()`. This `graph` is a handle for components (`graph=`), not a readable graph: `graph.nodes` and `len(graph.nodes)` raise `LayoutNotReady`. Read the resolved graph as `fleet.graph` (or `env.layout.prepare().network.graph`) after `env.layout.prepare()` or `env.activate()` |
| `Warehouse(input_bays=[node])`, `AGV(initial_node=node)`, `ChargingStation(node=node)`, `ParkingArea(node=node)` | `env.layout.node("id")` in place of the node; for a `Node` you already hold, `env.layout.node(node.id)` |
| Reading `agv.current_node` or `fleet.graph` right after construction | Read it after `env.layout.prepare()` or `env.activate()` |
| `agv.current_node is my_node` | `agv.current_node == my_node` |
| `agv.current_node = my_node`, with a `Node` the script built | The canonical node of that id: `env.layout.prepare().network.node(env.layout.node("N1").address)`, or the node of id `"N1"` in `fleet.graph.nodes` |
| `fleet.graph.arc_between(u, v).bidirectional`, or `arc == my_arc`, to find a two-way arc | `fleet.graph.arc_between(v, u) is not None`: resolved arcs are one-way, and a two-way arc is two of them |
| `Explicit(graph, block_length=1.0, capacities={"a~b#1": 2})`, a capacity on a node the block length generates (it raises: `capacities` names declared nodes) | `Explicit(graph.subdivide(1.0), capacities={"a~b#1": 2})`, which declares the same network (the same node ids, positions and arc lengths) with the block nodes as declared nodes |
| A custom traffic controller with `controls_occupancy = True` given to a fleet without registration | Before preparation, `layout.register_resource_owner(controller, owner=..., graph=layout.graph(), binder="name")` and `layout.on_bind("name", callback, reads=...)` |
| `wh.input_bays.append(node)` | Declare the bays at construction; endpoints are frozen |
| Two graphs in one environment | One declared network with both regions, in one `set_network` call |
| `ReservationController(capacities={node: 2}, zones=[Zone(...)])` | `Explicit(graph, capacities={"N1": 2}, zones={"z": {"capacity": 1, "members": ["N1", ("N1", "N2")]}})` (a member is a node id or a pair of ids), or the `capacity` and `zones` of `Lattice` and `Lanes`; `node_capacity=` stays |
| An arc between two nodes at the same position | A small offset between the nodes and an explicit `length` on the arc; with `corner_speed` or `turn_time`, the offset along the direction of travel |
| `env.step()` on a fresh environment | `env.activate()` first |
| Declaring the transport network after `env.activate()` or the first `env.run()` (also through a builder, or a first fleet when no network was declared) | Declare the network on `env.layout` before activation. On a network declared before, an AGV, warehouse, parking area or charger with handles, and a fleet on the default `FreeFlowController`, may still be built later; a fleet on a `ReservationController` must be built before activation (`RuntimeError`) |
| `env.layout is None` or `getattr(env, "layout", None)` as a check | Every environment has a layout; reading `env.layout` creates it |
| `graph` returned by `build_simple_system(env)` used as a `LayoutGraph` | It is a `GraphRef`; read `fleet.graph` after preparation |
| `Layout(env)` to give a production model a layout | `env.layout`, or nothing: activation creates it. Keep `Layout(env, file=..., limits=...)` for a file layer or limits |

The statements that go with the table:

- Traces and manifests always carry the layout, so a trace of a model that never mentioned one now has it.
- AGVs of `build_simple_system` are named `vehicle-<i>` (`<prefix>agv-<i>` with a prefix).
- Declaring a second network before preparation replaces the first; after preparation it raises. Declare the union.
- A lift or a transfer point is a small offset between two nodes and an explicit `length` on their arc. With
  `corner_speed` or `turn_time`, the offset lies along the direction of travel, so that the lift adds no turn.
- More than 100,000 entities created before activation (jobs and orders count) need `Layout(env, limits=...)`, with a
  larger `max_placements`.
- A concrete `LayoutGraph` or `Node` given to a component raises `LayoutError` with the code `foreign-handle`; the
  message says what to write.
- A zone entity lists its members as nodes in id order, then segments; the zones of a controller are ordered by id.
- Every entity id becomes a layout id at activation, also in a model that nothing records: an entity name with a lone
  surrogate (not valid UTF-8) now raises `LayoutError: topology ids must be nonempty UTF-8 strings` at activation,
  where a production model used to run unless it was recorded. Name entities with valid UTF-8 strings.
- `Explicit` refuses what a `LayoutGraph` accepts and a network cannot hold: a node with a coordinate that is not
  finite (`LayoutError: x must be finite`) and an arc from a node to itself (`zero-length`). Give nodes finite
  coordinates and leave such arcs out.

The two-node model of the [layout guide](docs/guides/layout.md), before:

```python
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    FleetCoordinator,
    LayoutGraph,
    Node,
    ReservationController,
    SKU,
    TrapezoidalProfile,
    Warehouse,
)

env = Environment(seed=7)
box = SKU("box", weight=1.0, volume=0.1)
cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
    battery_capacity=100.0,
    weight_capacity=10.0,
    volume_capacity=1.0,
    length=1.0,
)

a, b = Node("a", 0, 0), Node("b", 20, 0)
graph = LayoutGraph([a, b], [Arc(a, b, bidirectional=True)])
store = Warehouse(
    env=env,
    name="store",
    input_bays=[a],
    output_bays=[a],
    n_slots=1,
    products=[box],
    initial_inventory={box: 5},
    pick_time=2.0,
    put_time=2.0,
)
line = Warehouse(
    env=env,
    name="line",
    input_bays=[b],
    output_bays=[b],
    n_slots=1,
    products=[box],
    pick_time=2.0,
    put_time=2.0,
)
agv = AGV(env=env, agv_type=cart, initial_node=a)
traffic = ReservationController(env=env, graph=graph)
fleet = FleetCoordinator(
    env=env,
    graph=graph,
    fleet=[agv],
    warehouses=[store, line],
    charging_stations=[],
    parking_areas=[],
    traffic_controller=traffic,
)
assert agv.current_node is a
print(len(graph.nodes))
```

and after:

```python
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    FleetCoordinator,
    LayoutGraph,
    Node,
    ReservationController,
    SKU,
    TrapezoidalProfile,
    Warehouse,
)
from simulatte.layout import Explicit

env = Environment(seed=7)
box = SKU("box", weight=1.0, volume=0.1)
cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
    battery_capacity=100.0,
    weight_capacity=10.0,
    volume_capacity=1.0,
    length=1.0,
)

a, b = Node("a", 0, 0), Node("b", 20, 0)
layout = env.layout
layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b, bidirectional=True)])))
store = Warehouse(
    env=env,
    name="store",
    input_bays=[layout.node("a")],
    output_bays=[layout.node("a")],
    n_slots=1,
    products=[box],
    initial_inventory={box: 5},
    pick_time=2.0,
    put_time=2.0,
)
line = Warehouse(
    env=env,
    name="line",
    input_bays=[layout.node("b")],
    output_bays=[layout.node("b")],
    n_slots=1,
    products=[box],
    pick_time=2.0,
    put_time=2.0,
)
agv = AGV(env=env, agv_type=cart, initial_node=layout.node("a"))
traffic = ReservationController(env=env, graph=layout.graph())
fleet = FleetCoordinator(
    env=env,
    graph=layout.graph(),
    fleet=[agv],
    warehouses=[store, line],
    charging_stations=[],
    parking_areas=[],
    traffic_controller=traffic,
)
layout.prepare()
assert agv.current_node == a
print(len(fleet.graph.nodes))  # the resolved graph; `layout.graph()` is only a handle
```

## 0.17.0 — 2026-10-13

- Added experiments: `*.experiment.json` files (schema `experiment-v1`), the
  `simulatte.experiments` Python API (`Experiment`, `Grid`, `Explicit`, `run`) and
  `simulatte experiment run|status|results|cancel|resume|delete`. A grid or explicit list of
  configurations, optional layout variants and N replications run as ordinary managed executions;
  replication i uses seed `base_seed + i` in every configuration for common random numbers, and the
  experiment type (steady state, terminating horizon, terminating finite population) follows the
  stopping policy.
- Added replication-level statistics in pure Python: Student t intervals with `ok`, `degenerate`
  and `insufficient` states, pointwise labelling or Bonferroni adjustment, and paired differences by
  replication index against a baseline with missing pairs listed. Reports come from
  `simulatte experiment results` and the Python `ExperimentReport`.
- Added `simulatte replay REQUEST_ID`, which reruns a KPI-only replication at `full` level, on the
  original host unless `--worker` names another, and labels it `verified` or `unverified` with the first differing check (digest, KPI scalar, runtime,
  dependencies or layout).
- Added Studio panels for experiments, results and charts: definition form, start, cancel, resume
  and delete, a configuration by KPI table with baseline and Bonferroni controls, overlaid series
  from up to eight recordings and a Welch warm-up plot. Warm-up stays user-set.
- Added side-by-side compare playback of two full recordings on one clock, with a "Replay at full
  level" action and a verified or unverified replay badge.
- Added remote workers over SSH: user-level `workers.toml` (no credentials accepted),
  `simulatte workers list|check|setup|prune`, projects provisioned from `uv.lock` into immutable
  cached environments, hash-verified staging with a 64 MiB default bundle cap, and uv installed
  only by a confirmed `workers setup --install-uv`. Hosts must be POSIX; Windows is never a remote
  host and SSH from a Windows coordinator is untested.
- Added `simulatte store prune [--dry-run]` and `simulatte experiment delete`; nothing is deleted
  automatically.
- Experiments run on several local slots; the default is `min(4, max(1, cpu_count - 1))`, chosen from
  a throughput measurement, with `--local-slots` to override it. A lost replication is dispatched
  again at most twice, by another slot when the worker could not be reached, and that slot backs
  off from 15 s up to 5 minutes; a failed one is never retried; Ctrl-C pauses a run with exit 130 and an
  unchanged file returns or resumes the existing run.
- Execution protocol 1.1 adds staging and provisioning messages. The run store moves to schema 2
  (slots, experiments, replications and replays).

### Changed

- A runtime that changed after preparation now fails the attempt with `runtime_changed` (`failed`)
  instead of `validation_failed`, for local and remote runs.

### Fixed

- A `[tool.simulatte.bundle] include` pattern ending in `**` (for example `packages/**`) now captures
  the files below it on Python 3.11 and 3.12, where it previously matched directories only.

### Migration

- Stores migrate automatically; delete `.simulatte/` to reset. A store written by a newer version
  is still refused.
- Remote runs need a uv project with `uv.lock` that pins `simulatte` at the coordinator's
  major.minor, path dependencies inside the project root, and uv on the host. Private indexes warn:
  the host needs its own credentials.
- `*.experiment.json` files and layout files listed in `[tool.simulatte.bundle] layouts` are no longer
  part of the captured model source.

## 0.16.0 — 2026-10-12

- Added typed `@model` metadata, constraints and explicit horizon/finite-population
  stopping, preserving ordinary script calls and the existing `Runner`.
- Added `simulatte run` and `simulatte studio`: immutable source/declared-input
  capture, fresh local execution processes, bounded durable output, cancellation,
  revision fencing, result verification and captured-request reproduction.
- Studio adds parameter forms, complete layout editing and undo/redo, live
  playback/progress/KPIs, committed-run history, conflict recovery and pinned
  presentation exports. Physical/source edits rerun; presentation-only edits
  update the view association.
- Trace container 1.3 adds optional execution provenance. Existing trace reading,
  verification, `simulatte view` and offline/media exports remain supported.

### Migration

- Core-only installs support `run`; install `[studio]` for the interactive server.
- Managed models use frozen dataclass parameters and finish build before running
  simulation events. Declare data inputs and non-Git source membership explicitly;
  external editable imports/startup hooks are not executed in managed children.
- Finite models explicitly track pending/admitted/completed work through
  `Population`; an empty event queue alone is not completion.
- Managed output belongs under `env.artifacts_dir`. The local `.simulatte` store
  has one coordinator owner; close Studio before headless execution in that project.

## 0.15.0 — 2026-10-11

- Added Studio: `simulatte view` with authenticated loopback serving, recorded-state playback, a Pixi
  scene, docked inspector, event history, KPI charts and presentation mode. Install with `[studio]`.
- Added standalone offline HTML, streamed MP4/WebM and PNG ZIP64 exports, bounded temporary-file
  storage and cancellable manual export timelines. Actual Safari export and offline-player paths passed manual acceptance.
- Trace container 1.2 adds optional separate observer records and KPI series display rules while
  retaining 1.0/1.1 reading and the existing domain replay/digest contract.
- Recorder diagnostics bypass the event bus to prevent recursive recording, including with multiple
  recorders attached to one environment.

### Migration

- Install `simulatte[studio]` to use `simulatte view`; core simulation use does not require the extra.
- New recordings use trace container 1.2. Studio reads 1.0/1.1/1.2; older readers skip optional
  observer/display metadata while preserving domain replay and verification.
- KPI display defaults remain previous-sample interpolation with gaps. Set `interpolation` and
  `missing` on KPI declarations to choose other display rules; numeric KPI calculations are unchanged.
- Offline HTML embeds the complete recording. Video exports are capped at 100,000 frames and PNG
  sequences at 10,000; temporary export storage is scoped to the serving origin.

## 0.14.0 — 2026-10-11

Simulatte now prepares deterministic layouts and transport networks separately from simulation execution.
The headless layout subsystem needs no extra runtime dependencies. See the
[layout guide](docs/guides/layout.md) for runnable examples and migration guidance.

### Added

- `Layout`: layered code/file placement, deterministic static auto layout, explicit/lattice/lane transport
  networks, ports/connectors, logical handles, staged physical reads and frozen dependency tracking.
- Immutable saved layout bundles, full/physical/layers hashes and presentation-only re-resolution without
  rerunning model code. JSON Schema 1.0 ships in the core package; no new runtime dependency.
- Structured `LayoutError.diagnostics` with stable categories, tuple paths and available stage/target context.
- [Runnable layout guide](docs/guides/layout.md), API reference and migration examples.

### Changed

- Traces now write container 1.1 with optional `INITIAL.layout`; Python and TypeScript readers retain 1.0
  compatibility. Full/KPI levels store the same layout; Python checks its hashes. INITIAL has a separate
  64 MiB encoded limit (`max_initial_bytes`), paired with the reader's `max_record` limit.
- In layout mode, intralogistics constructors accept owner-scoped handles, physical getters raise
  `LayoutNotReady` before binding, and static endpoints share one frozen canonical graph. The simple builder
  returns a `GraphRef` and accepts a complete role mapping for an existing network. Explicit `LayoutGraph`
  scripts retain their existing behavior. Traffic continues to reserve nodes only.

## 0.13.0 — 2026-10-10

Simulatte now records everything that happens in a run as typed events on a per-environment bus. Logging, KPI
collectors, the semantic digest and the new trace recorder are all subscribers of that bus. This release changes
many APIs and, because RNG streams are now derived from the seed and entity names, **seeded results differ from
0.12**. Read [Migrating from 0.12](#migrating-from-012) before upgrading.

### Added

- Event bus: `env.bus.subscribe(handler, types)` (event classes, `"*"` for domain events, `"**"` for everything),
  `env.emit`, `env.wants`. Typed `DomainEvent`s with state deltas and `ObserverEvent`s (`log`, `kpi.sample`),
  registered with `@event_type` in a catalog, in `simulatte.events`. Every component now publishes its transitions:
  servers, pre-shop pool, shop floor, release policies (`policy.decision`), fleet, orders, AGVs, traffic,
  warehouses, charging stations and parking areas. A server credits its own `worked_time` with
  `server.work_credited` (from `Server.process_job`), so a server used without a `ShopFloor` replays like one inside
  it.
- Entities (`simulatte.entities`): every component has a stable id (`job-<n>`, `server-<n>` or `name=`, `agv-<n>`,
  `order-<n>`, ...) and a declared state schema. `env.entities` is the registry; `name=` and `label=` arguments on
  `Server`, `ShopFloor`, `PreShopPool`, `Router`, `FleetCoordinator`, `Warehouse`, `ChargingStation` and
  `ParkingArea`; `NodeBinding` entities for graph nodes. Jobs and orders retire from the live registry when they
  finish.
- Builder `prefix`: every `build_*_system`, `build_simple_system`, `Scenario.build_floor` and
  `Scenario.build_router` take `prefix: str = ""`, so several systems can share one environment.
- Seeds and RNG streams: `Environment(seed=...)` (an integer in `[0, 2**63)`, or drawn from `os.urandom` and
  readable as `env.seed`), `env.rng(name)` and `env.bind(value, kind=..., stream=..., owner=...)` with three binding
  kinds: `scalar` (`() -> float`), `routing` (`() -> Sequence[Server]`) and `contextual` (`(*context) -> float`, for
  example `(sku, qty)` for warehouse picks). Distributions and routings are descriptions with `sampler(rng)`;
  `env.opaque_sampler_owners` lists callables the library cannot reproduce.
- Activation (`env.activate()`, `env.on_activate(fn)`, `env.activated`, `env.initial_state`):
  `env.run()` activates on first use. `FleetCoordinator.submit` and `cancel` called before activation are
  deferred and the order reports `OrderStatus.PENDING_ACTIVATION`.
- Semantic digest and manifest: `env.enable_digest()`, `env.fingerprint()` (digest plus KPI scalars),
  `env.manifest()`, `Provenance` and `RunManifest` (`simulatte.provenance`). The digest is identical across observer
  configurations, `PYTHONHASHSEED` values and, for the tested workloads, CPython and PyPy. A run stopped with
  `run(until=<simpy.Event>)` makes the manifest incomplete, because the stop cannot be reproduced from it.
- Traces: `TraceRecorder(env, path, level="full" | "kpi", chunk_limits=...)` writes a seekable, checksummed trace
  file; `Trace.open(path)` reads it (`state_at`, `events`, `kpis`, `kpi_series`, `manifest`, `fingerprint`,
  `check`, `verify`) and tolerates incomplete tails. Format 1.0, MessagePack with zlib-compressed chunks. Replay
  compares values by their canonical encoding in both readers: `True` is not `1`, `1` is not `1.0`, `-0.0` is not
  `0.0`, and NaN equals NaN, so a NaN in a state or a delta round-trips.
- `studio/`: a pnpm workspace with `@simulatte/trace`, a TypeScript reader that replays the same states as the Python
  reader (new `trace-ts` CI job). It is not part of the Python package.
- KPI framework (`simulatte.kpi`): `KPI` declarations, the `Collector` base class bound to an owner entity,
  `env.configure_kpis(warmup=...)`, window-aware aggregation, `env.collectors`.
- Built-in collectors: `simulatte.collectors` (`EMACollector`, `ShopFloorTimeSeries`, `CurrentWorkloadCollector`,
  `ServerTimeSeries`, `ShopFloorKPIs`) and, in `simulatte.intralogistics`, `OrderEMACollector`, `FleetTimeSeries`
  and `FleetKPIs`. `ShopFloor(default_metrics=True)` and `FleetCoordinator(default_metrics=True)` attach the EMA
  collector as `.metrics`.
- Log sinks (`simulatte.logsinks`): `TextSink`, `JsonSink`, `SQLiteSink`, `HistorySink`, `LogSink`.
  `Environment(log_level=...)`, `env.sinks`, `env.log_db` and `Runner(log_level=...)`. At `DEBUG` the sinks also
  render domain events.
- `Environment(debug=True)` validates events against the catalog and the entity state schemas, rejects subscribers
  that schedule events or draw random numbers, rejects two different values bound to one RNG stream, requires
  wire-valued `extra` in log calls (recorded as an immutable copy), accepts only `float` (not `int`) in float payload
  and state fields, rejects lists, dicts, sets and other mutable containers anywhere in event payloads and deltas
  (use tuples and `FrozenMap`), and checks the shape of each delta operation (arity, string ids and fields, integral
  indices, list operations on list fields, map operations on map fields), naming the event. Independently of debug mode, the trace recorder keeps an immutable copy of delta
  values, so changing a list after emitting it no longer changes the recorded trace.
- Intralogistics: `AGV.sample_load_time()` / `sample_unload_time()`; `SpeedProfile.motion(...)` describes AGV motion
  for traces; `OrderStatus.PENDING_ACTIVATION`.
- Top-level exports: `from simulatte import Environment, Runner, Provenance, TraceRecorder, Trace, KPI, Collector,
  Event, DomainEvent, ObserverEvent`. Component classes stay importable from their modules.
- Benchmarks (`benchmarks/`) and a `bench` CI job that gates the no-subscriber overhead against
  `simulatte==0.12.0`. Modes: `none` (no subscribers, gated), `default` (the default EMA collector), `digest` and
  `full` (ratios against `none`).
- Docs: the [Events, Traces & KPIs guide](docs/guides/events-and-traces.md) and an Events & Traces API page.

### Changed

- **Breaking:** plotting requires `pip install "simulatte[plot]"`; the experimental Gymnasium wrapper requires
  `pip install "simulatte[rl]"`. Use `simulatte[all]` for both. Core installs no longer pull in matplotlib,
  gymnasium or their NumPy dependency. Missing extras raise an error with the relevant install command.
- Python 3.15 final is supported and its CI test lane is required. Linting, type checks and the primary
  coverage upload remain on Python 3.14; the Python 3.11 language floor is unchanged.

- Production builders accept `default_metrics=False`; `FleetCoordinator` accepts `ema_alpha`.
- `Runner` is imported lazily from the top-level package. API reference pages filter private members.
- Traces record KPI declarations (the optional `kpi-declarations-v1` feature); Python exposes `kpi_declarations`
  and TypeScript `kpiDeclarations`. Older traces remain readable. The TypeScript reader uses its own strict
  MessagePack subset decoder and exposes metadata through read-only getters.
- CI covers CPython 3.11. Benchmarks cover INFO logging, warm seeks, TypeScript decoding/replay, Runner throughput
  and intralogistics comparisons with 0.12.0; observer-invariance tests also compare SimPy step counts.


- **Breaking:** logging is rebuilt on the bus and `loguru` is no longer a dependency; `msgpack` is a new
  dependency. `simulatte.logger` is removed (see Removed). `Environment(log_level=...)` is per environment.
  `log_format` accepts only `"text"` and `"json"`. History records are `simulatte.events.LogEvent` (`.timestamp` is
  now `.t`, plus `.seq`; `.extra` is a read-only map). JSON lines gain `seq`, `kind` and `type`. The SQLite table
  `log_events(id, env_id, timestamp, level, message, component, extra, wall_time)` is now
  `events(env_id, seq, t, kind, type, level, component, message, data_json)`; use `rowid` for insertion order.
  The production components (`Server`, `ShopFloor`, `PreShopPool`, `Router`) and the facilities (`Warehouse`,
  `TrafficManager`, `ChargingStation`, `ParkingArea`) no longer write DEBUG log messages; subscribe to their events
  instead. Fleet warnings and errors stay `log` events.
- Event construction calls no user code (observers cannot change results through it) for the value types it
  supports: `bool`, `int`, `float`, `str`, `None`, tuples and maps of them, subclasses of `int`, `float` and `str`
  (read through the base type, so a subclass's own `__float__` is never called), and, as numbers, `Fraction`,
  `Decimal` and NumPy scalar numbers other than `timedelta64` and complex scalars. Anything else (user classes, NumPy
  arrays, `MappingProxyType`, user mappings) is not convertible: a priority is recorded as null, another number as
  `NaN`, and debug mode rejects it. Overrides of `Entity.snapshot()` must be pure: it runs only when observed. Values derived only for an
  event (`job.finished`'s `makespan`, `lateness`, `total_queue_time`) are computed from converted floats, not
  through model properties. Digests and traces read the simulation time the same way and never record a NaN time: a
  time of another type raises `TypeError`, a NaN time `ValueError`, at the first recorded event. Wire values are
  made of exact built-in types (an `IntEnum` or `StrEnum` in a delta becomes `int` or `str`).
- **Breaking:** seeding. `Runner` creates `Environment(seed=seed)` and no longer calls `random.seed(seed)`, so model
  code that draws from the global `random` module loses its reproducibility; draw from `env.rng(name)`.
  `Distribution.__call__` is removed: distributions are descriptions with `sampler(rng)`, bound to named streams
  (`<router>/interarrival`, `<router>/service/<sku>/<server>`, `<agv id>/load`, `<warehouse>/pick`, ...). Plain
  callables are still accepted where a distribution was, but are opaque (they make the manifest incomplete).
  `Environment(seed=...)` raises `ValueError` outside `[0, 2**63)` and `TypeError` for a `bool`. Because stream names
  derive from entity names, every seeded result changes: the numbers in the docs and the gallery were regenerated.
- **Breaking:** identity. Job ids are `job-<n>` (a per-environment counter) instead of UUIDs; AGV ids default to
  `agv-<n>` and `agv-<n>` is reserved (`AGV(agv_id="agv-0")` raises); order ids are `order-<n>` and `TransferOrder.id`
  is `None` until the order is attached. Entity names share one namespace per environment (graph node ids,
  warehouse, charging station and parking area names, and component names included), must not contain `/` or NUL,
  must not match `^<kind>-\d+$` for a registered kind, and duplicates raise. An entity is attached once.
- **Breaking:** builders and `Scenario.build_floor` / `Scenario.build_router` now name their entities (`wc-<i>`,
  `shopfloor`, `router`, `psp`), so building a second system in the same environment without `prefix=` raises a
  duplicate-id error. The `scenario` default of the builders is `None` (a fresh `Scenario()`) instead of a shared
  instance.
- **Breaking:** collectors. `ShopFloor(metrics_collector=...)`, `collect_time_series`, `time_series_collector`,
  `Server(collect_time_series=...)` and `FleetCoordinator(order_metrics_collector=..., time_series_collector=...)` are
  replaced by `default_metrics=` and bus collectors attached with `collector.attach(env)`; see the table below.
  Builder flags are kept and attach the new collectors: every `build_*_system` and `Scenario.build_floor` take `collect_workload`; `collect_time_series` exists only on `build_immediate_release_system` and `Scenario.build_floor`. `inventory_ts`
  is keyed by warehouse id with SKU-id keys instead of `Warehouse` and `SKU` objects.
- `Router` binds its distributions, routings and service times at construction: changing the arguments afterwards has
  no effect.
- **Breaking:** `TrafficManager.place` is renamed `place_now` (a runtime-checkable protocol). It reserves the node
  during activation, requires an immediate grant and raises on conflict instead of waiting, so two AGVs on one node of
  capacity 1 now raise.
- **Breaking:** `FleetCoordinator.create_order` attaches the order at once and no longer accepts `id=`. `submit` and
  `cancel` before activation are deferred until activation (queued in call order, run at time 0).
- **Breaking:** `LayoutGraph.nodes` returns a tuple in insertion order instead of a `frozenset`.
  `ShopFloor.jobs` is an insertion-ordered `dict[ProductionJob, None]` instead of a set (`shopfloor.jobs[job] = None`
  and `del shopfloor.jobs[job]` replace `.add` and `.remove`). `Server._idx` is removed.
- **Breaking:** intralogistics time parameters are managed bindings: `AGVType.load_time_fn` / `unload_time_fn`
  become `load_time` / `unload_time`, `Warehouse(pick_time_fn=, put_time_fn=)` become `pick_time=` / `put_time=`,
  `ChargingStation(recharge_fn=)` becomes `recharge_time=`. Each takes a number, a distribution or a callable (opaque).
  `warehouse.pick_time_fn` and `put_time_fn` attributes are gone. (`AGVType.recharge_fn` and `Battery(recharge_fn=)`
  are unchanged.)
- **Breaking:** `ProductionJob.planned_release_date` (and the values derived from it) is always a `float`; before, an
  integer routing time and allowance gave an `int`.
- Numeric changes: sums of floating-point values that feed events, dispatching priorities, arrival rates, due
  dates, planned release dates, samplers, fleet paths and loads, or KPIs use `math.fsum`. Results can differ from 0.12
  in the last bit; CPython (all versions) and PyPy now agree for the tested workloads.
- `psp.remove(job=..., reason=...)`: release policies pass `released` or `postponed`; the job's location and the
  `psp.exited` event record it.
- `job.queued` carries `queue_length`, counted when the job joins and including the job itself (see Fixed).
- Log and KPI events consume the global event sequence number, so the `seq` values of domain events in a trace can have
  gaps. The digest excludes `seq`, and readers must not assume contiguity.
- Driving the simulation manually with `env.step()` requires `env.activate()` first; `env.run()` activates by itself.
- Three behaviors of the fleet collectors differ from the old ones: the destination inventory snapshot of
  `FleetTimeSeries` is taken when the order reaches `COMPLETED`, before the user delivery hooks run; orders are counted
  by the fleet that created them (an order created on fleet A and submitted to fleet B counts for A); and a direct
  `AGV.transition_to` call now adds a utilization point.
- `ShopFloorTimeSeries`, `ServerTimeSeries` and `CurrentWorkloadCollector` behave as the old collectors except:
  `CurrentWorkloadCollector` subtracts work when an operation completes, so a yielding after-operation hook that holds
  the server does not count finished work as remaining (this corrects the old series); `ServerTimeSeries.qt` has one
  point per time and records cancelled requests; `ut` starts at the collector's creation time. The EMAs are not part of
  `env.fingerprint()`; `ShopFloorKPIs` and `FleetKPIs` scalars are. `EMACollector.ema_tardy_jobs` counts late jobs outside
  the due-date window, while the `tardy_fraction` KPI counts every job with positive lateness.
- The advanced intralogistics example draws from `Environment(seed=42)` streams instead of a private
  `random.Random(42)`; its printed output changed (65 orders, average outbound fulfillment 219.6 s).
- Docs prose that claimed more than the regenerated numbers support was reworded in the benchmark shops, dispatching
  (stateless, focus), release (WIP, workload, triggers) and release-policy comparison pages.

### Fixed

- Concurrent parking requests for one AGV share a reservation. Interrupted pending parking requests cancel
  their wait and release any just-granted slot when no other caller is waiting. A duplicate admission cannot
  repark an AGV after it has left.

- Fleet recovery now tolerates repeated interrupts, requeues orders after `ReturnToOrigin`, preserves terminal
  order status on cancellation, and completes mission cleanup before idle hooks can dispatch another mission.
- Saturated fleets skip unnecessary pending-order scans; built-in dispatch strategies reuse the idle fleet view.
- Interrupted charging, battery swaps and node waits release or cancel resources; duplicate parking entries retain
  their original slot.
- Environment setup closes already-open sinks on failure; `close()` suppresses later emissions from finalizers.
  Filtered log levels no longer construct events or consume sequence numbers unless a bus subscriber wants them.
- Empty deltas report `ValueError`; KPI samples flush on the trace latency limit as well as size/count and close.
- Digest framing tests no longer infer entity kinds from unrelated globally registered test types.


- `job.queued`'s queue length (previously the logged `queue_length` of `Server.request`) was one too high: SimPy appends
  a request to the queue before the logging call ran. It now counts the waiting requests including the newcomer.
- Observer purity: `AGV.utilization()`, `state_percentage()` and `time_allocation()` no longer write to the AGV, and
  `TrafficManager.check_path` no longer logs, so reading them cannot change a run.
- Iteration order: `LayoutGraph` nodes, `check_path` conflict nodes and `ShopFloor.jobs` have a defined order, so runs
  are identical across `PYTHONHASHSEED` values.

### Removed

- `simulatte.logger` and loguru: `SimLogger`, the old `LogEvent`, `EventHistoryBuffer`, `SQLiteEventStore`,
  `env.logger`, `SimLogger.set_level` / `get_level`. Use `Environment(log_level=)`, the sinks (`env.sinks`,
  `env.log_history`, `env.log_db`) and `sink.enable_component` / `disable_component`.
- From `simulatte.shopfloor`: `MetricsCollector`, `EMAMetricsCollector`, `TimeSeriesCollector`,
  `DefaultTimeSeriesCollector`, `CurrentWorkLoadCollector`, `ShopFloor.metrics_collector`, `set_metrics_collector`,
  `time_series_collector`, `set_time_series_collector`. `Server(collect_time_series=)`; `Server.plot_qt` / `plot_ut` moved to `ServerTimeSeries`.
- From `simulatte.intralogistics`: `OrderMetricsCollector`, `EMAOrderMetrics`, `IntralogisticsTimeSeriesCollector`,
  `DefaultIntralogisticsCollector`, `FleetCoordinator(order_metrics_collector=, time_series_collector=)`.
- `FleetCoordinator.create_order(id=)`, `TrafficManager.place`, `Distribution.__call__`, the `*_time_fn` parameters
  listed above.

### Known limitations

- On the stock PyPy 8.0.0 / Python 3.11.16 Linux x86-64 runtime used by CI, digest, KPI trace and full trace
  recording exceed the accepted performance targets. This is accepted for 0.13.0 as a documented limitation;
  the targets remain unchanged. The tested trajectories and digests still match. See
  [Running on PyPy](docs/running-on-pypy.md#recording-overhead-on-pypy) and
  [follow-up #59](https://github.com/dmezzogori/simulatte/issues/59).

### Migrating from 0.12

**Seeds and randomness.** Pass a seed to the environment; draw from named streams.

```python
# 0.12
random.seed(42)
env = Environment()
service = lambda: random.expovariate(0.5)

# 0.13
env = Environment(seed=42)
service = Exponential(rate=0.5)  # managed: reproducible, recorded in the manifest
rng = env.rng("my-stream")  # for your own draws
```

**Logging.**

```python
# 0.12
env.logger.disable_component("Server")
rows = env.logger.query_sql(level="ERROR", component="Server")
raw = env.logger.execute_sql("SELECT ...")
if env.logger.db_enabled:
    ...
db_env_id = env.logger.env_id
SimLogger.set_level("DEBUG")

# 0.13
for sink in env.sinks:
    sink.disable_component("Server")
rows = env.log_db.query(level="ERROR", component="Server")  # Environment(log_db_path=...); returns LogEvents
raw = env.log_db.execute_sql("SELECT ...")
try:  # db_enabled: env.log_db raises RuntimeError without log_db_path
    env.log_db
except RuntimeError:
    ...
db_env_id = env.log_db.env_id
env = Environment(log_level="DEBUG")  # per environment
```

For built-in components, replace message-substring checks by subscribing to event classes (`JobQueued`,
`JobFinished`, ...) with `env.bus.subscribe`.

**Collectors.**

| 0.12 | 0.13 |
|---|---|
| `ShopFloor(metrics_collector=None)` | `ShopFloor(default_metrics=False)` |
| `shopfloor.metrics_collector.ema_makespan` | `shopfloor.metrics.ema_makespan` |
| `ShopFloor(collect_time_series=True)`, `shopfloor.time_series_collector.plot_wip()` | `ts = ShopFloorTimeSeries(shopfloor).attach(env)`, `ts.plot_wip()` |
| `Server(collect_time_series=True)`, `server.plot_qt()` | `ServerTimeSeries(server).attach(env).plot_qt()` |
| custom `MetricsCollector.record(job)` / `TimeSeriesCollector` | subclass `simulatte.kpi.Collector`, subscribe to `JobFinished`, `OperationCompleted`, ... |
| `FleetCoordinator(order_metrics_collector=EMAOrderMetrics(alpha=0.05))` | `default_metrics=False` and `OrderEMACollector(coordinator, alpha=0.05).attach(env)` |
| `FleetCoordinator(time_series_collector=DefaultIntralogisticsCollector())` | `FleetTimeSeries(coordinator).attach(env)` |

**Two systems in one environment.**

```python
# 0.12: ids were generated, two builders could share an environment
build_lumscor_system(env=env, ...)
build_slar_system(env=env, ...)

# 0.13: entity ids are unique; give each system a prefix
build_lumscor_system(env=env, prefix="a.", ...)
build_slar_system(env=env, prefix="b.", ...)
```

**Intralogistics.**

```python
# 0.12
AGVType(..., load_time_fn=lambda: 5.0)
Warehouse(..., pick_time_fn=lambda sku, qty: 2.0, put_time_fn=lambda sku, qty: 2.0)
ChargingStation(..., recharge_fn=fast)
order = coordinator.create_order(id="o-1", ...)
traffic.place(agv, node)
graph.nodes            # frozenset

# 0.13
AGVType(..., load_time=5.0)             # number, Uniform(...), or a callable (opaque)
Warehouse(..., pick_time=2.0, put_time=2.0)
ChargingStation(..., recharge_time=fast)
order = coordinator.create_order(...)   # order.id == "order-0", assigned at once
traffic.place_now(agv, node)
graph.nodes            # tuple, insertion order
```

Orders submitted before the first `env.run()` report `OrderStatus.PENDING_ACTIVATION` until activation. Name AGVs
without `agv-<n>` ids (or let the library generate them), and avoid node ids that equal another entity's name.

**Job and shop-floor details.** Replace `shopfloor.jobs.add(job)` / `.remove(job)` by item assignment and `del`;
read job ids as `job-<n>` strings; expect `planned_release_date` to be a `float`.

**New tooling you may want.** Record a run with `TraceRecorder(env, "run.simtrace")` before the first `env.run()` and
`env.close()` (or `with Environment(...) as env:`), then `Trace.open("run.simtrace")`. Compare runs with
`env.enable_digest()` and `env.fingerprint()`. See the [guide](docs/guides/events-and-traces.md).

## 0.12.0 — 2026-06-11

### Added

- `Scenario` value object: shop type (PJS/GFS/PFS), preset configurations, and
  derived arrival rate, with `build_floor`/`build_router` assembly as the
  de-duplicated core.
- Benchmark shop environments (PJS/GFS/PFS) accessible via Scenario presets.
- `SkuFamily` value object with per-family SKU mix and pluggable
  distributions/arrival process.
- `Distribution` protocol with built-in variates; `TruncatedErlang` distribution.
- `build_*_system` builders now return the wired policy.

### Changed

- **Breaking:** builder signatures are now keyword-only (`*, env, scenario`).
- **Breaking:** renamed the `Distribution` type alias to `Sampler`.
- **Breaking:** removed `truncated_2erlang` in favor of `TruncatedErlang`.
- Policies (`LumsCor`, `Slar`, `ConWIP`, `ContinuousRelease`, `slar_limit`) now
  self-wire in `__init__` and accept a scalar norm.
- `build_router` validates server count and documents the `arrival_process`
  mean=1/rate contract.
- Shared workload-norm validation and corrected-load fit check across policies.

### Fixed

- `logger`: defer finalizer handler removal to avoid loguru lock self-deadlock.
- examples: run all release-trigger systems at the Scenario-derived arrival rate.

### Docs

- Align installation page Python floor with `requires-python` (>=3.11).
- Numerous tutorial/example/api-reference updates for the Scenario refactor.

### CI

- Add `pytest-timeout` guard; force Agg backend in the Pyodide smoke test.

## 0.11.0 — 2026-06-04

### New

- Three new builder functions in `simulatte.builders`:
  `build_conwip_system`, `build_continuous_release_system`,
  `build_starvation_avoidance_system` — one-call setup for ConWIP,
  workload-controlled continuous release, and starvation-avoidance policies.
- PyPy 3.11 compatibility: simulatte now runs under
  [PyPy 3.11](https://pypy.org/) with identical results to CPython for a given
  seed. The CI matrix includes a PyPy 3.11 lane.
- In-browser runnable code blocks on simulatte.dev: examples tagged `# run`
  execute via Pyodide directly in the browser, with plot output rendered inline.

### Changed

- `requires-python` floor lowered from `>=3.12` to `>=3.11`, enabling use on
  CPython 3.11 and PyPy 3.11.
- `import simulatte` no longer eagerly imports `matplotlib`; the import is
  deferred to first use, reducing startup time.
- `specs/` and `plans/` directories excluded from the sdist.

### Fixed

- SQLite logger now finalizes cursors before committing, fixing a correctness
  issue on PyPy where deferred cursor cleanup caused errors.

### Documentation

- Documentation completely restructured into a layered, tab-first information
  architecture: Introduction, Guides, Tutorials, Examples, API Reference,
  Development. All example sections are now runnable in-browser.

## 0.10.0 — 2026-05-31

### New

- **Four dispatching rules** added to `simulatte.dispatching_rules`, extending
  the catalog with three new scheduling families:

  - **`work_in_next_queue`** (`dispatching_rules.work_content`) — Work In Next
    Queue (WINQ): orders by the total processing time queued at a job's next
    machine, feeding soon-to-starve downstream stations (queue-only; a job on
    its last operation → 0). Blackstone, Phillips & Hogg (1982, *IJPR* 20(1),
    27–45).
  - **`apparent_tardiness_cost(lookahead, *, avg_processing=None, weight=None)`**
    (`dispatching_rules.tardiness_cost`) — Apparent Tardiness Cost (ATC):
    `(w/p)·exp(−max(0, d−p−t)/(k·p̄))`. The average processing time `p̄`
    defaults to live computation from the server's queue, with an optional
    fixed override. Vepsäläinen & Morton (1987, *Management Science* 33(8),
    1035–1047).
  - **`cost_over_time(lookahead, *, weight=None)`**
    (`dispatching_rules.tardiness_cost`) — Cost Over Time (COVERT):
    `max(0, 1−max(0, slack)/(k·RPT))/p`, reducing to WSPT when tardy. Carroll
    (1965); job-shop form Russell, Dar-El & Taylor (1987, *IJPR* 25(10)).
  - **`raghu_rajendran(*, utilization=None)`** (`dispatching_rules.composite`) —
    Raghu & Rajendran (RR): `exp(u)·p + (s/RPT)·exp(−u)·p + WINQ`, a
    minimum-index composite weighted by the current machine's utilization (live
    by default, fixed override accepted); the raw slack `s` may be negative.
    Raghu & Rajendran (1993, *IJPE* 32(3), 301–313).

  ATC and COVERT return a negated cost index (higher cost → served first); WINQ
  and RR return their index directly. All are `(job, server) → float` callables
  usable as `Router(priority_policies=…)` or `ProductionJob(priority_policy=…)`,
  grouped into the new `dispatching_rules.work_content`,
  `dispatching_rules.tardiness_cost`, and `dispatching_rules.composite` modules.

## 0.9.0 — 2026-05-29

### New

- **`Draco` release policy** (`simulatte.policies.Draco`) — non-hierarchical WIP
  control merging release, authorization, and dispatching into a single
  per-server decision on each job completion. Implements Kasper, Land &
  Teunter (2023, *IJPE* 257, 108768) in full-DRACO configuration
  (`w^R=0.25, w^A=0.25, w^D=0.5`). `Draco.__init__` uses the
  active-construction pattern: pass `shopfloor`, `router`, and optionally
  `psp` and it self-wires all hooks on construction (mirroring `Slar`).
  Builder: `build_draco_system()`.

- **`Focus` dispatching rule** (`simulatte.dispatching_rules.Focus`) — five
  composable scheduling mechanisms (SPT, starvation avoidance, slack,
  pacing, WIP-balance entropy) unified into a single `(job, server) →
  float` priority callable. Implements Thürer, Land & Stevenson (2023,
  *Omega* 114, 102726). Builder: `build_focus_system()`.

### Changed

- **`Draco` constructor** is active (like `Slar`): pass `shopfloor`,
  `router`, and optionally `psp`, and hook registration happens on
  construction. No manual wiring required.

## 0.8.0 — 2026-05-28

### New

- **Dispatching-rule catalog** in `simulatte.dispatching_rules`. Adds six stateless rules — `shortest_processing_time`, `earliest_due_date`, `operational_due_date` (Land, Stevenson & Thürer, 2014), `modified_operational_due_date` (Baker & Kanet, 1983), `critical_ratio` (Berry & Rao, 1975) and `first_come_first_served` — plus a parameterized factory `slack_per_remaining_operation(allowance)` (Kanet, 1982) alongside the existing `planned_slack_time`. All are `(job, server) → float` callables usable as `Router(priority_policies=…)` or `ProductionJob(priority_policy=…)`. Rules are grouped by scheduling family across `dispatching_rules.processing`, `dispatching_rules.due_date`, and `dispatching_rules.slack`.
- **`BaseJob.unfinished_routing`** — property returning the servers whose operations have not yet completed (servers not yet exited), including the in-progress one. Used by `critical_ratio` and `slack_per_remaining_operation` to compute remaining processing time and the remaining-operation count.

### Changed (breaking)

- `builders.spt_priority_policy` removed; use `simulatte.dispatching_rules.shortest_processing_time` instead.
- `BaseJob.planned_slack_time` property removed; use `BaseJob.planned_slack_time_at(server, allowance=…)` or the `simulatte.dispatching_rules.planned_slack_time(allowance)` rule factory instead.

## 0.7.0 — 2026-05-26

### New

- **`SlarLimit` release policy** — SLAR with per-server workload-norm upper bounds, preventing superfluous load even when SLAR's base rule would allow a release. Derived from Thürer & Stevenson (2021), *Int. J. Production Economics*, 231, 107881. Available via `simulatte.policies.SlarLimit` and `build_slar_limit_system()`.
- **`simulatte.dispatching_rules` package** — new home for dispatching-rule callables. Introduces `planned_slack_time(allowance)`, a factory producing `(job, server) → float` PST priority callbacks (Land & Gaalman, 1998).

### Changed (breaking)

- **`Slar` constructor** now accepts `shopfloor`, `psp`, and optional `router` and self-registers its completion trigger and starvation-avoidance hook on construction. Previous pattern of `Slar(allowance_factor=k)` + manual `env.process(on_completion_trigger(…))` no longer works as-is; replace with `Slar(shopfloor=sf, psp=psp, router=router, allowance_factor=k)`.
- `Slar.pst_priority_policy` removed; use `simulatte.dispatching_rules.planned_slack_time` instead.
- `LumsCor.pst_priority_policy` removed; use `simulatte.dispatching_rules.planned_slack_time` instead.

### Documentation

- Auto-generated API reference page (`/reference`) powered by mkdocstrings.
- New tutorial section covering SLAR-Limit usage and dispatching rules.
- Updated builder comparison table in the release-control tutorial.

## 0.6.1 — 2026-05-26

### Fixed
- **Dynamic priorities in server queues.** `Server.sort_queue` now re-evaluates `job.priority_policy(job, server)` for every queued request before sorting, so priorities computed from `env.now`, external state, or runtime policy reassignment take effect immediately. Previously, `req.key` was frozen at request-construction time and never refreshed.
- **Automatic refresh at every dispatch decision.** `Server._trigger_put` is now overridden to call `sort_queue` automatically on both the new-arrival and release dispatch paths. Dynamic priority changes no longer require an explicit `sort_queue()` call from user code.

### Documentation
- Added a *Dynamic priorities* tutorial section to the release-control-and-dispatching guide, covering time-dependent policies, runtime policy reassignment, mutable external state, the `priority_policy` purity contract, and cost model.
- Updated docstrings on `Server`, `ServerPriorityRequest`, and `Server.sort_queue` to describe the snapshot-vs-live distinction between `req.priority` and `req.key`, and the mechanism of the automatic refresh.

## 0.6.0 — 2026-05-10

### Added
- **Intralogistics subsystem** (`simulatte.intralogistics`): full warehouse-to-warehouse material transport via AGV fleets, including:
  - `LayoutGraph` with `Node`/`Arc` and Dijkstra/A* pathfinding
  - `Warehouse` with per-SKU inventory, finite pick/put slots, and deadlock-safe operations
  - `AGV` with state machine, trapezoidal speed profiles, and battery lifecycle
  - `FleetCoordinator` orchestrating dispatch, travel, pick, deliver, reposition, and charge
  - `TrafficManager` protocol with `FreeTrafficManager` and `ResourceBasedTrafficManager` (node capacity enforcement and deadlock resolution)
  - `ChargingStation` (recharge and swap) and `ParkingArea`
  - Pluggable policies: `NearestIdleStrategy`, `RoundRobinStrategy`, `NearestParkingPolicy`, `ReorderPointPolicy`, `ReturnToOrigin`, `ResumeDelivery`
  - `EMAOrderMetrics` and `DefaultIntralogisticsCollector` with `plot_fleet_utilization()`, `plot_throughput()`, `plot_pending_orders()`, `plot_inventory()`
  - `build_simple_system()` builder for quick setup
- **ConWIP release policy** (`simulatte.policies.conwip`): Constant Work-In-Process release with shop-wide job count cap and EDD selection
- **ContinuousRelease policy** (`simulatte.policies.continuous_release`): workload-controlled continuous release using corrected aggregate load norms
- Three progressive intralogistics examples: simple, intermediate (manufacturing plant floor), and advanced (multi-warehouse distribution hub)
- AI coding agent skill for intralogistics (`simulatte-intralogistics`)
- Intralogistics documentation section with overview and examples walkthrough

### Removed
- Experimental AGV, Warehouse, and MaterialCoordinator modules (`simulatte.experimental.agv`, `simulatte.experimental.warehouse`, `simulatte.experimental.materials`, `simulatte.experimental.builders`, `simulatte.experimental.job`, `simulatte.experimental.typing`) — replaced by the `simulatte.intralogistics` subsystem

### Fixed
- Fleet pending-queue starvation: retry counter now increments even when capable AGVs exist but none are idle
- Default `pending_retry_delay` changed from 0.001 to 1.0 for realistic retry behavior
- `DefaultIntralogisticsCollector` no longer accesses private `_pending_queue` (uses `pending_count` property)

## 0.5.0 — 2026-04-29

- Add `SimulatteEnv` Gymnasium wrapper for RL integration (`simulatte.experimental.gymnasium`)
- Improve web documentation structure and content
- Bump `actions/deploy-pages` from 4 to 5

## 0.4.0 — 2026-04-29

- Add `is_idle` and `current_jobs` properties to `Server`
- Add `release()`, `jobs_starting_at()`, and `on_arrival()` callback to `PSP`
- Support sync callbacks in `OperationHook` protocol
- Add post-init hook registration: `on_before_operation()` / `on_after_operation()`
- Add `on_processing_end()` callback to `ShopFloor`
- Add `Dispatcher` protocol and `attach_dispatcher()` for one-call hook wiring
- Rewrite `starvation_avoidance` as a `psp.on_arrival()` callback
- Bump CI dependencies (actions/download-artifact, upload-artifact, upload-pages-artifact, configure-pages, codecov)

## 0.3.0 — 2026-04-28

- feat: add simulatte:dev agent skill for Claude Code integration
- fix: SLAR policy refactor and type safety improvements (#4)
