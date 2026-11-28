# Routers that continue a search, acceptance

Branch `feature/search-performance`, spec `specs/2026-11-27-route-search-reuse-design.md`. This file records the
evidence that the work produced and what it did not reach. Its three goals (design §1.3) are: (1) 8 simulated hours of
the 100-AGV benchmark under reservation control with the default router in 10 minutes of wall time on one core of the
maintainer's workstation; (2) every route a built-in router returns is the same as before, to the last bit; (3) no
change to the `Router` protocol, `standard_target`, the make-way and clearing rules, the dispatch strategies or any
caller of a router.

**The first goal was not reached, and no figure in this record says it was.** Goals 2 and 3 were met. By design
decision P10 the work stops at the measurements and the profile of what remains, and nothing was changed to reach the
target. The decision on what to do next is the maintainer's.

Every measurement was made at commit `80310d5`, the head named in the assignment of Task 6; its `src` is that of `2d88bf3`.
The commits that follow it (a scoped fix wave after the whole-branch review: the PyPy lane's time limit in CI, one test, memory
figures in docstrings, the benchmarks README) change tests, documents, docstrings and the CI limit only; the scoped review of
that wave compared the abstract syntax trees of the 156 files under `src` with docstrings stripped and found them equal
to this head's. Timings were taken on the host strangelove (AMD Ryzen 7 3800X, 16 threads, Ubuntu, CPython 3.14.0), each
one alone under an exclusive lock (`flock -x`) with the one-minute load average from `uptime` printed before and after.
The long batches of random worlds ran under a shared lock with at most 8 processes. The gates of "Gates" ran on bigboss
(Apple M4 Pro, CPython 3.14.3), which another project was loading (load average 40 to 100 during the first gates). The overhead gate is a timing and was
taken there, as the layout branch's gates were, and is reported with its load; no timing of the benchmark was taken on bigboss.
Nothing in this record was measured on the maintainer's workstation.

## Summary

| Question | Answer | Section |
|---|---|---|
| Is every route the same as before? | Yes. 29,400 runs of random worlds with every request of every router checked against the earlier search: 15,589,978 requests, 0 differences. The reviewers' independent comparisons found none either in the search code. | Same routes |
| Are the runs the same? | Yes. 18,000 records of the baseline `ad27ede` and this head are identical in every pair (3,000 worlds, six runs each); the safety monitor is clean on 18,000 runs and exits 0 on all three ranges. | Same runs; The safety monitor |
| Do the benchmark's fingerprints equal the baseline's? | Yes, at every slice of the five runs of the baseline record. | Fingerprints |
| Is the target met? | **No.** 8 simulated hours at the defaults took 1,986 s (33.1 minutes) on strangelove, against 10 minutes on the maintainer's workstation. It has not been measured on the workstation. | The target |
| Where does the time go? | About nine tenths of the run is the idle search (`standard_target`), and the router is about a quarter of the run; the rest of the idle search is the travel executor's route check and the traffic controller's admissibility test, which this design does not change. | Where the time goes |
| What did the work gain? | The router is up to 255 times faster per decision (0.26 ms against 22.7 ms for a repeated dispatch decision), the first 600 simulated seconds of the benchmark 31 times shorter (27.5 s against 863 s), and the whole run is still 1,986 s. | The gain |
| Do the gates pass? | Suite, lint, format, types, docs build, the CPython 3.11 lane and the PyPy lane passed; one test of `test_replay.py` failed under bigboss's load and passed alone on strangelove. The overhead gate passed in all 12 comparisons, on a loaded machine. One test of `test_large_fleet_benchmark.py` fails on Linux (Tests). | Gates |
| What is open? | The missed target, the memory of the default bound on large layouts, the benchmark's load rule, the oracle tests' share of the suite's time, a CI run that has not happened, and the confirmation on the workstation. | Open for the maintainer |

## Same routes

`tests/intralogistics/route_oracle.py` keeps the search code of `routing.py` at the baseline, copied unchanged, and
`CheckingRouter` calls it beside the router for every request, failing on any difference in nodes (by identity), cost
bits, `None` or exception. `checked_worlds` runs the random worlds of `tests/intralogistics/random_worlds.py` through
it, under both traffic controllers and the shortest-distance, fastest and congestion-aware routers, with every fleet's
router wrapped from outside the draw.

Seeds 9921000 to 9923999, 3,000 worlds, no variant imposed (`scratch-task-6/cw.py`, 50 seeds per job, 8 jobs at a time
under the shared lock):

```
python cw.py LO HI - shortest,fastest,congestion        (LO, HI = 9921000..9924000 in steps of 50)
```

Each imposed variant of the oracle on the first 300 of those seeds, 9921000 to 9921299:

| Variant | Seeds | Routers | Runs | Checked requests | Differences |
|---|---|---|---|---|---|
| none (no variant) | 9921000..9923999 | shortest, fastest, congestion | 18,000 | 9,687,230 | 0 |
| `astar` | 9921000..9921299 | shortest, fastest, congestion | 1,800 | 930,945 | 0 |
| `shared` | 9921000..9921299 | shortest, fastest, congestion | 1,800 | 950,534 | 0 |
| `turning` | 9921000..9921299 | shortest, fastest, congestion | 1,800 | 917,737 | 0 |
| `plain` | 9921000..9921299 | shortest, fastest, congestion | 1,800 | 932,422 | 0 |
| `weighted` | 9921000..9921299 | congestion | 600 | 270,042 | 0 |
| `wrapped_view` | 9921000..9921299 | shortest, fastest, congestion | 1,800 | 950,534 | 0 |
| `equal_origin` | 9921000..9921299 | shortest, fastest, congestion | 1,800 | 950,534 | 0 |

The first row is the 3,000 worlds without a variant. `weighted` is a congestion-aware router
over a shortest-distance base with a `wait_weight` of 3.7, so it has only the congestion router. Total of the table:
29,400 runs, 15,589,978 checked requests, 0 differences, 0 exceptions of the harness, 0 runs that failed. Every run in it is one `run_world` (one world, one controller, one router): a world gives six.

What the checks compare is what the oracle's module docstring says: nodes by identity, the cost to the last bit
(`struct.pack("d", ...)`), `None`, and the exception type and message of a request that raises, for every request the
run makes.

**The reviewers' own comparisons** (each reviewer wrote its own tools and used seeds of its own, 9930000 to 9933999 and
fix-round ranges; the figures are the reviewers', taken from the controller's ledger, not repeated here):

| Review | Seeds | What was compared | Result |
|---|---|---|---|
| Task 3 (the faster loop) | 9931000..9931999 | about 7.8 million answers of long-lived routers against the baseline's own module; 11,800 runs of random worlds; 1,200 paired records | 0 differences |
| Task 3, fix round | 9935400..9935499 | 180,000 answers with subclassed graphs | 0 differences |
| Task 4 (the shortest-distance router) | 9932000..9932999 | 6,600,000 request pairs through long-lived routers on 1,000 graphs (2,655,170 from a kept search); 26,200 runs of random worlds (13,554,560 checked requests); 1,800 paired records; interruptions at `heappop` and `heappush` | 0 differences; 3,158 wrong routes without the discard of an interrupted state |
| Task 4, fix round | 9935500..9935599 | about 2.2 million requests against the baseline's module (820 interruptions at `heappush`); 96 pickle and copy cells | 0 differences |
| Task 5 (the fastest router) | 9933000..9933999 | 4,500,000 requests through nine long-lived routers on 1,000 graphs (1,519,346 from a kept search; 501,669 that raised, with the baseline's exception type and message; 8,960 loop cuts; 4,052 interruptions); 11,800 runs (5,929,795 checked requests); 1,800 paired records | 0 differences; five Important findings, fixed |
| Task 5, fix round | 9935700..9935799 | sequence runs with negative zeros; re-entrant and `BaseException` cases | 0 differences |
| Whole branch | 9940000..9940059 | 360 paired records of `ad27ede` against the head | 360 of 360 identical |

(The first review found the oracle itself too weak: mutants of the router that survived all tests. The fixes of that
review are in the branch.)

## Same runs

The baseline `ad27ede` and this head ran the same random worlds, seeds 9921000 to 9923999, each under both controllers
and the three routers, and each run was reduced to one record: a SHA-256 over its event stream (every event's type and
fields), its initial and final entity states, its end time, whether the queue was empty, its monitor violations and its
fingerprint. The runner is `scratch-task-6/pair.py`; the baseline side imports `simulatte` from a copy of `ad27ede`'s
`src` (`diff -r` against `git archive ad27ede src`: identical) and the worlds from this head's `tests/` (the file
`random_worlds.py` is unchanged since `ad27ede`).

```
python pair.py LO HI OUT      # 60 jobs of 50 seeds per side, shared lock, 8 processes
```

Result (`scratch-task-6/summarize.py`): 3,000 worlds, 18,000 records of the head and 18,000 of the baseline, **0 pairs that differ**, 0 runs that raised on either side, 0 monitor violations, no record that carries a memory address; the head's records hold 20,543,916 events.

No pinned fingerprint, fixture or digest moved: the suite passed with the pins unchanged (Gates).

## The safety monitor

`benchmarks/layout_safety.py --worlds 1000 --first <F> --jobs 8` at the head, shared lock:

| Seeds | Worlds | Runs | Events | Raised | Not returned | Queue not empty | Violations | Exit | Wall s |
|---|---|---|---|---|---|---|---|---|---|
| 100000..100999 | 1,000 | 6,000 | 6,570,403 | 0 | 0 | 0 | 0 | 0 | 363 |
| 2000000..2000999 | 1,000 | 6,000 | 6,720,267 | 0 | 0 | 0 | 0 | 0 | 372 |
| 9921000..9921999 | 1,000 | 6,000 | 7,038,172 | 0 | 0 | 0 | 0 | 0 | 386 |
| total | 3,000 | 18,000 | 20,328,842 | 0 | 0 | 0 | 0 | | 1,121 |

The first two ranges give the event counts that the layout branch recorded (6,570,403 and 6,720,267), which is what
unchanged behaviour predicts.

## The benchmark's world and its calibration

`benchmarks/large_fleet.py`: a 50 x 50 lattice (2,562 nodes with the spurs of bays, parking areas and chargers; 4,962
arcs as the runner prints them), 3 m apart, rows and columns one-way and alternating (so the outer lanes form a ring),
warehouses of four bays on the border, eight parking areas and six charging stations inside, 100 AGVs with a
trapezoidal profile whose speed does not follow the battery, and a seeded Poisson stream of orders between warehouses.
`--rate` is orders per AGV per hour.

**The load is calibrated under reservation control, not in free flow** (design §11). The first text of the design
calibrated the stream in free flow, to a fleet busy 60 to 80 % of the time. At the baseline that world saturates under
reservation control: at 18 orders per AGV per hour the fleet completes about 0.33 orders per second against 0.5
submitted, no AGV is idle after about 450 simulated seconds, the idle search stops running, and the unmodified baseline
finishes the 8 hours in 1,005 s. A target measured there is met without this work and says nothing about a fleet that
keeps up. The rule is therefore: the largest rate, in whole orders per AGV per hour, at which the queue of pending
orders stays below 100 at the end of every simulated hour of 8, less one step. The first design text is not what was
built; this amendment is not confirmed by the maintainer.

The calibration (Task 2b; the head of its measurements has the same `src` as this one; seed 1 unless stated;
strangelove, untimed, shared lock):

| rate | submitted | completed | largest pending | pending at the end | deadlocks per simulated minute | stuck waits | most waits open | utilisation |
|---|---|---|---|---|---|---|---|---|
| 10 | 7,934 | 7,884 | 0 | 0 | 0.260 | 99 | 20 | 0.604 |
| 11 | 8,765 | 8,718 | 0 | 0 | 0.321 | 18 | 22 | 0.730 |
| 12 | 9,573 | 9,493 | 20 | 0 | 0.794 | 4 | 30 | 0.889 |
| 13 | 10,389 | 9,609 | 684 | 684 | 1.581 | 0 | 47 | 0.958 |
| 14 | 11,186 | 9,699 | 1,394 | 1,394 | 1.054 | 1 | 47 | 0.962 |
| 15 | 11,995 | 9,759 | 2,142 | 2,142 | 1.390 | 0 | 44 | 0.963 |
| 16 | 12,815 | 9,821 | 2,896 | 2,896 | 1.227 | 0 | 43 | 0.963 |

Rate 12 is the largest sustained (on seed 1 only), so the default is 11. Rate 11 on other seeds: seed 2 (0.463
deadlocks per minute, utilisation 0.748), seed 3 (0.335, 0.740), and from the review of Task 2b seed 4 (0.456, 0.775)
and seed 5 (0.358, 0.779); the queue was empty at the end of every hour on all five, so the default is sustained on five
seeds. The busy share at the default is 0.73 on seed 1 under reservation control (0.73 to 0.78 over five seeds) and 0.43
in free flow (seed 1 only). The utilisation the runner prints counts empty trips to parking and chargers and traffic
waits as busy. Rate 11 is about 90 to 93 % of the fleet's capacity under reservation control (about 12 orders per AGV
per hour), so the world is near saturation, not far from it.

## Fingerprints

The five commands of the baseline record (`WS/task-2-baseline-record.md`: rate 11, `cross_every` 1, seed 1; the baseline
tree is a copy of `trees/e0eb481` whose `src` is `ad27ede`'s, with the benchmark file of the commit that set the rate),
run at the head. The head's runs end on their own at the span of the record; the baseline's reservation rows were cut by
a budget of 900 s at the last completed slice, and the table compares the slices both completed. Head timings: each run
alone under the exclusive lock, from the tree root as `.venv/bin/python benchmarks/large_fleet.py <arguments>`.

| controller | router | arguments to `benchmarks/large_fleet.py` | span | baseline wall s | head wall s | load before / after (head) | events | slices equal | fingerprint |
|---|---|---|---|---|---|---|---|---|---|
| reservation | default | `--router default --until 600 --slice 30 --digest` | 600 s | 863.2 | 27.5 | 2.41 / 1.86 | 42,253 | 20 of 20 | `bfedb59dca53f4570902cd9afee9caa411691e9bfef06588a001fd843faf5801` |
| reservation | astar | `--router astar --until 1080 --slice 30 --digest` | 1,080 s | 875.5 | 665.3 | 1.71 / 1.08 | 76,623 | 36 of 36 | `796053f3dbab3d3f5f7b6ff4ab14ca48148e93b695793109e93e667a25b5be6c` |
| reservation | fastest | `--router fastest --until 360 --slice 30 --digest` | 360 s | 896.0 | 12.2 | 1.00 / 1.00 | 20,480 | 12 of 12 | `69a86fecfa905f7f9bee7bc047baebdb15f118a3eeb0e4976308cbac4b0f773d` |
| reservation | congestion | `--router congestion --until 180 --slice 30 --digest` | 180 s | 767.8 | 718.9 | 0.92 / 1.34 | 6,700 | 6 of 6 | `2b26c9542def56ea1b4af988744e70b4e098fb8735680104cbc33d063badc102` |
| free | default | `--controller free --until 3600 --slice 300 --digest` | 3,600 s | 363.3 | 5.5 | 1.23 / 1.29 | 79,125 | 12 of 12 | `4d677a4202c0077fd9468e15d04fa32d1e6f150b746cf2ad6e584ea16c2257ae` |

The fingerprint of each row is the baseline's, in full, at the last slice, and equal at all 86 slices of the five runs
(simulated time, events and fingerprint compared line by line, `scratch-task-6/compare_slices.py`). The head's runs end
on their own (exit status 0); the baseline's reservation rows were cut by its budget at 616.4, 1,104.8, 360.9 and 196.9
simulated seconds, and their wall seconds are those of the last completed slice. The "load" column is the one-minute average from `uptime`
at the start and the end of the run (every run was alone under the exclusive lock).

The baseline's wall seconds are the record's (its runs were alone, load 1.05 to 1.14 before). "Slices equal" compares
the simulated time, the events and the fingerprint at every slice line the two logs share (`compare_slices.py`).

## The target

The run (`benchmarks/large_fleet.py` at its defaults: 50 x 50, 100 AGVs, rate 11, `cross_every` 1, seed 1;
reservation control, the default router), from the tree root, alone under the exclusive lock on strangelove:

```
.venv/bin/python benchmarks/large_fleet.py --until 28800 --slice 3600 --digest
```

Load average before and after: 0.96 and 1.04. Full printed summary:

```
args: --until 28800 --slice 3600 --digest
python 3.14.0  load 0.96
world: 2562 nodes, 4962 arcs, 100 AGVs; built in 2.0 s
   sim_s   wall_s     events   subm   done  pend  waits stuck  dlk    mw maxopen strand  util  rss_mb
    3600    235.2     291814   1061   1002     0   2938     4   26   230      17      0  0.67     125  327c750d...
    7200    476.7     612529   2161   2096     0   6333     8   45   387      18      0  0.71     125  a24c50c4...
   10800    729.4     923782   3217   3176     0   9893     8   58   604      22      0  0.72     126  f947ee80...
   14400    980.6    1213675   4297   4235     0  12974     9   69   888      22      0  0.70     127  9c4f0d7f...
   18000   1235.4    1544280   5422   5359     0  16934    13   92  1048      22      0  0.72     128  a854c328...
   21600   1487.6    1872623   6523   6474     0  20518    16  105  1213      22      0  0.73     128  10cbf6a3...
   25200   1738.9    2176676   7620   7568     0  23632    18  126  1463      22      0  0.72     129  f88da5d8...
   28800   1986.4    2515080   8765   8718     0  27184    18  154  1585      22      0  0.73     129  cf6f8d6e...

completed: yes
simulated time reached: 28800.0 s of 28800 s
wall time: 1986.41 s (0.0690 wall s per simulated s)
events processed: 2515080
orders: submitted 8765, completed 8718, pending queue 0, largest pending queue at the end of a slice 0
traffic: waits 27184, stuck waits 18, deadlocks 154 (0.321 per simulated minute), make-way moves 1585
unresolved deadlocks: reported 0, standing at the end 0; largest number of waits open at once 22
AGVs stranded: 0
fleet utilization: 0.730
peak resident memory: 129 MB
fingerprint: cf6f8d6e63bb50d0b3bc1d696e9c5b289ba9e0c7a5f68a1c8598793c80458324
```

**The 8 simulated hours took 1,986 s, 33.1 minutes, on strangelove. The target is 10 minutes (600 s) on one core of the
maintainer's workstation. On strangelove the run took 3.3 times the target.** The wall time per simulated hour is flat
(235 to 255 s from the first hour to the eighth), so the cost does not grow with the length of the run. The Task 2b
measurement of the same run at the head of that task (same `src`) was 1,958.02 s (load 0.93 and 1.07), with the same
fingerprint, event count and every slice line: 1.4 % apart.

*Not measured on the workstation.* No timing was taken on bigboss (loaded by another project during this work) and no
figure of strangelove is converted into a workstation figure here. The one calibration that exists was taken earlier,
with bigboss loaded: a free-flow hour of an earlier scratch world took 468 s on strangelove and 268 s on bigboss; it is
quoted as that and no more. To measure the target on the workstation, on a quiet machine, from a clean checkout of this
head:

```
uv run --all-extras python benchmarks/large_fleet.py --until 28800 --slice 3600 --digest
```

It prints the fingerprint `cf6f8d6e63bb50d0b3bc1d696e9c5b289ba9e0c7a5f68a1c8598793c80458324` and the 2,515,080 events
above if the run is the same; the wall time is the figure to compare with 600 s.

**Validity of the world over the whole run** (the counts of the plan's Task 2 Step 3, from the summary above): orders
complete in every slice (1,002 done after the first hour, rising to 8,718, 47 still in the system at the end) and the
pending queue is 0 at the end of every slice; no AGV is stranded; 154 deadlocks, 0.321 per simulated minute (at most
one); no deadlock unresolved, none standing at the end. Peak resident memory 129 MB (125 MB at the first slice). The
largest number of waits open at once is 22. Design P13 asked for the number of *sleeping* waits; the benchmark records
only the waits open at once, which is an upper bound of it, and 22 is far below the 160 sleeping waits at which the
stuck-wait code costs about 12 ms per entry.

Reaching the target needs the run to be 3.3 times shorter on this host, and by design P10 it was not pursued.

## Where the time goes

Two measurements of the first simulated hour at the head (same command as the target with `--until 3600 --slice 3600`),
alone under the exclusive lock.

*Unprofiled, with `time.perf_counter` wrappers on seven functions*
(`scratch-task-6/breakdown.py`, the Task 2b reviewer's script): 243.1 s for the hour (load 0.99 before and 1.02 after);
the reviewer's measurement at the head of Task 4 was 239.1 s.

| part | calls | seconds | share of `standard_target` | share of the run |
|---|---|---|---|---|
| `standard_target` (the idle search) | 1,297 | 220.0 | 100 % | 89.8 % |
| `router.route` | 2,991,440 | 62.2 | 28.3 % | 25.4 % |
| `view.admissible` (controller) | 2,916,925 | 52.2 | 23.7 % | 21.3 % |
| `_check_route` (travel executor) | 2,920,455 | 43.2 | 19.7 % | 17.6 % |
| `controller.next_claim` | 3,006,468 | 19.4 | 8.8 % | 7.9 % |
| `view.blockers` | 2,909,725 | 13.3 | 6.0 % | 5.4 % |
| `view.resources` | 3,285,811 | 12.6 | 5.7 % | 5.2 % |

(The wrappers' calls include requests made outside `standard_target`, so a share can exceed what is inside it, and some
of the functions call each other: the five below `standard_target` add to 140.7 s, 64 % of it, and their shares overlap.)

*Profiled* (`--profile`, cProfile): 952.7 s for the same hour (3.9 times the unprofiled 243.1 s; load 0.94 before and
1.04 after); same counts (1,061 submitted, 1,002 completed, 291,814 events, 26 deadlocks). A profile weighs calls of tiny
functions about four times heavily here, so the own times of `Node.__hash__`, `dict.get` and `arc_between` are not
reported; the shares below are cumulative and good to about 4 points. Total own time 939.6 s.

| part | calls | cumulative s | share |
|---|---|---|---|
| `standard_target` | 1,297 | 867.6 | 92.3 % |
| `router.route` | 2,991,440 | 286.1 | 30.5 % |
|    of which `graph.path_length` (the `fsum` of the route's arc lengths) | 2,991,383 | 206.8 | 22.0 % |
|    of which the kept search (`continued`, including building the path, `_path` 32.4 s) | 2,991,317 | 53.7 | 5.7 % |
|    of which `reusable` | 2,991,440 | 8.0 | 0.9 % |
| travel executor `_check_route` | 2,920,617 | 198.5 | 21.1 % |
| `view.admissible` (controller) | 2,916,925 | 200.1 | 21.3 % |
|    of which `_gated` | 2,490,019 | 159.0 | 16.9 % |
| `next_claim` | 2,916,858 | 57.8 | 6.2 % |
| `view.blockers`, `view.resources` (within the above) | | 45.9 and 35.5 | 4.9 % and 3.8 % |
| `NearestIdleStrategy.select` (dispatch) | 1,061 | 6.9 | 0.7 % |
| `best_bay` (bay selection) | 2,107 | 0.4 | 0.0 % |
| controller `release` | 92,751 | 19.0 | 2.0 % |

**Reading.** The idle search is nine tenths of the run. It asks the router about 2,250 times per search (2,991,440 requests in
the hour, some of them outside the idle search). The continued search itself is about 6 % of the profile; what the router still spends is the cost of each
route: `graph.path_length`, an `fsum` of the arc lengths that must be returned to the last bit, is about a quarter of
the run (22 % of the profile). The rest of the idle search is in code that goal 3 of the design keeps unchanged: the
travel executor's check of each candidate route (`_check_route`, about a fifth), the controller's admissibility test
of its first claim (`admissible`, `_gated`, `next_claim`, `blockers`, `resources`; about a fifth of the profile for
`admissible` alone). Together about 65 % of the idle search is outside the router. Dispatch is 0.7 % and bay selection
0.0 %: the costs that design §1.2 measured in free flow are gone.

If every router call were free the 8 hours would still take about 1,480 s on strangelove (1,986 x (1 - 0.254)), 2.5 times
the target. Observation of the Task 2b reviewer, a design question and not part of this work: the 8 hours ask 24.6
million reusable requests from 394 origins, at most about 1.0 million distinct (origin, destination) pairs, each asked
about 24 times, and the `path_length` of each is recomputed at every request. A kept cost per pair is a float, not a
route, so P3 does not forbid it; this work did not try it (P10).

## The other routers, free flow and the saturated run

Each alone under the exclusive lock on strangelove, from the tree root as `.venv/bin/python benchmarks/large_fleet.py
<arguments>`, the world of the defaults.

| Run | Arguments | Result | Wall s | Load before / after |
|---|---|---|---|---|
| free flow, 8 h, default router | `--controller free --until 28800 --slice 3600 --digest` | completed; 8,765 submitted, 8,725 completed, pending 0 at every slice; no wait; utilisation 0.433; 658,565 events; 125 MB | 43.6 (0.0015 per simulated second) | 1.19 / 1.09 |
| reservation, `fastest`, 8 h | `--router fastest --until 28800 --slice 3600 --budget 1800` | completed within the budget; the run is the default router's run (the same 2,515,080 events, orders, deadlocks and waits as the default router's run); 130 MB | 1,782.6 (0.0619 per simulated second) | 0.96 / 1.09 |
| reservation, `congestion`, 8 h | `--router congestion --until 28800 --slice 3600 --budget 1800` | **cut by the budget** at simulated 277.5 s of 28,800 (alarm inside the first slice); 14,115 events, 83 orders submitted, 38 completed; 125 MB | 1,800.0 (6.49 per simulated second) | 1.00 / 1.14 |
| reservation, default, rate 18 (saturated), 8 h | `--rate 18 --until 28800 --slice 3600` | completed; 14,417 submitted, 9,566 completed, 4,754 pending at the end (pending at the end of each hour 522, 1,100, 1,691, 2,263, 2,917, 3,544, 4,174, 4,754); 733 deadlocks (1.527 per simulated minute), 59,576 waits, 9 make-way moves, none unresolved, no AGV stranded; utilisation 0.964; largest waits open at once 40; 2,988,603 events; 129 MB | 411.8 (0.0143 per simulated second) | 1.00 / 1.08 |

The congestion-aware router with a penalty is not continued (design P5), and it is the slow row: at the head it takes 6.5
wall seconds per simulated second at the start of the run, about 50 hours for the 8 simulated hours if that rate held.
At the baseline the same router took 767.8 s for 180 simulated seconds (4.3 s per simulated second, final baseline
record) and the head took 718.9 s (4.0 s per simulated second, Fingerprints) in the same span; the earlier provisional
record at rate 10 gave 645.0 s at the baseline and 607.3 s at Task 5's head. With its penalty the router costs about as much as it did: the head's time on that row is 0.94 of the baseline's.

The saturated line is the run that the design's first text would have measured: with no AGV idle the idle search stops
running, so 412 s here is not a measure of the search. The unmodified baseline finished the same world in 1,005 s (Task 2's measurement on this host, quoted in design §11, not
repeated here). The default row of the first table (rate 11) is the run the target is about.

## Memory

**The target run.** Peak resident memory of the 8-hour run at the default bound: 129 MB (125 MB after the first
simulated hour; 123 to 127 MB for the benchmark at the baseline, so the kept states add about 2 to 6 MB there). The
fastest router's run: 130 MB. The 8 hours ask from 394 distinct origins that can be continued (Task 2b's count, with the
default bound of 1,024 and no state discarded) and 188 that cannot.

**The size of a state** by `tracemalloc` on the benchmark's graph (2,562 nodes, 5,024 arcs by `outgoing`), one process
per kind, `scratch-task-6/memory6.py` on strangelove (CPython 3.14.0), 1,024 requests from 1,024 different origins to a
far destination each:

| Kind | Per state | 1,024 states by `tracemalloc` | Peak resident memory before and after |
|---|---|---|---|
| by length (`ShortestDistanceRouter`) | 39.9 kB | 40.8 MB | 124 and 146 MB (159 MB under tracemalloc) |
| by time, profile with limits, no turning model | 40.0 kB | 41.0 MB | 124 and 146 MB (162 MB under tracemalloc) |
| by time with a turning model | 180.1 kB | 184.4 MB | 124 and 275 MB (309 MB under tracemalloc) |

(The resident figure is the process peak, which includes the construction of the world, so the difference understates
what the states hold.) Another agent measured the size per node and per arc at this head, with `tracemalloc` on bigboss
(CPython 3.14.3), on lattices of 2,562, 10,062 and 22,562 nodes (`memory-figures.md` of the workspace; the docstrings of
`route_search.py` and the two routers carry them): a state by length or by time takes 13 bytes per node once settled and
at most 16.7 bytes per node at any point of a search on those graphs (34 to 43 kB at 2,562 nodes); a turning state takes
about 32 bytes per directed arc, at most 40.5 (162 to 204 kB); the graph's index adds 0.69, 2.77 and 6.88 MB, and the
numbered arcs of a search by time 1.05, 4.22 and 9.50 MB. The default bound of 1,024 states therefore holds up to about
17 MB per 1,000 nodes (44 MB at 2,562 nodes, 323 MB at most at 22,562) and about 42 MB per 1,000 arcs for turning
states (210 MB at 5,024 arcs); the whole-branch review's figures for the same quantity are 39, 138 and 300 MB at 2,562,
10,062 and 22,562 nodes, and about 1.4 GB extrapolated at the layout's limit of 100,000 nodes. These two statements agree
within the measurement; the 1.4 GB is not measured. The bound is a count over all of a router's graphs, so the memory
at it depends on the graphs.

**Turning states whose key moves at every request** (limits that follow a battery draining at rest, with a turning model):
166 to 187 MB by `tracemalloc` at the default bound, 283 to 387 MB resident against 124 MB for the benchmark, measured by
the review of Task 5; a bound of 205 made exactly the states that 1,024 made. The benchmark's own run does not show this
(its vehicles' speed does not follow the battery: 301 states by time in one simulated hour).

## The gain

All on strangelove, each run alone under the exclusive lock, the baseline `ad27ede`'s `src` against this head's,
alternating. The loads in the logs are the one-minute averages at the start of each run; for the runs below they were 1
to 4, the average still carrying the previous holder of the lock (another agent's shared jobs, a three-process
benchmark), and nothing else ran during a run.

**The benchmark's spans** (from "Fingerprints"): the first 600 simulated seconds under reservation control took 863 s
at the baseline and 27.5 s at this head (31 times less), the first 360 s with the fastest router 896 s and 12.2 s (73
times), and free flow for an hour 363 s and 5.5 s (66 times); with A* (never kept) 875.5 s and 665.3 s (0.76), with the
congestion-aware router (a penalty on every request) 767.8 s and 718.9 s (0.94). The baseline cannot run the 8 hours in
a practical time (it needed 863 s for the first 600 simulated seconds, 1.4 s per simulated second, while the AGVs are
still starting up), so there is no 8-hour baseline figure; the head's whole run is 0.069 s per simulated second.

**One standard search and one dispatch decision** on the 946-node world with 10 idle AGVs (`scratch-task-6/search_cost.py`,
7 repetitions per run, medians, two runs per side alternated base, head, head, base):

| Router | Case | 0.17.0 (two runs) | this head, first time (two runs) | this head, asked again (two runs) |
|---|---|---|---|---|
| default | standard search | 720.7, 713.1 ms | 40.2, 40.5 ms | 38.7, 38.8 ms |
| default | dispatch decision | 22.7, 22.4 ms | 3.92, 3.92 ms | 0.26, 0.26 ms |
| default, wrapped view | dispatch decision | 22.7, 22.4 ms | 16.8, 16.8 ms | 16.8, 16.7 ms |
| fastest | standard search | 1,353, 1,371 ms | 39.5, 39.5 ms | 36.5, 36.5 ms |
| fastest | dispatch decision | 43.1, 43.7 ms | 5.16, 5.22 ms | 0.17, 0.17 ms |
| fastest, wrapped view | dispatch decision | 48.6, 49.2 ms | 50.5, 50.7 ms | 50.2, 50.5 ms |
| congestion | standard search | 4,837, 4,728 ms | 4,509, 4,502 ms | 4,508, 4,461 ms |
| congestion | dispatch decision | 161.6, 159.8 ms | 144.2, 142.8 ms | 143.9, 143.1 ms |

(Load before each run 1.0 to 1.6. The "asked again" columns repeat the call right after the first from the same
origins; the wrapped view is a class that delegates every attribute to the built-in view and so is not one of its two
classes.) The default router's standard search is 18 times faster in the first call; its dispatch decision 5.8 times
faster at the first call and 87 times when the same origins are asked again; the fastest router's 34 and 8.4 and 255
times. A wrapped view gains nothing from kept searches (the second column equals the third) and gains from the faster
loop only with the default router.

**A fixed set of 2,450 route requests** between 50 random nodes of a 2,500-node lattice, free-flow view, one router
object for the set (`scratch-task-6/route_requests.py`, the script of Task 3's review; three runs per side, alternated;
the answer digests are equal on both sides in every run):

| Router | 0.17.0, three runs | this head, three runs |
|---|---|---|
| shortest, Dijkstra | 7.80, 7.84, 7.68 s | 0.126, 0.124, 0.124 s |
| shortest, A* | 2.56, 2.59, 2.54 s | 1.68, 1.67, 1.66 s |
| fastest, profile with limits | 19.96, 19.99, 19.68 s | 0.183, 0.180, 0.181 s |
| fastest, turning model | 83.4, 81.9, 80.8 s | 1.70, 1.67, 1.66 s |
| congestion-aware (a penalty) | 29.6, 29.7, 29.2 s | 25.3, 25.1, 25.1 s |

(Load at the start of these runs 3.0 to 4.4: the previous holder's tail.) Here the shortest-distance router is 62
times faster, the fastest router 110 and 49 times; A* and the penalised router, which keep nothing, 0.65 and 0.85 of the
time from the faster loop alone.

**What the gain does not cover.** The 8-hour run is dominated by what is left of the idle search outside the router
(Where the time goes), and goal 1 is missed by a factor of 3.3 on this machine. The gain is real where the router is the
cost (a dispatch decision, a standard search in a small world) and small where it is not.

## Tests

What the work added to the suite (the files of the branch, `git diff --stat d0a3205 80310d5 -- tests`):

- `tests/intralogistics/test_route_oracle.py` (111 tests) and its module `route_oracle.py`: the oracle, the checking
  router and the random-world sweeps. On strangelove the file takes 294.6 s (`pytest tests/intralogistics/test_route_oracle.py
  --no-cov`, exclusive lock; load 4.34 before, the previous job's tail, and 1.10 after); Task 1 measured 300 s there
  and 165 s on bigboss. It is the slowest addition of this work.
- `tests/intralogistics/test_route_search.py` (646 tests) for the continued searches and the routers that keep them
  (Tasks 4 and 5 and their fix rounds): 118.0 s on strangelove, same command, load 3.79 before and 1.69 after.
- `tests/intralogistics/test_large_fleet_benchmark.py` (25 tests): see the finding below. Other changes to existing
  files are additions: 72 lines in `test_graph.py` and 481 in `test_routing.py`; the only deleted lines are two
  import lines. No pin, fixture or digest was edited.

The suite before and now: 5,334 tests passed at `d0a3205` (9 min 15 s on bigboss under another project's load) and
6,168 at this head (1 skipped as before; 14 min 43 s on bigboss at a load of 40 to 100, see Gates), 834 more. The
oracle file's share of the suite's time was not measured in the same run: by the two figures above, on bigboss it is
about 165 s of the 883 s, a fifth.

**A finding on Linux, not fixed here (this task changes nothing under `benchmarks/` but a docstring).**
`tests/intralogistics/test_large_fleet_benchmark.py::test_a_run_cut_by_its_budget_exits_one` fails on strangelove
(Ubuntu, CPython 3.14.0) at this head, six times of six, and passes on bigboss (macOS, CPython 3.14.3, in the full
suite). The test gives `--budget 1e-9`. In `benchmarks/large_fleet.py` the alarm is armed with `signal.setitimer` before
the `print` of the header, which is outside the `try` that catches `OutOfBudget`; on Linux the alarm is delivered in that
`print`, and `OutOfBudget` leaves `main`. The benchmark's own use is not affected (a budget of seconds does not fire
before the loop), but a Linux CI lane that runs this file fails. I found no earlier Linux run of this file in the ledger, and no run of this branch on CI exists. The fix is to arm the alarm inside the `try` (or move the `print` above it); it is the
maintainer's or the controller's to make.

## Gates

Run on bigboss (Apple M4 Pro, macOS, CPython 3.14.3 unless the row says otherwise) from a `git archive 80310d5` copy
(`/tmp/t6-80310d5`, `uv sync --all-extras`), one after another with nothing edited, while another project loaded the
machine (one-minute load average 40 to 100 for rows 1 to 7, 3 to 6 for the overhead gate). The files are
under `.superpowers/sdd/2026-11-27-route-search/scratch-task-6/gates/`. The documents of this task do not change `src`,
`tests/` or `benchmarks/` except one docstring; the two rows marked "worktree" were repeated on the working tree with them.

| # | Gate | Command | Result |
|---|---|---|---|
| 1 | Tests and coverage | `uv run --all-extras pytest` | `Required test coverage of 99% reached. Total coverage: 99.22%`; `1 failed, 6167 passed, 1 skipped, 3 warnings in 883.51s (0:14:43)` (baseline at `d0a3205`: 5,334 passed, 1 skipped, 3 warnings, 99.21 %, 9 min 15 s). The failure is `tests/execution/test_replay.py::test_digest_mismatch_is_unverified_not_hidden`, which the harness warned can fail under load: alone on bigboss at a load of 100 it failed again (with `test_kpi_replication_replayed_at_full_is_verified`: `2 failed, 4 passed in 15.61s`); on strangelove under the shared lock, at a load of 8, `6 passed in 19.29s`. |
| 2 | Lint | `uv run --all-extras ruff check src tests benchmarks` | `All checks passed!` (worktree: the same) |
| 3 | Format | `uv run --all-extras ruff format --check` | `551 files already formatted` (worktree: `552 files already formatted`; the file lists of `ruff check` are equal, and the difference of one in this count was not traced) |
| 4 | Types | `uv run --all-extras ty check src` | `All checks passed!` (worktree: the same) |
| 5 | Docs | `uv run --all-extras zensical build` | `No issues found`, `Build finished in 5.40s`; worktree with the guide, changelog and design changes of this task: `No issues found`, `Build finished in 1.88s`, and `pytest tests/layout/test_acceptance.py tests/test_docs_links.py tests/test_docs_run_blocks.py tests/intralogistics/test_large_fleet_benchmark.py --no-cov -q`: `33 passed in 17.69s` |
| 6 | CPython 3.11 | `UV_PROJECT_ENVIRONMENT=<scratch>/py311-venv uv run --python 3.11 --frozen --all-extras pytest tests/intralogistics tests/layout --no-cov -q` | `3823 passed in 493.69s (0:08:13)` (Python 3.11.13; the layout branch's acceptance ran the same command) |
| 7 | PyPy lane (`ci.yml`) | `uv sync --dev --python pypy-3.11 --frozen` with `UV_PROJECT_ENVIRONMENT=<scratch>/pypy-venv`, then `MPLBACKEND=Agg UV_PROJECT_ENVIRONMENT=<scratch>/pypy-venv uv run --python pypy-3.11 --frozen pytest tests/core tests/execution tests/intralogistics tests/layout -o addopts="-q -p no:cacheprovider"` | `6036 passed, 24 skipped in 1375.30s (0:22:55)` (the installed `pypy-3.11`; at load 80 on bigboss) |
| 8 | Overhead gate | the `bench` job's step "Mode none against released and stripped 0.12.0 (gate)": `--mode none --warmup 1 --repeat 5 --processes 3`, both CI workloads, three rounds, the released and stripped environments of the layout branch's Task 11, limits +5.0 % and +12.5 % | pass in all 12 comparisons (below) |
| 9 | `benchmarks/intralogistics.py`, 0.17.0's source against this head | on strangelove, alternating, three rounds (below) | 0.82 of the time (-18 %), ungated |
| 10 | Studio (`pnpm typecheck`, `test`, `build`, `test:browser`) | | **Not run**: the work changes nothing under `studio/`, and its tests read only `studio/` and the trace fixtures. |
| 11 | Lanes on Linux | the test files of this work on strangelove | see Tests: `test_large_fleet_benchmark.py` has one failing test there. |

**Overhead gate (row 8).** `cd benchmarks`, branch side the archive copy's `.venv` (`simulatte.__file__` =
`/private/tmp/t6-80310d5/src/simulatte/__init__.py`, CPython 3.14.3); released 0.12.0 and the stripped copy in the
environments of the layout branch's Task 11 (printed as the imported packages); each baseline run just before the branch
run of the same workload; one-minute load average before the workloads 2.7 to 5.9 (other work of the machine, and
the gate's own three-process runs):

| Round | Workload | vs released: base, head, overhead (limit +5.0 %) | vs stripped: base, head, overhead (limit +12.5 %) | Verdict |
|---|---|---|---|---|
| 1 | u90 | 0.642 s, 0.483 s, -24.7 % | 0.444 s, 0.483 s, +8.9 % | pass, pass |
| 1 | u95 | 0.676 s, 0.519 s, -23.2 % | 0.486 s, 0.519 s, +6.9 % | pass, pass |
| 2 | u90 | 0.649 s, 0.493 s, -24.0 % | 0.456 s, 0.493 s, +8.2 % | pass, pass |
| 2 | u95 | 0.690 s, 0.529 s, -23.4 % | 0.492 s, 0.529 s, +7.5 % | pass, pass |
| 3 | u90 | 0.662 s, 0.500 s, -24.4 % | 0.456 s, 0.500 s, +9.7 % | pass, pass |
| 3 | u95 | 0.690 s, 0.528 s, -23.4 % | 0.491 s, 0.528 s, +7.7 % | pass, pass |

Against the stripped copy the six comparisons run from +6.9 % to +9.7 % (the highest, round 3 u90, is 2.8 points
under the limit); the layout branch's own record at its head gave +7.4 % to +8.2 %. The workloads are job shops, which
this work does not touch, and the machine was loaded, so this is a pass with less margin than a quiet run would show,
not a measurement of any cost of this work.

**`benchmarks/intralogistics.py` (row 9).** Command from `benchmarks/` of the head's tree on strangelove, under the
exclusive lock, alternating (before first in rounds 1 and 3, after first in round 2):
`PYTHONPATH=<ad27ede src> .venv/bin/python intralogistics.py --mode none --warmup 1 --repeat 5 --processes 3
--no-memory` for "before" (`simulatte.__file__` printed from the baseline copy), the same without `PYTHONPATH` for
"after"; `compare.py --report-only`:

| Round | Before median (IQR) | After median (IQR) | Ratio | Load before the after run (1 min) |
|---|---|---|---|---|
| 1 | 9.277 s (0.111) | 7.596 s (0.107) | 0.819 | 1.15 |
| 2 | 9.233 s (0.070) | 7.571 s (0.043) | 0.820 | 1.05 |
| 3 | 9.233 s (0.047) | 7.528 s (0.294) | 0.815 | 3.92 (the load was 3.9 to 8.0 during that run and its IQR is 0.294: a disturbed run) |

This is the scaled-up advanced example (20 AGVs, 20 shifts, free flow): the head takes 0.82 of the time of 0.17.0's
source. The gain is that of the faster inner loop and the kept searches in a small world.

## Seeds used by this work

Random-world seeds, all in one place (the earlier ranges of the layout branch are in
`specs/research/2026-11-23-layout-only-models-acceptance.md`):

| Range | Used for |
|---|---|
| 9920000..9920049 | the tests of Task 1 |
| 9920100..9920299 | the tests of Task 4 |
| 9920300..9920499 | the tests of Task 5 |
| 9921000..9923999 | this record: same routes, same runs; the variants on 9921000..9921299; the safety monitor on 9921000..9921999 |
| 9924000..9924999, 9925000..9925999, 9926000..9926999, 9927000..9927999 | the implementers of Tasks 1, 3, 4 and 5 |
| 9930000..9933999 | the reviews of Tasks 1, 3, 4 and 5 (9930000 to 9930999, 9931000 to 9931999, 9932000 to 9932999, 9933000 to 9933999) |
| 9935000..9935799 | fix rounds and their re-reviews |
| 9936000..9936059 | the graphs of the custom router check in the guide |
| 9940000..9940059 | the whole-branch review |

## Open for the maintainer

1. **The target was missed.** 8 simulated hours of the 100-AGV benchmark under reservation control took 1,986 s on
   strangelove, 3.3 times 600 s; it was not measured on the workstation. Design P10 stops the work here and leaves the
   decision to the maintainer. Where the rest of the time is (Where the time goes): `graph.path_length` of each route
   (an `fsum` per request, about a quarter of the run); the travel executor's check of each candidate route; the
   controller's admissibility test and claims. Together about 65 % of the idle search is in code outside the router,
   which goal 3 keeps unchanged. If the router cost nothing the run would still take about 1,480 s here. A kept cost per
   (origin, destination) pair is a float and not a route, so P3 allows it; this work did not try it.
2. **The benchmark's load rule changed from the first design** (§11, P8 as amended): the stream is calibrated under
   reservation control, not in free flow. The amendment is the controller's and is not confirmed by the maintainer. The
   largest sustained rate (12) rests on seed 1; the default is 11, which is about 90 to 93 % of capacity.
3. **The memory of the default bound on large layouts.** 1,024 is a count: up to about 17 MB per 1,000 nodes for states
   by length or by time (44 MB at 2,562 nodes, 323 MB at most at 22,562, about 1.4 GB extrapolated and not measured at the
   layout's limit of 100,000 nodes) and about 42 MB per 1,000 arcs for turning states, and a key that moves at every request
   fills it (166 to 187 MB by `tracemalloc`, 283 to 387 MB resident for turning states, measured by the Task 5 review). The
   guide says to set `max_states` for a large layout. Whether the default should be a memory budget instead of a count
   is a change to decision P6, which is the maintainer's.
4. **The route-oracle tests' share of the suite's time**: 295 s on strangelove for `test_route_oracle.py`, about a fifth
   of the suite's time on bigboss, the largest addition of the work (Tests). The sample can be cut at the price of
   detections (the review of Task 1 showed that every smaller sample loses or thins one).
5. **The branch has never run on CI.** The push was refused in the controller's session, so no lane of
   `ci.yml` has run it. The PyPy lane took about 22 minutes at the baseline against a limit of 30; with this branch's tests the
   whole-branch review estimates 27.5 to 29.5 minutes. On bigboss (loaded) the lane's command took 23 minutes here for
   6,036 tests. The limit is being raised to 45 minutes in a separate commit: to be confirmed by the first CI run.
6. **A test that fails on Linux** (Tests): `test_a_run_cut_by_its_budget_exits_one` fails on strangelove and passes on
   bigboss. It is a defect of `benchmarks/large_fleet.py` (the alarm is armed outside the `try`), found at the end of
   this task, not fixed here.
7. **The confirmation on the workstation.** P14 wanted the 10-minute figure confirmed on the workstation itself, quiet,
   before the record is final; this record is final without it. The command and the fingerprint to expect are in "The
   target".
8. **Smaller items.** `P13` asked for the number of sleeping waits; the benchmark records the waits open at once (22 over
   the target run, 47 at rates 13 and 14, 40 at rate 18), an upper bound. The unprofiled breakdown was made on the first hour
   only. The overhead gate was run on a loaded bigboss (Gates). The design's §5.1 table, §5.3 and the header's
   "Amended" line still say what the code no longer does (states "as long as the graph"; leg times kept in the state);
   the controller aligns them after this record.
