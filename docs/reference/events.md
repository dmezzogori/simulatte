# Event catalogue

This page lists every built-in event type: its name, its class, when it is emitted and its fields. Use it when
you subscribe to events, write a KPI collector or read the events of a trace.
[Events and KPIs](../observe/events-and-kpis.md) shows how to subscribe.

## Reading the tables

- The first column gives the **type**, the name of the event in a trace, in a log and in Studio, and under it
  the **class**, which is what you import and subscribe to.
- Every event also has `t`, the simulation time, and `seq`, its sequence number in the environment.
- A field that names an entity holds its id, a string such as `job-12` or `wc-0`. A field marked "or null" can
  be `None`.
- Events at the same instant are listed in the order in which they are emitted, where a table says so.

All types are domain events, except the two [observer events](#observer-events).

## Entities and the run

Classes in `simulatte.entities` and `simulatte.events`.

| Type and class | Emitted when | Fields |
|---|---|---|
| `entity.created`<br>`EntityCreated` | An entity is attached to the environment. The event carries its first state. | `entity`, `kind`, `label` |
| `entity.retired`<br>`EntityRetired` | An entity's life ends: a job after it has finished, a truck after it has departed. | `entity`, `kind` |
| `run.failed`<br>`RunFailed` | The run fails with a `RunFailure`, just before the failure is raised. | `kind` (`deadlock`, `battery_depleted`, `invalid_decision` or `stalled`), `message`, `diagnosis` (a map) |

## Observer events

Classes in `simulatte.events`. Observer events are made for observers, change no state and are not part of
what the digest of a run covers.

| Type and class | Emitted when | Fields |
|---|---|---|
| `log`<br>`LogEvent` | `env.debug`, `env.info`, `env.warning` or `env.error` is called, unless nothing listens at that level. | `level`, `message`, `component` (or null), `extra` (a map of the call's keyword arguments) |
| `kpi.sample`<br>`KpiSample` | A collector records one point of a series KPI. | `kpi`, `scope` (the id of the collector's owner), `value` |

## Production

### Servers

Classes in `simulatte.server`.

| Type and class | Emitted when | Fields |
|---|---|---|
| `job.queued`<br>`JobQueued` | A job asks for a server and joins its queue. | `job`, `server`, `priority` (or null), `queue_length` (the jobs waiting, this one included) |
| `job.granted`<br>`JobGranted` | A waiting job gets the server. | `job`, `server` |
| `job.queue_left`<br>`JobQueueLeft` | A waiting job leaves the queue without being served. | `job`, `server`, `reason` (`cancelled`) |
| `job.released`<br>`JobReleased` | A job gives the server back. | `job`, `server` |
| `server.queue_reordered`<br>`ServerQueueReordered` | Refreshed priorities change the order of the queue. | `server` |
| `server.work_credited`<br>`ServerWorkCredited` | `Server.process_job` adds a processing time to the server's `worked_time`. | `server`, `job`, `processing_time` |

A job that finds the server free is still queued first, with `queue_length` 1, and granted in the next event.
`priority` is null for a priority that is not a number, a string or a tuple of them.

### Shop floor

Classes in `simulatte.shopfloor`, in the order in which they occur for a job.

| Type and class | Emitted when | Fields |
|---|---|---|
| `shopfloor.entered`<br>`ShopFloorEntered` | A job enters the shop floor. | `job`, `shopfloor` |
| `operation.started`<br>`OperationStarted` | An operation starts on its server, after the before-operation hooks and the delivery of materials. | `job`, `server`, `op_index`, `processing_time`, `planned_end` |
| `operation.completed`<br>`OperationCompleted` | An operation ends, just after the `server.work_credited` of its server. | `job`, `server`, `op_index`, `processing_time` |
| `shopfloor.wip_updated`<br>`ShopFloorWipUpdated` | The WIP strategy updates the WIP after an operation. | `shopfloor`, `changes` (a map from server id to its new WIP) |
| `job.finished`<br>`JobFinished` | A job completes its last operation. | `job`, `shopfloor`, `makespan`, `lateness`, `total_queue_time` |

After `job.finished` and the callbacks of `on_job_finished`, the job is retired with `entity.retired`.

### Pre-shop pool and release policies

Classes in `simulatte.psp` and `simulatte.policies`.

| Type and class | Emitted when | Fields |
|---|---|---|
| `psp.entered`<br>`PspEntered` | A job enters the pool. | `job`, `psp`, `position` (its index in the pool) |
| `psp.exited`<br>`PspExited` | A job leaves the pool. | `job`, `psp`, `reason` (`released`, `postponed` or `removed`) |
| `policy.decision`<br>`PolicyDecision` | A release policy acts on a job. | `policy` (the policy's class name), `job`, `action` (`release`, `postpone` or `force_pin`) |

- A new job appears as `entity.created` with `kind` `job`, followed at the same instant by `psp.entered` or
  `shopfloor.entered`. The router has no event of its own.
- A `postpone` is a release after a short delay: the job leaves the pool at once, with reason `postponed`, and
  enters the shop floor 0.001 time units later.
- `force_pin` is emitted by `Draco` when it puts a job at the head of a server's queue. A `release` follows when
  that job came from the pool.
- `policy.decision` changes no state. The `psp.exited` and `shopfloor.entered` that follow do.

## Intralogistics

Classes in `simulatte.intralogistics.events`.

### Vehicles

| Type and class | Emitted when | Fields |
|---|---|---|
| `fleet.agv_added`<br>`FleetAgvAdded` | A fleet takes a vehicle, when the fleet is built. | `fleet`, `agv` |
| `agv.state_changed`<br>`AgvStateChanged` | A vehicle changes state. | `agv`, `state`, `previous` |
| `agv.placed`<br>`AgvPlaced` | A vehicle is put on a node without travelling there: at its creation, or when its node is assigned directly. | `agv`, `node` (or null), `previous` (or null) |
| `agv.routed`<br>`AgvRouted` | A vehicle takes a route. | `agv`, `origin`, `destination`, `nodes` (the node ids of the route), `cost` (in the router's unit), `reason` |
| `agv.move_started`<br>`AgvMoveStarted` | A vehicle starts the segment between two nodes. | `agv`, `from_node`, `to_node`, `t_end`, `motion` (a map that describes the motion), `loaded` |
| `agv.move_ended`<br>`AgvMoveEnded` | A vehicle reaches the node at the end of a segment. | `agv`, `node`, `battery` (its level, or null without a battery) |
| `agv.move_interrupted`<br>`AgvMoveInterrupted` | A travel is interrupted and the vehicle has come to rest. | `agv`, `node` (or null), `reason` |
| `agv.battery_changed`<br>`AgvBatteryChanged` | The battery level changes outside a move: a recharge, idle power, the drain of a service. | `agv`, `battery` |

- `agv.state_changed` has `previous` equal to `state` when a mission takes up its state again after a charge.
- The `reason` of `agv.routed` is `travel` for a new travel, `blocked` or `deadlock` for a new route chosen by
  traffic control, `step_aside`, or the purpose of a move without a pallet: `rest`, `make_way` or `charging`.
- `t_end` is infinite for a segment whose travel time is not finite. Such a segment, when interrupted, ends
  with an `agv.move_ended` at the node the vehicle never left: a consumer that counts arrivals must check that
  the node changed.
- A vehicle that passes a node at speed starts its next segment at the instant of the `agv.move_ended`.
- An interrupt that arrives while a vehicle moves takes effect where the vehicle comes to rest, after the
  `agv.move_ended` of that segment.

### Pallets and positions

| Type and class | Emitted when | Fields |
|---|---|---|
| `pallet.created`<br>`PalletCreated` | A pallet is created at a position of a holder. | `pallet`, `sku`, `holder`, `position`, `tags` (a map) |
| `pallet.moved`<br>`PalletMoved` | A pallet passes from a position to a vehicle, at a pick-up, or from a vehicle to a position, at a drop-off. | `pallet`, `source`, `target` (each a position id or a vehicle id) |
| `pallet.removed`<br>`PalletRemoved` | A pallet leaves the model from a position. | `pallet`, `holder`, `position` |
| `position.reserved`<br>`PositionReserved` | A mission reserves a position. | `holder`, `position`, `mission`, `exit` (false: for the pallet the mission brings; true: for the pallet it takes away) |
| `position.released`<br>`PositionReleased` | A reservation ends. | `holder`, `position`, `mission`, `exit`, `reason` (`arrived`, `departed`, `revoked` or `replaced`) |

- A position id is `<holder id>/<index>`.
- `pallet.moved` comes at the physical moment of the transfer, towards the end of the service, not at its
  start.
- At a source buffer the `pallet.created` of the refill follows the `pallet.moved` of the pick-up. At a sink
  the `pallet.removed` follows the `pallet.moved` of the drop-off.

### Missions

| Type and class | Emitted when | Fields |
|---|---|---|
| `mission.confirmed`<br>`MissionConfirmed` | A mission is assigned to a vehicle and joins its queue. | `mission`, `agv`, `pallet`, `origin`, `destination`, `after` (the mission it follows, or null) |
| `mission.started`<br>`MissionStarted` | A mission leaves the queue and becomes the vehicle's current mission. | `mission`, `agv` |
| `mission.state_changed`<br>`MissionStateChanged` | A mission changes state. | `mission`, `agv`, `state`, `previous`, `reason` (`started`, `arrived`, `picked_up`, `dropped_off`, `left` or `gave_up`) |
| `mission.revoked`<br>`MissionRevoked` | A confirmed mission that has not started is revoked. | `mission`, `agv` |
| `mission.concluded`<br>`MissionConcluded` | A mission ends. | `mission`, `agv` |

- `mission.started` is followed by the `mission.state_changed` into `unloaded_travel`, and `mission.concluded`
  is preceded by the one into `concluded`.
- A revocation emits no `mission.state_changed`.
- With the reason `gave_up` the mission goes back to the head of the vehicle's queue.
- No event names the new pallet of a mission whose pallet is replaced. Pair the `position.released` with reason
  `replaced` and `exit` true with the `position.reserved` of the same mission that follows.

### Services

A service is the time a vehicle spends at a position to pick up or drop off. These events are emitted only for
a service that has a phase or a lock, such as one at a rack above the floor or inside a truck. A plain service
emits none.

| Type and class | Emitted when | Fields |
|---|---|---|
| `service.started`<br>`ServiceStarted` | A service starts. | `holder`, `position`, `agv`, `mission`, `operation` (`pick_up` or `drop_off`) |
| `service.phase`<br>`ServicePhase` | A phase of positive duration starts. | `holder`, `position`, `agv`, `mission`, `phase`, `duration`, `distance` |
| `service.ended`<br>`ServiceEnded` | The service ends, after its last phase and before its lock is released. | `holder`, `position`, `agv`, `mission`, `operation` |

`phase` is `base` for the base time of the service, `lift` and `descent` at a rack, and `travel_in` and
`travel_out` in a truck.

### Trucks

| Type and class | Emitted when | Fields |
|---|---|---|
| `truck.arrived`<br>`TruckArrived` | A truck is created at an empty dock, after its `entity.created`. | `truck`, `dock` |
| `truck.departed`<br>`TruckDeparted` | A truck leaves its dock. | `truck`, `dock`, `pallets` (their ids, in the order of the positions) |

`truck.departed` comes after one `pallet.removed` for each pallet on the truck, and is followed by the truck's
`entity.retired`.

### Requests and decisions

| Type and class | Emitted when | Fields |
|---|---|---|
| `request.opened`<br>`RequestOpened` | A transport request is opened. | `request`, `pallet`, `destination` (a position or a holder) |
| `request.closed`<br>`RequestClosed` | A request is closed. | `request`, `mission` (or null when cancelled), `reason` (`assigned` or `cancelled`) |
| `decision.applied`<br>`DecisionApplied` | The decision round applies the decision of a slot. | `coordinator`, `slot`, `decision` (`assign`, `revoke`, `replace_pallet`, `send`, `charge` or `stay`), `subjects` (the ids it concerns) |

`slot` is `charging`, `dispatch` or `rest`, or the name a controller of your own gives. A slot that answers
`Wait`, or nothing, emits no event.

### Traffic

These events come from a traffic controller that reserves the floor, `ReservationController`. Under the default
`FreeFlowController` none of them occurs.

| Type and class | Emitted when | Fields |
|---|---|---|
| `traffic.reserved`<br>`TrafficReserved` | A vehicle is granted floor: nodes, segments, zones. | `agv`, `resources` (their ids) |
| `traffic.released`<br>`TrafficReleased` | A vehicle lets go of floor. | `agv`, `resources` |
| `traffic.wait_started`<br>`TrafficWaitStarted` | A vehicle stops to wait before the next node it means to enter. | `agv`, `node`, `resources` (what it still needs), `blockers` (the vehicles that hold them), `reason` (`occupied`) |
| `traffic.wait_ended`<br>`TrafficWaitEnded` | A wait ends. | `agv`, `node`, `reason` (`granted`, `rerouted`, `stepped_aside`, `gave_up` or `interrupted`) |
| `traffic.wait_stuck`<br>`TrafficWaitStuck` | A wait is found stuck: every vehicle that blocks it is idle, stalled, or itself in a stuck wait. Once per wait. | `agv`, `blockers` (a map from vehicle id to `IDLE`, `WAITING` or `STALLED`) |
| `traffic.deadlock`<br>`TrafficDeadlock` | A set of waiting vehicles is deadlocked. | `agvs` (sorted ids), `victim` (or null), `action` (`reroute`, `step_aside`, `give_up` or `unresolved`) |

- A wait for a row of a staging area or for a rack aisle is a `traffic.wait_started` whose `resources` name the
  zone of that row or aisle.
- A stuck wait is a report, not a deadlock, and does not end the run.
- `victim` is the vehicle that reacts, and `action` its reaction. With `unresolved` there is no victim, and the
  run fails with `run.failed`.
- A moving vehicle whose next claim is still pending is not waiting, and emits no wait.

### Charging stations

| Type and class | Emitted when | Fields |
|---|---|---|
| `charging.reserved`<br>`ChargingReserved` | A place is reserved for a vehicle: when its charge is decided, or when a place is freed for the oldest request in the queue. | `station`, `agv`, `from_queue` |
| `charging.requested`<br>`ChargingRequested` | A charge is decided and no place is free. The request joins the station's queue. | `station`, `agv` |
| `charging.started`<br>`ChargingStarted` | The vehicle arrives on its place and starts to charge. | `station`, `agv` |
| `charging.ended`<br>`ChargingEnded` | The vehicle reaches its level. It keeps its place. | `station`, `agv` |
| `charging.left`<br>`ChargingLeft` | The vehicle leaves the station's node, which frees its place. | `station`, `agv` |

An interrupted charge emits no `charging.ended`.

### Parking areas

| Type and class | Emitted when | Fields |
|---|---|---|
| `parking.reserved`<br>`ParkingReserved` | A place is reserved for a vehicle, when a move to the area is decided. | `area`, `agv` |
| `parking.entered`<br>`ParkingEntered` | The vehicle arrives on its place. | `area`, `agv` |
| `parking.left`<br>`ParkingLeft` | The vehicle leaves the area's node, which frees its place. | `area`, `agv` |
| `parking.released`<br>`ParkingReleased` | A reservation ends without an arrival. | `area`, `agv`, `reason` (`preempted`: a mission or a charge interrupted the move; `stopped`: the move ended elsewhere) |

## Plant warehouse

Classes in `simulatte.intralogistics.plant.events`. They exist once that package is imported, and are emitted
by a model built with `build_plant`, beside the intralogistics events above. Orders, batches and the trucks
waiting in the yard are not entities; the plant's coordinator records them in its state.

### Orders

| Type and class | Emitted when | Fields |
|---|---|---|
| `order.issued`<br>`OrderIssued` | The plant issues an order. | `order`, `sequence`, `issue`, `composition` (pairs of SKU id and quantity, in production order), `appointment`, `deadline` |
| `order.released`<br>`OrderReleased` | The order may be produced: at its release time, or at its issue if that is later. | `order`, `release` |
| `order.assigned`<br>`OrderAssigned` | The order is given a staging area. | `order`, `area`, `dock`, `sequence` (the number of the assignment in the run, from 1) |
| `order.staged`<br>`OrderStaged` | A pallet of the order is dropped off in its area, just after the `pallet.moved`. | `order`, `area`, `position`, `pallet` |
| `order.loaded`<br>`OrderLoaded` | A pallet of the order is dropped off in its truck, just after the `pallet.moved`. | `order`, `truck`, `position`, `pallet` |
| `order.completed`<br>`OrderCompleted` | The order's truck leaves with all its pallets, just after the `truck.departed`. | `order`, `loading_end`, `truck` |

- An order id is `order-<sequence>`.
- `order.issued` does not say when the truck will really arrive. That is known only at `truck.yard_arrived`.
- No event marks a deadline. An order is late when `loading_end` is after its `deadline`.

### Production lines

| Type and class | Emitted when | Fields |
|---|---|---|
| `batch.assigned`<br>`BatchAssigned` | A batch is given to a free line. | `line`, `batch`, `order`, `sku`, `quantity` |
| `production.started`<br>`ProductionStarted` | The line starts a pallet of the batch. | `line`, `batch`, `index` (of the pallet in the batch, from 0), `until` (when the pallet will be ready) |
| `production.finished`<br>`ProductionFinished` | The pallet is created on the line's stand, where it waits for its pick-up. | `line`, `batch`, `pallet` |
| `batch.completed`<br>`BatchCompleted` | The last pallet of the batch is picked up, and the line is free. | `line`, `batch` |

A batch id is `<order id>/<SKU id>`. The `production.started` of the first pallet follows `batch.assigned` at
once.

### Staging areas

| Type and class | Emitted when | Fields |
|---|---|---|
| `column.opened`<br>`ColumnOpened` | A column of the order's area opens for drop-offs, once every drop-off of the column before it has happened. | `order`, `area`, `column` |
| `column.done`<br>`ColumnDone` | Every pick-up of a column has happened. | `order`, `area`, `column` |
| `area.freed`<br>`AreaFreed` | The last pallet of the order is picked up from its area, which is then free for another order. | `area`, `order` |

The first column of an order is open from `order.assigned` and has no `column.opened`.

### Commitments

A pallet in the rack is committed to an order when a retrieval mission for it is confirmed.

| Type and class | Emitted when | Fields |
|---|---|---|
| `commitment.made`<br>`CommitmentMade` | A pallet is committed to an order, at the confirmation of its mission or when it replaces another pallet. | `order`, `pallet`, `mission` |
| `commitment.released`<br>`CommitmentReleased` | A commitment ends before its mission starts. | `order`, `pallet`, `mission`, `reason` (`revoked`, or `replaced`, which a `commitment.made` of the new pallet follows) |

### Yard and docks

| Type and class | Emitted when | Fields |
|---|---|---|
| `truck.yard_arrived`<br>`TruckYardArrived` | The truck of an order arrives and waits in the yard. | `order`, `dock` (the dock of the order's area, or null while it has none) |
| `truck.admitted`<br>`TruckAdmitted` | The truck enters its dock from the yard. | `order`, `dock`, `truck` |
| `dedication.started`<br>`DedicationStarted` | A vehicle that loads trucks starts to serve one truck only. | `agv`, `truck` |
| `dedication.ended`<br>`DedicationEnded` | That vehicle stops serving the truck only. | `agv`, `truck`, `reason` (`departed`: the truck left; `charging`: the vehicle went to charge) |

- A truck in the yard is not an entity. It becomes one, `truck-order-<sequence>`, when it is admitted:
  `entity.created` and `truck.arrived` come just before `truck.admitted`.
- The dedication events occur only under a policy that dedicates vehicles to trucks.

## Events of your own

A component of yours can declare and emit its own types: see
[Writing components that emit events](../observe/emitting-events.md). A trace lists every type it uses, with
its fields, as `Trace.catalog`.
