# Before and after

Each pair quotes a passage written the wrong way, says what is wrong for the reader, and writes it as it should
be. The quoted passages are examples of what not to write; they are not a source of facts, and the files they name
may read differently now. In an
"after" nothing is invented: it keeps the facts the reader can use and drops or moves the rest. When a rewrite
needs a fact the passage does not give, read the code, do not guess.

## 1. A page opening

Before (`docs/guides/plant.md`, second paragraph of the page):

> Rules are cited by their ids in parentheses. `G-36`, `A-31` and `F-34` are rules of the companion specification, `specs/2026-12-02-plant-warehouse-model.md`, which is the normative reference for every formula, default and rule; `W71` and the like are decisions of the design, `specs/2026-12-02-warehouse-design.md`, section 4. The plant is built on the fleet layer: read [Pallets, positions and missions](pallets-and-missions.md) and [Decision slots, the coordinator and the controller](decisions.md) first; the network, lanes and traffic are in the [intralogistics guide](intralogistics.md) and the [layout guide](layout.md).

The opening teaches the reader a citation system for documents they cannot open, and tells them to read four
long pages before this one. It does not say what the plant is or what the page will let them do.

After (the opening of the Plant warehouse overview):

> The plant warehouse is a complete model of a plant: production lines fill a rack, orders are retrieved to
> staging areas and loaded on trucks at the docks, and three AGV fleets move the pallets. You choose the
> policies that take its decisions, by name or by writing your own, and compare them on the same demand.
>
> This page shows what the model contains and runs a first plant. After it you can run a reference plant, read
> its KPIs and change one policy.
>
> You need Simulatte installed. You do not need the intralogistics pages first; the tutorial links to them where
> a concept is used.

The rules the codes pointed at are stated in the plant's reference pages, without the codes.

## 2. A rule buried in one paragraph

Before (`docs/guides/plant.md`, "The network"):

> **Rack aisles are exclusive blocks** (G-38, W72). Each service aisle is one zone `aisle:W<k>` of capacity 1 with hold-back over the aisle's non-crossing nodes (in a longitudinal warehouse its accesses and the slot nodes; in a transverse one the slot nodes). It is one zone for the whole aisle, not one for each block: with a zone for each block a vehicle in one block that asks for the next across an internal cross aisle, while another does the reverse, closes a cycle. One vehicle is in an aisle at a time, and a vehicle that finds it held waits outside it, on the node before the aisle's junction (a backbone node, or a node of a cross or end aisle), never on a node of the aisle. No traffic corridor is derived over an aisle's nodes (the builder gives them to `ReservationController(no_corridor=)`), nor over a row's; on the plant's networks that leaves no corridor at all. This is infrastructure and holds whatever the slots decide, so a policy cannot deadlock two vehicles inside an aisle. In a transverse warehouse the end aisles are two-lane like the internal cross aisles, so a vehicle held out of an aisle waits on one of them or on a backbone. That needs `cross_aisle_capacity` of 2: with 1 under `congestion` the SR-03A deadlock that the end aisles' capacity removes returns under `WaitOnly`; validation warns (rule G-36) and does not refuse the configuration.

One paragraph of 230 words holds a rule, its reason, an implementation detail, and a warning about a
configuration value, which comes last and inside a clause. Every parenthesis has the weight of the rule.

After (reference, "Rack aisles"):

> **One vehicle per rack aisle.** Each rack aisle is a zone of capacity 1, named `aisle:W<k>`. A vehicle that
> finds the aisle held waits outside it, on the node before the aisle's junction. The plant enforces this whatever
> your policies decide, so no policy can deadlock two vehicles inside an aisle.
>
> !!! warning "Keep `cross_aisle_capacity` at 2 in a transverse warehouse"
>     A vehicle held out of an aisle waits on an end aisle or a backbone. With a capacity of 1 the waiting
>     vehicles can deadlock under `WaitOnly`. Validation warns about the value and does not refuse it.

The reason for one zone per aisle and not one per block goes to the explanation page on deadlocks. The
`no_corridor` argument is how the builder does it; a user of the plant never passes it, so it is not on the page.

## 3. A rule told as history

Before (`docs/guides/intralogistics.md`, "Idle vehicles"):

> **Service nodes** are the nodes a holder serves its positions from (a buffer's, a stand's or a dock's node, a rack's aisle nodes, and a staging area's position and access nodes with the junction of each row) and the nodes of the fleet's charging stations (`fleet.service_nodes`), computed at activation. Under a controller that enforces occupancy, no vehicle may rest on one. This replaces the clearing of service nodes that the coordinator of 0.18.0 did by itself (see the [changelog](https://github.com/dmezzogori/simulatte/blob/main/CHANGELOG.md)): moving off is now a decision of the rest slot (`StayInPlace` and `NearestParking` make it), `Stay` on a service node from which the standard search finds a node is an invalid decision, and the round fails the run when a controller that decides rest leaves an idle vehicle there (rule `stay_on_service_node`; see [the decisions guide](decisions.md#the-service-node-rule)). A vehicle whose last rest move ended at that instant where it started may stay for that instant.

The present rule is told as a change from 0.18.0, which a new reader never used, and the whole rule is stated
here and again in the decisions guide.

After (in the explanation of idle vehicles):

> **Service nodes** are the nodes where vehicles are served: the nodes a holder serves its positions from, and
> the nodes of the fleet's charging stations. `fleet.service_nodes` lists them once the environment is activated.
>
> Under a traffic controller that enforces occupancy, an idle vehicle may not rest on a service node, since it
> would block the next vehicle served there. Moving it off is a decision of the rest slot: the stock slots
> `StayInPlace` and `NearestParking` make it. [The service-node rule](decisions.md#the-service-node-rule) says
> which answers are invalid and when the run fails.

The rule's details (the invalid `Stay`, the failure, the exception for a move that ended where it started) are
stated once, in the reference the link points at. The change from 0.18.0 is in the changelog already.

## 4. A measurement with its record

Before (`docs/development/studio.md`, "The `plant100` bench"):

> `plant100` in `studio/bench/glyphs.py` is a plant of four racks (2,000 slots), four staging areas, four docks, eight stands (line outputs) and 100 vehicles on a network declared by `Explicit` under `ReservationController`, recorded for 1,800 s. Its scene p95 on bigboss (Apple M4 Pro, ANGLE on Metal) is 6.2 to 6.4 ms in three runs (2026-12-10, `d6887ebf`, load 2.4 to 2.8, with the yard and the trucks drawn; 5.8 ms before them) against the budget of 16.7 ms, and `fleet100` 4.4 to 4.6 ms (with the vehicle labels placed too, `51b41de7`, 1-minute load 3.8 to 4.2; 5.9 and 4.4 to 4.5 with the facility labels only, `78bef16e`; 5.8 to 5.9 and 4.5 to 4.7 before any placement); the figures and the shot are in the acceptance record, and the commands in `studio/bench/README.md`.

A host name, dates, commit hashes, machine load and three generations of earlier figures. A contributor needs
the budget, the bench and how to run it.

After (Project, Studio development):

> **The frame-time budget.** The map must draw a frame within 16.7 ms at the 95th percentile. Two benches check
> it: `plant100`, a plant of 2,000 rack slots with 100 vehicles, and `fleet100`. Both take under 7 ms on an Apple
> M4 Pro. `studio/bench/README.md` has the commands; run them after a change to the drawing code.

The runs, dates and hashes belong to the pull request that made the change. The same page had sections named
"The map (0.18)" and "The map (0.19)": a page is organised by what the reader does, never by the version in which
something arrived.

## 5. A docstring

Before (`src/simulatte/intralogistics/plant/builder.py`, `Plant.attach_kpis`):

> ```python
> def attach_kpis(self) -> PlantCollectors:
>     """Attach the plant's KPIs (companion §14, design §6.6) and return them: :class:`PlantKPIs` on the
>     coordinator (M-01 to M-09, M-11, M-13 to M-15), and plan 1's ``FleetKPIs`` (M-10, the charges and energy of
>     M-12) and ``TrafficKPIs`` (the waits, stuck waits and deadlocks of M-12) of every fleet, by its key of
>     :attr:`fleets`.
>
>     ``RuntimeError`` naming ``attach_kpis`` once the environment is activated, and ``ValueError`` when a collector
>     of the environment already produces one of their KPIs, in both cases with nothing attached: KPIs attached after
>     activation would miss the start of the window. Collectors are observers: attaching them changes no digest, draw
>     or decision (R-05).
>
>     The travel inside a truck is counted apart from the drop-off by :class:`PlantKPIs` (``<t>_service_time_mean``
>     leaves it out, M-10). Plan 1's ``FleetKPIs`` reads the vehicle's state, which stays ``SERVICE`` through a
>     service's phases, so its ``time_service`` includes the bed travel: a deviation of the generic layer from M-10,
>     left open."""
> ```

The first sentence cannot be read without two documents. The exceptions are prose, so the rendered page shows no
`Raises` section. "A deviation ... left open" is a note between developers.

After:

> ```python
> def attach_kpis(self) -> PlantCollectors:
>     """Attach the plant's KPI collectors and return them.
>
>     Attaches :class:`PlantKPIs` to the coordinator, and a ``FleetKPIs`` and a ``TrafficKPIs`` to every fleet.
>     Call it before the run starts: KPIs attached later would miss the start of the window. Collectors are
>     observers, so attaching them changes no draw, decision or digest.
>
>     The two count the travel inside a truck differently: :class:`PlantKPIs` leaves it out of
>     ``<t>_service_time_mean``, and ``FleetKPIs`` includes it in ``time_service``.
>
>     Returns:
>         The plant's collectors, and each fleet's under its key of :attr:`fleets`.
>
>     Raises:
>         RuntimeError: The environment is already activated. Nothing is attached.
>         ValueError: A collector of the environment already produces one of these KPIs. Nothing is attached.
>     """
> ```

If the difference between the two service times is a defect to fix, it is an issue on GitHub, not a sentence in a
docstring.

## What the pairs have in common

- The first sentence of the "after" is the thing the reader can use.
- A code is replaced by the rule it stood for, or it goes with the sentence that only served the code.
- What the reader must not miss is taken out of the paragraph and made a warning.
- Details move to the one page that owns them, and a link replaces them.
- The "after" is shorter, and nothing a user needs is lost.
