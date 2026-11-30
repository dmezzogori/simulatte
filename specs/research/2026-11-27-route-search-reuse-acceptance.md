# Routers that continue a search, acceptance record in two parts

Branch `feature/search-performance`, design `specs/2026-11-27-route-search-reuse-design.md`. This record has two parts.
**Part 1** describes the branch at `80310d5` (measured 2026-11-28), before Assignment 2 (design §12): routers that keep
and continue a search, with the target missed and the work stopped by design decision P10. **Part 2**, at the end,
describes the code's final state at `dfd4bfd` (measured 2026-11-29), after Assignment 2 added kept route costs (E1)
and the ranked idle search (E2). Part 1's figures stay as they were measured; where a statement of Part 1 is no longer
true of the head it carries the mark "(superseded 2026-11-29: see Part 2, <section>)".

The result at the head `dfd4bfd`. Routes and runs are unchanged against the baseline `ad27ede`: 29,400 runs of random
worlds with 15,790,943 checked requests and 0 differences, and 15,600 runs with 696,380 idle searches and 0
differences (seeds 9950000 to 9952999, the variants on 9950000 to 9950299), 18,000 paired records identical (seeds
9950000 to 9952999), and the benchmark's fingerprints equal at 86 of 86 slices. The 8 simulated hours of the target
run took 543.56 s and 541.83 s on the host strangelove (AMD Ryzen 7 3800X), under the 600 s of the target. The target
has not yet been timed on the maintainer's workstation (Part 2, Open for the maintainer, item 1).

The maintainer's workstation is the host bigboss, an Apple M4 Pro (design §1.1). The gates of both parts (the suite,
lint, format, types, the docs build, the CPython 3.11 and PyPy lanes and the overhead gate) ran there, under the loads
stated with each: another project was loading the machine. The benchmark and the target were timed only on strangelove.

## Evidence

The raw evidence is outside the repository. On bigboss it is in the controller's workspace,
`.superpowers/sdd/2026-11-27-route-search/` of the main checkout (git-ignored; `WS/` in this record): the reports of
each task and review, the ledger `progress.md`, `memory-figures.md`, and the directories `scratch-task-6/` and
`scratch-task-9/` with the scripts and the gate logs (`scratch-task-<n>/` below means `WS/scratch-task-<n>/`). On
strangelove it is in `~/Developer/simulatte-perf/`: the copies of commits in `trees/<sha7>/`, the scripts in
`scratch/task-<n>/` and every log in `out/task-<n>/`. The helper scripts named in the commands of this record
(`cw.py` and `cwidle.py` for the oracles, `pair.py` for the paired records, `summarize9.py`, `compare_slices.py`,
`breakdown8.py`, `search_cost.py`, `route_requests.py`, and the gate scripts `gates9.sh`, `gate9.sh`, `slgates9.sh`)
live there, not in the repository. `cw.py` and `cwidle.py` need `TREE=<tree>` and `PYTHONPATH=<tree>/src:<tree>`, and
assert that `simulatte` comes from that tree; `pair.py` needs `SRC=<the directory that holds simulatte>` and
`TESTS=<the tree that holds tests/>`, with both on `PYTHONPATH`.

A reader without those directories can repeat every result with the repository's own tools, from the root of a
checkout of the head. One example of each, run on bigboss on 2026-11-29 (a difference from an oracle raises
`AssertionError`):

| Tool | Example | Printed |
|---|---|---|
| `tests/intralogistics/route_oracle.py::checked_worlds` | `uv run --all-extras python -c "from tests.intralogistics.route_oracle import checked_worlds; runs = list(checked_worlds(range(9950000, 9950002), variants=())); print(len(runs), sum(r.calls for r in runs))"` | 12 runs, 4,949 checked requests |
| `tests/intralogistics/idle_search_oracle.py::checked_idle_worlds` | `uv run --all-extras python -c "from tests.intralogistics.idle_search_oracle import checked_idle_worlds; runs = list(checked_idle_worlds(range(9950000, 9950002))); print(len(runs), sum(r.searches for r in runs), sum(r.none for r in runs))"` | 6 runs, 395 searches, 306 of them None |
| `benchmarks/layout_safety.py` | `uv run --all-extras python benchmarks/layout_safety.py --worlds 2 --first 9950000 --jobs 2` | 12 runs, 12,515 events, 0 raised, 0 not returned, 0 queue not empty, 0 violations, exit 0 |
| `benchmarks/large_fleet.py` | `uv run --all-extras python benchmarks/large_fleet.py --until 600 --slice 30 --digest` | 42,253 events, fingerprint `bfedb59dca53f4570902cd9afee9caa411691e9bfef06588a001fd843faf5801` (the default row of Fingerprints) |

---

# Part 1: before Assignment 2, at `80310d5` (2026-11-28)

This part records the evidence that the work produced up to `80310d5` and what it did not reach. Its three goals
(design §1.3) are: (1) 8 simulated hours of the 100-AGV benchmark under reservation control with the default router in
10 minutes of wall time on one core of the maintainer's workstation; (2) every route a built-in router returns is the
same as before, to the last bit; (3) no change to the `Router` protocol, `standard_target`, the make-way and clearing
rules, the dispatch strategies or any caller of a router.

**The first goal was not reached, and no figure in this record says it was.** Goals 2 and 3 were met. By design
decision P10 the work stops at the measurements and the profile of what remains, and nothing was changed to reach the
target. The decision on what to do next is the maintainer's. (Superseded 2026-11-29: the maintainer decided on
Assignment 2, design §12, which changed `standard_target` and lifted goal 3 for it; the 8 hours took 543.6 s on
strangelove; see Part 2, The target.)

Every measurement was made at commit `80310d5`, the head named in the assignment of Task 6; its `src` is that of `2d88bf3`.
The commits that follow it (a scoped fix wave after the whole-branch review: the PyPy lane's time limit in CI, one test, memory
figures in docstrings, the benchmarks README) change tests, documents, docstrings and the CI limit only; the scoped review of
that wave compared the abstract syntax trees of the 156 files under `src` with docstrings stripped and found them equal
to this head's. Timings were taken on the host strangelove (AMD Ryzen 7 3800X, 16 threads, Ubuntu, CPython 3.14.0), each
one alone under an exclusive lock (`flock -x`) with the one-minute load average from `uptime` printed before and after.
The long batches of random worlds ran under a shared lock with at most 8 processes. The gates of "Gates" ran on bigboss
(the maintainer's workstation, Apple M4 Pro, CPython 3.14.3), which another project was loading (load average 40 to 100
during the first gates). The overhead gate is a timing and was taken there, as the layout branch's gates were, and is
reported with its load; no timing of the benchmark or of the target was taken on bigboss.

## Summary

All rows are of `80310d5`; the timings are strangelove's.

| Question | Answer | Section |
|---|---|---|
| Is every route the same as before? | Yes. 29,400 runs of random worlds (seeds 9921000 to 9923999, the variants on 9921000 to 9921299) with every request of every router checked against the earlier search: 15,589,978 requests, 0 differences. The reviewers' independent comparisons found none either in the search code. | Same routes |
| Are the runs the same? | Yes. 18,000 records of the baseline `ad27ede` and this head are identical in every pair (3,000 worlds, seeds 9921000 to 9923999, six runs each); the safety monitor is clean on 18,000 runs and exits 0 on all three ranges (100000 to 100999, 2000000 to 2000999, 9921000 to 9921999). | Same runs; The safety monitor |
| Do the benchmark's fingerprints equal the baseline's? | Yes, at 86 of 86 slices of the five runs of the baseline record (rate 11, `cross_every` 1, seed 1). | Fingerprints |
| Is the target met? | **No.** 8 simulated hours at the defaults took 1,986 s (33.1 minutes) on strangelove, against 10 minutes on the maintainer's workstation. It has not been measured on the workstation. (Superseded 2026-11-29: 543.6 s and 541.8 s on strangelove at `dfd4bfd`; see Part 2, The target.) | The target |
| Where does the time go? | About nine tenths of the run is the idle search (`standard_target`), and the router is about a quarter of the run (first simulated hour, unprofiled); the rest of the idle search is the travel executor's route check and the traffic controller's admissibility test, which this design does not change. (Superseded 2026-11-29: the idle search is about two thirds of the run; see Part 2, Where the time goes now.) | Where the time goes |
| What did the work gain? | A repeated dispatch decision is 87 times faster with the default router (0.26 ms against 22.7 ms) and 255 times with the fastest router (0.17 ms against 43.4 ms); the first 600 simulated seconds of the benchmark are 31 times shorter (27.5 s against 863 s), and the whole run is still 1,986 s. (Superseded 2026-11-29 for the whole run: 543.6 s; see Part 2, The gain.) | The gain |
| Do the gates pass? | Suite, lint, format, types, docs build, the CPython 3.11 lane and the PyPy lane passed on bigboss under load; one test of `test_replay.py` failed under bigboss's load and passed alone on strangelove. The overhead gate passed in all 12 comparisons, on a loaded machine. One test of `test_large_fleet_benchmark.py` fails on Linux (Tests). (Superseded 2026-11-29: that test was fixed in `8a5b400`; see Part 2, Tests.) | Gates |
| What is open? | The missed target, the memory of the default bound on large layouts, the benchmark's load rule, the oracle tests' share of the suite's time, a CI run that has not happened, and the confirmation on the workstation. (Superseded 2026-11-29: see Part 2, Open for the maintainer.) | Open for the maintainer |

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
finishes the 8 hours in 1,005 s on strangelove (Task 2's measurement). A target measured there would time a run in which
the idle search does not run, and says nothing about a fleet that keeps up. The rule is therefore: the largest rate, in
whole orders per AGV per hour, at which the queue of pending orders stays below 100 at the end of every simulated hour
of 8, less one step. The first design text is not what was built; this amendment is not confirmed by the maintainer.

The calibration (Task 2b, at tree `a2aa51a`, whose `src` is that of `c4f1eb1`: it differs from this head's by Task 4's
fix and Task 5, in `route_search.py` and `routing.py`, with the same routes; seed 1 unless stated; strangelove, untimed,
shared lock):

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
maintainer's workstation. On strangelove the run took 3.3 times the target.** (Superseded 2026-11-29: 543.6 s and 541.8
s at `dfd4bfd`; see Part 2, The target.) The wall time per simulated hour is flat (235 to 255 s from the first hour to
the eighth), so the cost does not grow with the length of the run. The Task 2b measurement of the same run (tree
`a2aa51a`, whose `src` is `c4f1eb1`'s and differs from this head's by Task 4's fix and Task 5) was 1,958.02 s (load 0.93
and 1.07), with the same fingerprint, event count and every slice line: 1.4 % apart, between two versions of the
default router's code.

*Not measured on the workstation.* No timing was taken on bigboss (loaded by another project during this work) and no
figure of strangelove is converted into a workstation figure here. The one calibration between the machines is from the
release coordinator's assignment, measured before this work on an earlier scratch world with bigboss under load: a
free-flow hour took 468 s on strangelove and 268 s on bigboss (strangelove was the slower). No log of it is in this
work's evidence; it is quoted as that and no more. To measure the target on the workstation, on a quiet machine, from a
clean checkout of this head:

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
(Superseded 2026-11-29: Assignment 2 pursued it; see Part 2, The target.)

## Where the time goes

Two measurements of the first simulated hour at the head (the target's command with `--until 3600 --slice 3600` and
without `--digest`; the profiled one with `--profile FILE`), alone under the exclusive lock.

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
reported; the shares below are cumulative and good to about 4 points, and are shares of the total own time, 939.6 s
(867.6 s of the hour's 952.7 s of wall time is 91.1 %).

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

**Reading.** The idle search is nine tenths of the run (superseded 2026-11-29: about two thirds; see Part 2, Where the
time goes now). It asks the router about 2,250 times per search (2,991,440 requests in the hour, some of them outside
the idle search). The continued search itself is about 6 % of the profile; what the router still spends is the cost of
each route: `graph.path_length`, an `fsum` of the arc lengths that must be returned to the last bit, is about 16 % of
the run unprofiled (38.6 s of the hour, Task 7's unprofiled measurement at its base `358b85f`, whose `src` differs from
this head's in docstrings only) and 22 % of the profile. The rest of the idle search is in code that goal 3 of the
design keeps unchanged: the travel executor's check of each candidate route (`_check_route`, about a fifth), the
controller's admissibility test of its first claim (`admissible`, `_gated`, `next_claim`, `blockers`, `resources`; about
a fifth of the profile for `admissible` alone). Together about 65 % of the idle search is outside the router. Dispatch
is 0.7 % and bay selection 0.0 %: the costs that design §1.2 measured in free flow are gone.

If every router call were free the 8 hours would still take about 1,480 s on strangelove (1,986 x (1 - 0.254), the first
hour's share applied to the 8 hours), 2.5 times the target. Observation of the Task 2b reviewer, a design question and
not part of this work: the 8 hours ask 24.6 million reusable requests from 394 origins, at most about 1.0 million
distinct (origin, destination) pairs, each asked about 24 times, and the `path_length` of each is recomputed at every
request. A kept cost per pair is a float, not a route, so P3 does not forbid it; this work did not try it (P10).
(Superseded 2026-11-29: E1 keeps it; see Part 2, What Assignment 2 changed.)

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
wall seconds per simulated second at the start of the run, about 52 hours for the 8 simulated hours if that rate held.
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
`route_search.py` and the two routers carry them; superseded 2026-11-29 for states by length, which take about 21 bytes
per node since E1: see Part 2, Memory): a state by length or by time takes 13 bytes per node once settled and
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

| Router | Case | `ad27ede` (two runs) | this head, first time (two runs) | this head, asked again (two runs) |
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

| Router | `ad27ede`, three runs | this head, three runs |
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
cost (a dispatch decision, a standard search in a small world) and small where it is not. (Superseded 2026-11-29: see
Part 2, The gain.)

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

**A finding on Linux, not fixed here (this task changes nothing under `benchmarks/` but a docstring).** (Superseded
2026-11-29: fixed in `8a5b400`; see Part 2, Tests.)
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
| 9 | `benchmarks/intralogistics.py`, `ad27ede`'s source against this head | on strangelove, alternating, three rounds (below) | 0.82 of the time (-18 %), ungated |
| 10 | Studio (`pnpm typecheck`, `test`, `build`, `test:browser`) | | **Not run**: the work changes nothing under `studio/`, and its tests read only `studio/` and the trace fixtures. |
| 11 | Lanes on Linux | the test files of this work on strangelove | see Tests: `test_large_fleet_benchmark.py` has one failing test there (superseded 2026-11-29: fixed in `8a5b400`; see Part 2, Tests). |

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
| 1 | 9.233 s (0.070) | 7.571 s (0.043) | 0.820 | 1.15 |
| 2 | 9.233 s (0.047) | 7.528 s (0.294) | 0.815 | 1.05 (1.12 after; the widest IQR of the three, which the load does not explain) |
| 3 | 9.277 s (0.111) | 7.596 s (0.107) | 0.819 | 3.92 (the 5- and 15-minute averages 6.54 and 8.02 were the tail of an earlier job; 1.36 after) |

(Rounds as `il-compare-r1.txt` to `r3.txt` give them, with the loads of `il-after-r1.log` to `r3.log`.) This is the
scaled-up advanced example (20 AGVs, 20 shifts, free flow): the head takes 0.82 of the time of `ad27ede`'s source. The
gain is that of the faster inner loop and the kept searches in a small world.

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
   (an `fsum` per request, about 16 % of the run unprofiled, 22 % of the profile); the travel executor's check of each
   candidate route; the controller's admissibility test and claims. Together about 65 % of the idle search is in code
   outside the router, which goal 3 keeps unchanged. If the router cost nothing the run would still take about 1,480 s
   here. A kept cost per (origin, destination) pair is a float and not a route, so P3 allows it; this work did not try
   it. (Superseded 2026-11-29: Assignment 2 kept it (E1) and ranked the idle search (E2); see Part 2, The target and
   Open for the maintainer.)
2. **The benchmark's load rule changed from the first design** (§11, P8 as amended): the stream is calibrated under
   reservation control, not in free flow. The amendment is the controller's and is not confirmed by the maintainer. The
   largest sustained rate (12) rests on seed 1; the default is 11, which is about 90 to 93 % of capacity.
3. **The memory of the default bound on large layouts.** 1,024 is a count: up to about 17 MB per 1,000 nodes for states
   by length or by time (44 MB at 2,562 nodes, 323 MB at most at 22,562, about 1.4 GB extrapolated and not measured at the
   layout's limit of 100,000 nodes) and about 42 MB per 1,000 arcs for turning states, and a key that moves at every request
   fills it (166 to 187 MB by `tracemalloc`, 283 to 387 MB resident for turning states, measured by the Task 5 review). The
   guide says to set `max_states` for a large layout. Whether the default should be a memory budget instead of a count
   is a change to decision P6, which is the maintainer's. (Superseded 2026-11-29 for states by length, about 21 bytes
   per node since E1; see Part 2, Memory.)
4. **The route-oracle tests' share of the suite's time**: 295 s on strangelove for `test_route_oracle.py`, about a fifth
   of the suite's time on bigboss, the largest addition of the work (Tests). The sample can be cut at the price of
   detections (the review of Task 1 showed that every smaller sample loses or thins one).
5. **The branch has never run on CI.** The push was refused in the controller's session, so no lane of
   `ci.yml` has run it. The PyPy lane took about 22 minutes at the baseline against a limit of 30; with this branch's tests the
   whole-branch review estimates 27.5 to 29.5 minutes. On bigboss (loaded) the lane's command took 23 minutes here for
   6,036 tests. The limit is being raised to 45 minutes in a separate commit: to be confirmed by the first CI run.
   (Superseded 2026-11-29: the limit is 45 minutes since `46bea20`; see Part 2, Open for the maintainer.)
6. **A test that fails on Linux** (Tests): `test_a_run_cut_by_its_budget_exits_one` fails on strangelove and passes on
   bigboss. It is a defect of `benchmarks/large_fleet.py` (the alarm is armed outside the `try`), found at the end of
   this task, not fixed here. (Superseded 2026-11-29: fixed in `8a5b400`; see Part 2, Tests.)
7. **The confirmation on the workstation.** P14 wants the 10-minute figure confirmed on the workstation itself, quiet,
   "before the acceptance record is written"; this record is written without it. The command and the fingerprint to
   expect are in "The target". (Superseded 2026-11-29: see Part 2, Open for the maintainer, item 1.)
8. **Smaller items.** `P13` asked for the number of sleeping waits; the benchmark records the waits open at once (22 over
   the target run, 47 at rates 13 and 14, 40 at rate 18), an upper bound. The unprofiled breakdown was made on the first hour
   only. The overhead gate was run on a loaded bigboss (Gates). The design's §5.1 table, §5.3 and the header's
   "Amended" line still say what the code no longer does (states "as long as the graph"; leg times kept in the state);
   the controller aligns them after this record. (Superseded 2026-11-29: aligned in `0b15965`.)

---

# Part 2: after Assignment 2 (2026-11-29)

Part 1 above describes the branch at `80310d5`, before the maintainer decided to go further at the stop that design
decision P10 required (design §12, "Assignment 2"). Two changes followed, each reviewed on its own: **E1** (Task 7) makes
a kept search by length remember the cost of each route it has answered, and **E2** (Task 8) makes the fleet's idle search
(`standard_target`) examine its candidates cheapest first and stop at the first that passes, with the same result. The
design's §12.2 was written on 2026-11-28 with two corrections of the release coordinator's wording, taken from the code
(ruling R-u: costs that do not order, and exceptions raised by user code), and amended once after a review, the review
of Task 8 (`0157834`: route validation also needs the view's graph to be the fleet's; the path of costs that do not
order described as built; calls and exceptions when user code raises; purity). This part repeats the acceptance of the
whole branch at the final head and measures the target again. Part 1 keeps its figures; the documents review of
2026-11-29 corrected some of its statements and marked those that Part 2 supersedes.

**Head of every measurement: `dfd4bfd`** (a `git archive` copy: `~/Developer/simulatte-perf/trees/dfd4bfd` on
strangelove, `/tmp/t9-dfd4bfd` on bigboss). The baseline of behaviour is `ad27ede` (`trees/ad27ede` on strangelove, a
`git archive` of the commit). The scripts are in `.superpowers/sdd/2026-11-27-route-search/scratch-task-9/` and, on
strangelove, `~/Developer/simulatte-perf/scratch/task-9/`; every log is in `~/Developer/simulatte-perf/out/task-9/`
(copied to `scratch-task-9/out/`). The timings are those of strangelove (AMD Ryzen 7 3800X, 16 threads, Ubuntu,
CPython 3.14.0), each run alone under the exclusive lock (`flock -x`) with `uptime` printed before and after in its log;
the long batches of random worlds ran under the shared lock, 8 processes at most, in chunks of 8 jobs. The gates ran on
bigboss, the maintainer's workstation (Apple M4 Pro, macOS, CPython 3.14.3), which another project was loading
(one-minute load averages from 34.8 to 63.8 in the samples saved with the gates). **The benchmark and the target were
not timed on the maintainer's workstation.**

## Summary of Part 2

All rows are of `dfd4bfd` against the baseline `ad27ede`; the timings are strangelove's unless a row says otherwise.

| Question | Answer | Section |
|---|---|---|
| Is every route still the same as before? | Yes. 29,400 runs of random worlds (seeds 9950000 to 9952999, the variants on 9950000 to 9950299) with every request of every router checked against the earlier search: 15,790,943 requests, 0 differences. | Same routes |
| Is every idle search the same as before? | Yes. 15,600 runs (seeds 9950000 to 9952999, the variants on 9950000 to 9950299) with every call of the idle search checked against a frozen copy of the earlier function: 696,380 searches, 0 differences (423,306 returned None, 0 took the path of costs that do not order with the built-in routers). | The same idle search |
| Are the runs the same? | Yes. 18,000 records of `ad27ede` and of this head are identical in every pair (3,000 worlds, seeds 9950000 to 9952999, six runs each, 20,274,672 events at the head); the safety monitor exits 0 on 18,000 runs (seeds 100000 to 100999, 2000000 to 2000999, 9950000 to 9950999). | Same runs; The safety monitor |
| Do the fingerprints equal the baseline's? | Yes, at 86 of 86 slices of the five runs of the baseline record (rate 11, `cross_every` 1, seed 1). | Fingerprints |
| Is the target met? | **Not measured on the workstation.** On strangelove the 8 simulated hours took 543.6 s and 541.8 s (9.06 and 9.03 minutes), under 600 s, with the fingerprint of every earlier 8-hour run. The target is 10 minutes on the workstation (bigboss), which was not timed; the one rough calibration that exists is quoted in The target and no figure for the workstation is derived from it. | The target |
| Where does the time go now? | In the first simulated hour, unprofiled, the idle search is 64.7 % of the run (it was 89.8 % at `80310d5`). Of the run, the router is 32.5 %, the check of each examined route 8.8 %, and the controller's reads for each examined candidate (`next_claim`, `resources`, `blockers`, `admissible`) 4.6, 3.7, 2.5 and 2.0 %; the idle search examines a mean of 309 candidates per search (median 1) of the 2,249 it asks the router about. | Where the time goes now |
| What is the memory cost of E1? | 8 bytes per node per kept search by length (about 21 bytes per node settled, 13 before; `tracemalloc` on bigboss, CPython 3.14.3): the 8-hour run's peak resident memory is 141 and 138 MB on strangelove (129 at `80310d5`); the default bound of 1,024 states by length holds about 65 MB at 2,562 nodes (39 MB before). | Memory |
| Do the gates pass? | On bigboss under load: suite 6,537 passed and 1 failed (`test_replay`, load-sensitive, passes alone on strangelove); lint, format, types and the docs build clean; CPython 3.11 run of `tests/intralogistics tests/layout` 4,193 passed; PyPy lane 6,406 passed (after a first run lost to a temporary-directory race); the overhead gate passes 12 of 12. On strangelove: suite 6,534 passed. CPython 3.12, 3.13 and 3.15 were not run, and CI has never run. | Gates |
| What is open? | The confirmation of the target on the workstation; the first CI run; seven decisions of the controller that await the maintainer's confirmation, among them the purity required of `priority_fn` and of custom views; the memory of the default bound and of turning states; the suite's time; the deferred minor findings; a route built for every candidate though 13.8 % are examined. | Open for the maintainer, at the head |

## What Assignment 2 changed

Design §12 is the text; in short.

- **E1 (Task 7).** A state of a search by length keeps, for each destination it has answered, the cost of that route
  (`graph.path_length` of the same path, the same float), so that a destination asked again is not summed again. One
  float per node per state: 8 bytes, a by-length state is about 21 bytes per node instead of 13. A state by time already
  had its cost from the search. The path is still built per request and a new `Route` is returned.
- **E2 (Task 8).** `standard_target` keeps its signature, its documented rule and its result. Pass 1 asks the router once
  per candidate, in node order, with the requests it always made; pass 2 examines the candidates with a route from the
  least key `(rank, cost, node id)` up and returns the first that passes the checks of its route. For one of the three
  built-in routers on the fleet's own graph a route is checked (`_check_route`) only when examined; any other router's
  route, and every route under a view that shows another graph, is checked in pass 1 as before. A cost that is NaN, or is
  not exactly a `float` or an `int`, sends the search to the order of the earlier loop (the path of costs that do not
  order).
- **The two corrections of §12.2's first wording** (from the code, by the controller, made when §12 was written; ruling
  R-u): a kept candidate whose cost is NaN or not exactly a `float` or an `int` sends the search to the order of the
  earlier loop, since the ranked pass would compare costs that loop never compares; and an exception raised by user code
  reached from the per-candidate checks (a `priority_fn`, a custom view or controller) is not raised "in the same
  situations": the earlier loop raised whenever any routed candidate reached it, the ranked search only if that
  candidate is examined before one that passes. A run in which no such callable raises is identical. The amendment after
  the review of Task 8 (`0157834`) described that path as built: not "today's single loop" (the router has been asked by
  then) but the same checks in node order with the keys compared among the candidates that pass.
- **Purity (from the review of Task 8).** User code that the per-candidate checks reach must be a pure function of the
  model's state: a `priority_fn` that draws from a random generator of its own gave a different run in 40 of 60 worlds
  in that review, with no exception anywhere (a different experiment from Task 9's 15 of 20, The same idle search). A
  function of the AGV alone is unaffected. `priority_fn` carries over from 0.17.0 (`CHANGELOG.md`, Migration), so a
  migrating user can have one that is not pure.

## Same routes (design §8.1)

`checked_worlds` (`tests/intralogistics/route_oracle.py`, as in Part 1) on the 3,000 fresh worlds, seeds 9950000 to
9952999, both controllers and the shortest, fastest and congestion-aware routers, and each imposed variant on the first
300 (9950000 to 9950299). Command per job, 50 seeds, 8 jobs at a time under the shared lock
(`scratch-task-9/batches9.sh`, `cw.py`):

```
python cw.py LO HI VARIANT ROUTERS      (LO, HI = 9950000..9953000 in steps of 50; VARIANT = - or one of the seven)
```

| Variant | Seeds | Routers | Runs | Checked requests | Differences |
|---|---|---|---|---|---|
| none | 9950000..9952999 | shortest, fastest, congestion | 18,000 | 9,479,453 | 0 |
| `astar` | 9950000..9950299 | shortest, fastest, congestion | 1,800 | 1,002,404 | 0 |
| `shared` | 9950000..9950299 | shortest, fastest, congestion | 1,800 | 1,004,731 | 0 |
| `turning` | 9950000..9950299 | shortest, fastest, congestion | 1,800 | 993,209 | 0 |
| `plain` | 9950000..9950299 | shortest, fastest, congestion | 1,800 | 1,006,688 | 0 |
| `weighted` | 9950000..9950299 | congestion | 600 | 294,996 | 0 |
| `wrapped_view` | 9950000..9950299 | shortest, fastest, congestion | 1,800 | 1,004,731 | 0 |
| `equal_origin` | 9950000..9950299 | shortest, fastest, congestion | 1,800 | 1,004,731 | 0 |

Total: 29,400 runs, 15,790,943 checked requests, 0 differences, 0 failures of the harness. The oracle compares nodes by
identity, cost to the last bit, `None` and the exception of a request that raises, for every request of every run, with
E1 and E2 in force. The cost is compared by its bits (`struct.pack("d", ...)`), not by its type: an `int` or a `bool`
cost equal to the float would pass (a deferred finding of the review of Task 1; the built-in routers answer with `float`
costs, and the whole-branch review of the Assignment 2 code compared the types with tools of its own). (Part 1's total
for the same checks at `80310d5` was 29,400 runs and 15,589,978 requests; the worlds differ.)

## The same idle search (design §12.3)

`checked_idle_worlds` (`tests/intralogistics/idle_search_oracle.py`) runs a random world with every call of the library's
standard search checked: the search under test and a frozen copy of the earlier function (`oracle_standard_target`) are
both called with the same arguments, and the wrapper fails on a different node (by identity), on one that raises when the
other does not, or on exceptions of different types. `scratch-task-9/cwidle.py`, `ReservationController`, the three routers
(one run per world and router), seeds 9950000 to 9952999; the variants of Task 1 and `checked_routes` (every router wrapped
in a router that is not a built-in type, so that its routes are checked in pass 1) on 9950000 to 9950299:

```
python cwidle.py LO HI VARIANT ROUTERS
```

| Variant | Seeds | Runs | Searches compared | Returned None | Costs that do not order | Raised | Monitor violations | Differences |
|---|---|---|---|---|---|---|---|---|
| none | 9950000..9952999 | 9,000 | 384,914 | 231,200 | 0 | 0 | 0 | 0 |
| `astar` | 9950000..9950299 | 900 | 42,957 | 26,665 | 0 | 0 | 0 | 0 |
| `shared` | 9950000..9950299 | 900 | 42,809 | 26,551 | 0 | 0 | 0 | 0 |
| `turning` | 9950000..9950299 | 900 | 41,783 | 25,820 | 0 | 0 | 0 | 0 |
| `plain` | 9950000..9950299 | 900 | 43,199 | 26,097 | 0 | 0 | 0 | 0 |
| `weighted` (congestion only) | 9950000..9950299 | 300 | 12,291 | 7,320 | 0 | 0 | 0 | 0 |
| `wrapped_view` | 9950000..9950299 | 900 | 42,809 | 26,551 | 0 | 0 | 0 | 0 |
| `equal_origin` | 9950000..9950299 | 900 | 42,809 | 26,551 | 0 | 0 | 0 | 0 |
| `checked_routes` | 9950000..9950299 | 900 | 42,809 | 26,551 | 0 | 0 | 0 | 0 |
| total | | 15,600 | 696,380 | 423,306 | 0 | 0 | 0 | 0 |

By purpose over the 9,000 runs without a variant: `step_aside` 214,597, `make_way` 128,931, `clear_node` 41,386 (the
roomy fallback of make-way is a second call with `purpose="make_way"`, so it is counted there); 362 runs made no search.
A search "raised" is one where both functions raised the same type: none did. No search took the path of costs that do not
order, because the built-in routers answer with `float` costs; that path is covered where costs are made unordered from
outside, below.

**Costs that do not order, in random worlds** (`scratch-task-9/idle_claims.py`, run from the worktree at the head, output
`idle_claims.out`; seeds 9939000 to 9939019): `ShortestDistanceRouter.route` patched to answer with `numpy.float64`
costs, with a subclass of `float`, or with NaN for the candidates whose id has an odd character sum (idle purposes only,
because a dispatch decision refuses a NaN cost with a `ValueError`): 20 runs each, 873 to 887 searches each, 0
differences from the earlier function, 817, 817 and 762 of the searches on the unordered path.

**The suite's tests for the two cases the plan names** (`pytest --no-cov -v`, bigboss, load not recorded):
`tests/intralogistics/test_idle_search_oracle.py::TestRouters::test_an_invalid_route_of_a_custom_router_raises_as_today_wherever_it_ranks`
(three cases: the invalid route on the cheapest candidate, on the winner and on one after it; both loops raise the same
`ValueError`) and the eleven test cases of `::TestUserCallables`, which count the calls of a `priority_fn` and of a custom view
(`test_priority_fn_is_called_for_fewer_candidates_never_for_a_new_one`, `test_a_custom_view_is_read_for_fewer_candidates_never_for_a_new_one`,
`test_in_random_worlds_priority_fn_and_the_view_are_called_for_fewer_candidates`,
`test_a_priority_fn_of_the_agv_alone_gives_todays_run_with_fewer_calls`), and a `priority_fn` or a view that raises:
`14 passed in 3.29s` for the three cases and the eleven (`out/tests-named-bigboss.txt`).
The 142 tests of the file together: `142 passed in 59.53s` on strangelove (Gates).

**What the guide says about the idle search, each one run** (`scratch-task-9/idle_claims.py`, `idle_claims.out`):

| Claim | Result |
|---|---|
| the router is asked once per candidate, in node order, with the same requests | the sequence of all router requests of a run (agv, origin, destination, load, purpose, avoid) and the run's record equal under the ranked search and under the earlier function in 120 of 120 runs (seeds 9939000 to 9939039, three routers) |
| a built-in router's route is checked only when examined | on a scene with three routed candidates, `_check_route` ran for the two examined (P, then Q, which was returned) |
| a custom router's invalid route raises as before | `ValueError` with the same message from both functions, for the invalid route on each of the three candidates |
| a `priority_fn` of the AGV alone | the run's record equal under both functions in 20 of 20 worlds that have a `priority_fn`; calls 5,753 against 10,175 (seeds from 9939100) |
| a `priority_fn` that draws from a generator of its own | a different run in 15 of the same 20 worlds |

**The reviewers' own comparisons of the Assignment 2 code** (each reviewer wrote its own tools and used seeds of its own; the
figures are the reviewers', taken from the controller's ledger and the whole-branch review's message to this task, not
repeated here):

| Review | Seeds | What was compared | Result |
|---|---|---|---|
| Task 7 (E1) | 9941000..9941999 | 12,000,000 repeated requests through long-lived routers against the baseline's module (2,722,564 by-length answers read their cost from the state); 10,400 runs of checked worlds (5,253,792 requests); 1,200 paired records `358b85f` against `bf45f57`; 31.7 million re-checks that an answered destination's path and cost never change; 734,834 penalised requests never touched a kept cost | 0 differences; 14 mutants, none survives the task's tests |
| Task 8 (E2) | 9942000..9942999 | 134,710 searches on 1,000 random worlds (winner not first in key order in 9,777), 161,234 on 500 stress worlds, 85,815 on Task 1's variants, 12,440 each with coarse and NaN costs through a custom router (9,106 on the path of costs that do not order); 5,400 paired records; text logs, JSON logs and full traces | 0 differences; two Important findings: thin mutants, fixed; purity, documented (ruling R-x) and open for the maintainer |
| Whole branch, Assignment 2 code | 9943000..9943659, fuzz seeds 9943900..9943921 | E1 and E2 together against `ad27ede`: 3,000 paired records; 4,536 runs with both oracles active, 180,768 idle searches and 10,352,964 route checks; three benchmark rows reproduced (default 600 s `bfedb59d` 42,253 events; fastest 360 s `69a86fec` 20,480; free 3,600 s `4d677a42` 79,125) | 3,000 of 3,000 identical, 0 differences; verdict ready, no Critical or Important finding (minor findings deferred: Open for the maintainer, item 6) |

## Same runs (design §8.2)

The baseline `ad27ede` (`trees/ad27ede`, a `git archive` of the commit) and this head ran the same random worlds, seeds
9950000 to 9952999, each under both controllers and the three routers, and each run was reduced to one record: a SHA-256
over its event stream (every event's type and fields), its initial and final entity states, its end time, whether the
queue was empty, its monitor violations and its fingerprint. The runner is `scratch-task-9/pair.py` (Task 6's, unchanged);
the baseline side imports `simulatte` from `ad27ede`'s `src`, the worlds come from this head's `tests/`
(`random_worlds.py` is unchanged since `ad27ede`). 60 jobs of 50 seeds per side, shared lock, 8 processes.

Result (`scratch-task-9/summarize9.py`): 3,000 worlds, 18,000 records of the head and 18,000 of the baseline, **0 pairs
that differ**, 0 runs that raised on either side, 0 monitor violations, no record that carries a memory address; the head's
records hold 20,274,672 events. No pinned fingerprint, fixture or digest moved: the suite passed with the pins unchanged
(Gates).

## The safety monitor (design §8.3)

`benchmarks/layout_safety.py --worlds 1000 --first <F> --jobs 8` at the head, shared lock
(`.venv/bin/python benchmarks/layout_safety.py ...` from the tree root):

| Seeds | Worlds | Runs | Events | Raised | Not returned | Queue not empty | Violations | Exit | Wall s |
|---|---|---|---|---|---|---|---|---|---|
| 100000..100999 | 1,000 | 6,000 | 6,570,403 | 0 | 0 | 0 | 0 | 0 | 361 |
| 2000000..2000999 | 1,000 | 6,000 | 6,720,267 | 0 | 0 | 0 | 0 | 0 | 366 |
| 9950000..9950999 | 1,000 | 6,000 | 6,825,114 | 0 | 0 | 0 | 0 | 0 | 366 |
| total | 3,000 | 18,000 | 20,115,784 | 0 | 0 | 0 | 0 | | 1,093 |

The first two ranges give the event counts the layout branch recorded (6,570,403 and 6,720,267), as in Part 1.

## Fingerprints (design §8.2, the benchmark's rows)

The five commands of `WS/task-2-baseline-record.md` (rate 11, `cross_every` 1, seed 1) at the head, each alone under the
exclusive lock, from the tree root as `.venv/bin/python -u benchmarks/large_fleet.py <arguments>`. The baseline's
reservation rows were cut by its budget of 900 s at the last completed slice (its logs, `out/task-2b/step8-*.log`, are
those of the final baseline record); Task 6's column is Part 1's table.

| controller | router | arguments | span | baseline wall s | Task 6 (`80310d5`) wall s | this head wall s | load before / after (head) | events | slices equal | fingerprint |
|---|---|---|---|---|---|---|---|---|---|---|
| reservation | default | `--router default --until 600 --slice 30 --digest` | 600 s | 863.2 | 27.5 | 8.95 | 1.08 / 1.06 | 42,253 | 20 of 20 | `bfedb59dca53f4570902cd9afee9caa411691e9bfef06588a001fd843faf5801` |
| reservation | astar | `--router astar --until 1080 --slice 30 --digest` | 1,080 s | 875.5 | 665.3 | 623.6 | 0.98 / 1.00 | 76,623 | 36 of 36 | `796053f3dbab3d3f5f7b6ff4ab14ca48148e93b695793109e93e667a25b5be6c` |
| reservation | fastest | `--router fastest --until 360 --slice 30 --digest` | 360 s | 896.0 | 12.2 | 4.42 | 0.92 / 0.93 | 20,480 | 12 of 12 | `69a86fecfa905f7f9bee7bc047baebdb15f118a3eeb0e4976308cbac4b0f773d` |
| reservation | congestion | `--router congestion --until 180 --slice 30 --digest` | 180 s | 767.8 | 718.9 | 717.2 | 0.94 / 1.03 | 6,700 | 6 of 6 | `2b26c9542def56ea1b4af988744e70b4e098fb8735680104cbc33d063badc102` |
| free | default | `--controller free --until 3600 --slice 300 --digest` | 3,600 s | 363.3 | 5.5 | 3.92 | 1.03 / 1.03 | 79,125 | 12 of 12 | `4d677a4202c0077fd9468e15d04fa32d1e6f150b746cf2ad6e584ea16c2257ae` |

Events and fingerprint equal the baseline's at every slice of the five runs (86 of 86), compared with
`scratch-task-9/compare_slices.py`; every run ended on its own with exit status 0. The slice of the default row at 600 s
runs in 8.95 s here against 863 s at the baseline (96 times) and 27.5 s at `80310d5`. The astar and congestion rows,
which keep nothing, are unchanged within the noise of the machine (0.94 and 1.00 of Task 6's wall time).

## The target (design §8.4)

The run (`benchmarks/large_fleet.py` at its defaults: 50 x 50, 100 AGVs, rate 11, `cross_every` 1, seed 1; reservation
control, the default router), from the tree root, alone under the exclusive lock on strangelove, twice, the second
started 77 minutes after the first ended (the first ran 02:54 to 03:03, the second 04:20 to 04:29 by the machine's clock,
with the other runs of Step 5 between them):

```
.venv/bin/python -u benchmarks/large_fleet.py --until 28800 --slice 3600 --digest
```

| Run | Wall time | Load before / after | Peak resident memory | Fingerprint |
|---|---|---|---|---|
| first (`out/task-9/step5a1-8h.log`) | **543.56 s (9.06 minutes)** | 0.89 / 1.17 | 141 MB | `cf6f8d6e63bb50d0b3bc1d696e9c5b289ba9e0c7a5f68a1c8598793c80458324` |
| second (`step5a2-8h.log`) | **541.83 s (9.03 minutes)** | 0.97 / 1.38 | 138 MB | `cf6f8d6e63bb50d0b3bc1d696e9c5b289ba9e0c7a5f68a1c8598793c80458324` |

Full printed summary of the first run:

```
args: --until 28800 --slice 3600 --digest
python 3.14.0  load 0.89
world: 2562 nodes, 4962 arcs, 100 AGVs; built in 2.0 s
   sim_s   wall_s     events   subm   done  pend  waits stuck  dlk    mw maxopen strand  util  rss_mb
    3600     67.8     291814   1061   1002     0   2938     4   26   230      17      0  0.67     134  327c750d...
    7200    133.0     612529   2161   2096     0   6333     8   45   387      18      0  0.71     135  a24c50c4...
   10800    202.7     923782   3217   3176     0   9893     8   58   604      22      0  0.72     136  f947ee80...
   14400    266.4    1213675   4297   4235     0  12974     9   69   888      22      0  0.70     138  9c4f0d7f...
   18000    338.5    1544280   5422   5359     0  16934    13   92  1048      22      0  0.72     139  a854c328...
   21600    407.5    1872623   6523   6474     0  20518    16  105  1213      22      0  0.73     139  10cbf6a3...
   25200    474.1    2176676   7620   7568     0  23632    18  126  1463      22      0  0.72     140  f88da5d8...
   28800    543.6    2515080   8765   8718     0  27184    18  154  1585      22      0  0.73     141  cf6f8d6e...

completed: yes
simulated time reached: 28800.0 s of 28800 s
wall time: 543.56 s (0.0189 wall s per simulated s)
events processed: 2515080
orders: submitted 8765, completed 8718, pending queue 0, largest pending queue at the end of a slice 0
traffic: waits 27184, stuck waits 18, deadlocks 154 (0.321 per simulated minute), make-way moves 1585
unresolved deadlocks: reported 0, standing at the end 0; largest number of waits open at once 22
AGVs stranded: 0
fleet utilization: 0.730
peak resident memory: 141 MB
fingerprint: cf6f8d6e63bb50d0b3bc1d696e9c5b289ba9e0c7a5f68a1c8598793c80458324
```

The second run printed the same table (wall seconds 67.3, 132.1, 201.6, 265.0, 337.1, 405.9, 472.6, 541.8; the same
events, orders and slice fingerprints, peak resident memory 132 to 138 MB) and the same summary. The two runs agree to
0.3 %. The wall time per simulated hour, from the slice lines, is 67.8, 65.2, 69.7, 63.7, 72.1, 69.0, 66.6 and 69.5 s in
the first run and 67.3, 64.8, 69.5, 63.4, 72.1, 68.8, 66.7 and 69.2 s in the second: about 68 s on average, between 63.4
and 72.1 s in any hour, with no trend, so the cost does not grow with the length of the run.

**The 8 simulated hours took 9.06 minutes on strangelove, under the 10 minutes of the target, with the fingerprint of every
earlier 8-hour run (`cf6f8d6e...`, Part 1; Task 2b's run, Task 7's and Task 8's).** The target is 10 minutes on one core
of the maintainer's workstation. That was not measured and this record does not say it is met there. The only calibration
between the two machines is from the release coordinator's assignment, measured before this work on an earlier scratch
world with bigboss under load: a free-flow hour took 468 s on strangelove and 268 s on bigboss (strangelove was the
slower). No log of it is in this work's evidence. It is a free-flow hour of another world on a machine that was loaded,
and no figure for the workstation is derived from it here.

*Before and after* (the 8 hours of the same run on the same machine, each alone under the exclusive lock):

| Head | What it holds | Wall s | Load before / after | Source |
|---|---|---|---|---|
| `80310d5` | the first acceptance (Part 1) | 1,986.4 | 0.96 / 1.04 | Part 1, `out/task-6/step4a-8h.log` |
| `bf45f57` | E1 alone (Task 7, on the fix wave's base `358b85f`) | 1,689.1 | 1.10 / 1.05 | `WS/task-7-report.md`, `out/task-7/eight-hours-head.log` |
| `1a5bfc0` | E2 alone (Task 8, first version, on `358b85f`) | 826.5 | 1.29 / 1.14 | `WS/task-8-report.md`, `out/task-8/eight-hours-head.log` |
| `dfd4bfd` | E1 and E2 together, with the fixes of both reviews | 543.6 and 541.8 | 0.89 / 1.17 and 0.97 / 1.38 | this record |

The last row is 3.7 times shorter than the first, and the 1,986 s of Part 1 became 544 s. The first three rows are the
figures of the earlier reports, quoted from them. Nobody had measured the two changes together before this.

**Validity of the world over the whole run** (the counts of the plan's Task 2 Step 3, from the summary above): orders complete in
every slice (1,002 done after the first hour, 8,718 at the end, 47 still in the system) and the pending queue is 0 at the
end of every slice; no AGV is stranded; 154 deadlocks, 0.321 per simulated minute, none unresolved, none standing at the
end; the largest number of waits open at once is 22 (the benchmark records the waits open at once, an upper bound of the
sleeping waits P13 asked for; the stuck-wait code costs about 12 ms per entry at 160 sleeping waits). Peak resident memory
141 MB and 138 MB (see Memory).

**To be confirmed on the workstation.** From the repository root, on the maintainer's workstation, quiet, one process:

```
uv run --all-extras python benchmarks/large_fleet.py --until 28800 --slice 3600 --digest
```

It prints the fingerprint `cf6f8d6e63bb50d0b3bc1d696e9c5b289ba9e0c7a5f68a1c8598793c80458324` and 2,515,080 events if the
run is the same; the wall time to compare with 600 s is the line `wall time:`. The fingerprint and the event count hold
for that span and slice only: another `--until` gives another fingerprint, and another `--slice` another event count
(the runner counts two events per slice; 42,253 events at `--until 600 --slice 30` against 42,215 at `--slice 3600`).

## Where the time goes now (design §8.4, §12)

Two measurements of the first simulated hour at the head (the target's command with `--until 3600 --slice 3600` and
without `--digest`; the profiled one with `--profile FILE`), each alone under the exclusive lock.

*Unprofiled, with `time.perf_counter` wrappers on the functions below* (`scratch-task-9/breakdown8.py`, Task 8's script,
itself the Task 2b review's wrapper script with a count of the `_check_route` calls made inside each search): 66.77 s for
the hour by the runner's clock, 68.8 s including the construction of the world (load 1.13 before, 1.04 after).
`standard_target`'s two passes are not functions of their own except the closure `passes`, which is pass 2's check of one
candidate; it cannot be wrapped from outside, so its parts are the wrapped functions it calls (`_check_route`, `next_claim`,
`resources`, `blockers`, `admissible`).

| part | calls | seconds | share of `standard_target` | share of the run |
|---|---|---|---|---|
| `standard_target` (the idle search) | 1,297 | 44.5 | 100 % | 64.7 % |
| `router.route` | 2,991,440 | 22.3 | 50.2 % | 32.5 % |
| `_check_route` (travel executor) | 404,565 | 6.0 | 13.6 % | 8.8 % |
| `controller.next_claim` | 490,667 | 3.1 | 7.0 % | 4.6 % |
| `view.resources` | 772,290 | 2.5 | 5.6 % | 3.7 % |
| `view.blockers` | 396,293 | 1.7 | 3.9 % | 2.5 % |
| `view.admissible` | 401,124 | 1.4 | 3.1 % | 2.0 % |

(At `80310d5`, Part 1: `standard_target` 89.8 % of an hour of 243.1 s; `router.route` 25.4 % for 2,991,440 calls;
`_check_route` 17.6 % for 2,920,455 calls; `admissible` 21.3 %.) The wrappers' calls include requests made outside the
idle search, and some of the functions call each other.

**How many candidates the ranked pass examines per search.** The count is `_check_route` calls made inside a search, which
at the head with the default router (a built-in router on the fleet's own graph) is one per examined candidate: 1,297
searches, 401,248 routes examined, **mean 309.37 per search, median 1, largest 2,393** (the profile's count of calls of
`passes` is the same, 401,248). The router is asked 2,917,138 times by the idle searches in the hour (about 2,249 per
search, every candidate that passes the filters that need no route) and the search examines 13.8 % of them. At the
`80310d5` head every routed candidate was examined (2,920,455 checks).

*Profiled* (`--profile`, cProfile): 253.2 s for the same hour (3.8 times the unprofiled 66.8 s; load 0.95 before and 1.11
after); same counts (1,061 submitted, 1,002 completed, 291,814 events, 26 deadlocks). A profile weighs calls of tiny
functions heavily, so own times are not reported; the shares are cumulative and good to a few points (`scratch-task-9/prof9.py`,
`prof2.py`; output `out/step5f-prof.txt`, `step5f-prof2.txt`). Total own time 247.5 s.

| part | calls | cumulative s | share of the profile |
|---|---|---|---|
| `standard_target` | 1,297 | 172.6 | 69.7 % |
|    of which `router.route` (from `standard_target`) | 2,917,138 | 82.0 | 33.1 % |
|    of which pass 2's closure `passes` | 401,248 | 52.4 | 21.2 % |
|    of which `sum`, `holders`, `branch_root`, `capacity`, `pending` (pass 1's filters) | | 4.2, 3.9, 3.3, 3.1, 2.6 | about 7 % |
| `router.route`, all callers | 2,991,440 | 89.1 | 36.0 % |
|    of which `continued` (the kept search, with building the path) | 2,991,317 | 68.4 | 27.6 % |
|       of which `reach` (the by-length state's answer, with the two lines below) | 2,991,317 | 54.9 | 22.2 % |
|    of which `_path` (building the route's nodes) | 2,991,317 | 31.1 | 12.6 % |
|    of which `graph.path_length` (an `fsum`, once per destination answered for the first time) | 282,835 | 18.1 | 7.3 % |
|    of which `reusable` | 2,991,440 | 6.4 | 2.6 % |
| travel executor `_check_route` | 404,727 | 27.8 | 11.2 % |
| `view.admissible` (controller) | 401,124 | 4.9 | 2.0 % |
| `next_claim` | 401,057 from `passes` (and 89,543 from `_claim_ahead`) | 7.5 from `passes` | 3.0 % |
| `view.blockers` (from `passes`) | 396,293 | 6.0 | 2.4 % |
| `NearestIdleStrategy.select` (dispatch) | 1,061 | 2.7 | 1.1 % |
| `best_bay` | 2,107 | 0.2 | 0.1 % |
| controller `release` | 92,751 | 18.9 | 7.7 % |

**Reading.** The idle search is now about two thirds of the run, not nine tenths: 172.6 s of the hour's 253.2 s of wall
time in the profile (68.2 %; the table's 69.7 % is a share of the 247.5 s of total own time), against 867.6 s of 952.7 s
(91.1 %; 92.3 % of the total own time) in Part 1. It is made of the router (about 33 points of the profile, nearly half
of the search), pass 2's checks (21 points, of which `_check_route` and the controller's reads) and pass 1's filters
(about 7 points). In the router, `path_length` fell from 22.0 % of the profile (Part 1) to 7.3 %: it runs once per
destination answered for the first time (282,835 times against 2,991,317 requests). What the router still spends is
building each route's nodes (`_path`, 12.6 % of the profile): a route is built for each of the 2.9 million candidates in
pass 1 although the search examines 13.8 % of them, and, of `reach`, what is left once `_path` and `path_length` are
taken out (continuing the Dijkstra and reading the state, 5.7 s, 2.3 %). Not an item of this work: a route built only
when examined would save most of `_path`, but `Router.route` returns a `Route` and every caller of it is unchanged
(design §1.3 and §5.6); it is noted in Open for the maintainer.

*Where the 8 hours go* (the first hour's shares applied to the 8 hours; the hours after the first were not measured
apart). 543.6 s for 8 hours is 68 s per simulated hour; the idle search is 65 % of an hour (44.5 s of 68.8 s), so about
350 s of the run, and everything else (events, the controller's grants and releases, the travel
executor, dispatch) about 190 s. If every router call were free the run would still take about 370 s (543.6 x
(1 - 0.325)).

## The other routers, free flow and the saturated run

Each alone under the exclusive lock on strangelove, from the tree root as `.venv/bin/python -u benchmarks/large_fleet.py
<arguments>`, the world of the defaults.

| Run | Arguments | Result | Wall s | Load before / after |
|---|---|---|---|---|
| free flow, 8 h, default router | `--controller free --until 28800 --slice 3600 --digest` | completed; 8,765 submitted, 8,725 completed, pending 0 at every slice; no wait; utilisation 0.433; 658,565 events; 123 MB; fingerprint `c85c1192...` | 30.6 (0.0011 per simulated second) | 0.94 / 0.97 |
| reservation, `fastest`, 8 h | `--router fastest --until 28800 --slice 3600 --budget 1800` | completed within the budget; the same 2,515,080 events, orders (8,765 submitted, 8,718 completed), deadlocks (154) and waits (27,184) as the default router's run; 131 MB | 609.7 (0.0212 per simulated second) | 1.02 / 1.03 |
| reservation, `congestion`, 8 h | `--router congestion --until 28800 --slice 3600 --budget 1800` | **cut by the budget** at simulated 277.5 s of 28,800 (alarm inside the first slice, exit status 1); 14,115 events, 83 orders submitted, 38 completed; 123 MB | 1,800.0 (6.49 per simulated second) | 0.95 / 1.05 |
| reservation, default, rate 18 (saturated), 8 h | `--rate 18 --until 28800 --slice 3600` | completed; 14,417 submitted, 9,566 completed, 4,754 pending at the end (at the end of each hour 522, 1,100, 1,691, 2,263, 2,917, 3,544, 4,174, 4,754); 733 deadlocks (1.527 per simulated minute), 59,576 waits, 9 make-way moves, none unresolved, no AGV stranded; utilisation 0.964; largest waits open at once 40; 2,988,603 events; 135 MB | 405.2 (0.0141 per simulated second) | 0.89 / 1.23 |

Against Part 1: the fastest router's 8 hours took 1,782.6 s and take 609.7 s (2.9 times less); free flow 43.6 s and 30.6 s;
the saturated run 411.8 s and 405.2 s (it does not run the idle search, as Part 1 says); the congestion-aware router with
a penalty is unchanged (6.49 wall seconds per simulated second at the start, about 52 hours for 8 simulated hours if that
rate held, which is why it carries a budget). Its design (P5) is that a request with a penalty is searched as before.

## Memory

**The target run.** Peak resident memory of the 8-hour run at the default bound: 141 MB and 138 MB (the first slice 134
and 132 MB); 129 MB at `80310d5`, 123 MB for the free-flow run (which keeps no state), 130 MB for Task 8's run before E1. The
8 hours ask from 394 distinct origins that can be continued (Task 2b's count; the default bound of 1,024 is not reached):
each kept search by length has 8 more bytes per node now, 394 x 2,562 x 8 B is about 8 MB, which is the order of the 9 to
12 MB the peak grew by; this is arithmetic, not a separate measurement. The fastest router's run: 131 MB.

**The size of a state** (`WS/memory-figures.md`, Task 7's measurement with `tracemalloc` on bigboss, CPython 3.14.3,
lattices of 2,562, 10,062 and 22,562 nodes; other interpreters differ): a state by length takes 21 bytes per node (a cost,
a predecessor, a popped flag and the cost of each answered route: 8 + 4 + 1 + 8), 21.1 to 22.2 settled and 22.0 to 24.7 at
most at any point of a search; by time without a turning model 13 bytes per node (13.1 to 13.8 settled, up to 16.5);
turning states about 32 bytes per directed arc (32.0 to 32.3, up to 40.5). At 2,562 nodes that is 54.4 kB fresh, 56.8 kB
settled and 63.3 kB at most per state by length (33.8, 36.2 and 42.7 kB before E1), 35.3 kB settled by time and 162 kB
settled with a turning model. The graph's index and the numbered arcs are shared by the states of a graph and unchanged
(0.69, 2.77 and 6.88 MB; 1.05, 4.22 and 9.50 MB).

**What the default bound holds, as the whole-branch review of the Assignment 2 code read it from the docstrings' per-node
figures** (its reading, not measured in this task): 1,024 states by length hold about 55 to 65 MB at 2,562 nodes (39 MB
before E1), 219 to 232 MB at 10,062 and 488 to 509 MB at 22,562, and about 2.2 to 2.5 GB extrapolated at the layout's
limit of 100,000 nodes. The bound is per router object (one default router per fleet) and per process, and is reached
only once a router has been asked from 1,024 distinct origins. A `FastestRouter` with the default `TrapezoidalProfile`
fills the bound with single-use states (the key holds the battery-scaled `v_max`): about 44 MB at 2,562 nodes, 210 MB with a
turning model. The only control is `max_states`.

## The gain

All on strangelove, each run alone under the exclusive lock, the baseline `ad27ede` against this head, alternating; the
loads in the logs are the one-minute averages at the start of each run (0.14 to 1.21: nothing else ran).

**The benchmark's spans** (Fingerprints): the first 600 simulated seconds under reservation control 863.2 s at the
baseline and 8.95 s at this head (96 times), the first 360 s with the fastest router 896.0 and 4.42 s (203 times), free
flow for an hour 363.3 and 3.92 s (93 times); with A* (never kept) 875.5 and 623.6 s (0.71), with the congestion-aware
router 767.8 and 717.2 s (0.93). The baseline cannot run the 8 hours in a practical time, so there is no 8-hour baseline
figure; against Part 1 the whole run went from 1,986.4 s to 543.6 s.

**One standard search and one dispatch decision** on the 946-node world with 10 idle AGVs and 2 output bays
(`scratch-task-9/search_cost.py`, run from the tree root, 7 repetitions per run, medians, two runs per side alternated
base, head, head, base; the baseline side is the baseline tree of Task 2b, `ad27ede`'s `src` with the final benchmark
file; each repetition builds a fresh world, so a router with no state; "asked again" repeats the call right after the first
from the same origins). The figures are the mean of the two runs' medians:

| Router | Case | `ad27ede` | this head, first time | this head, asked again |
|---|---|---|---|---|
| default | standard search | 713 ms | 14.2 ms | 5.6 ms |
| default | dispatch decision | 22.4 ms | 3.92 ms | 0.10 ms |
| default, wrapped view | dispatch decision | 22.3 ms | 16.7 ms | 16.6 ms |
| fastest | standard search | 1,367 ms | 12.4 ms | 9.1 ms |
| fastest | dispatch decision | 43.7 ms | 5.21 ms | 0.17 ms |
| fastest, wrapped view | dispatch decision | 49.0 ms | 50.3 ms | 50.3 ms |
| congestion | standard search | 4,893 ms | 4,491 ms | 4,487 ms |
| congestion | dispatch decision | 164.5 ms | 145.9 ms | 145.6 ms |
| congestion, wrapped view | dispatch decision | 166.7 ms | 167.3 ms | 167.3 ms |

(Load before each run 0.14 to 1.21; logs `out/timed/cost2-*.log`.) Against Part 1 (`80310d5`): the default router's
standard search takes 14.2 ms where it took 40.2 ms (the ranked search stops at the first candidate that passes) and the
fastest router's 12.4 where it took 39.5; the dispatch decisions are unchanged within the noise (the first-call decision
3.9 and 5.2 ms; asked again 0.10 and 0.17 ms against 0.26 and 0.17: the default router's drop is the cost of a repeated
destination no longer being summed again, E1, which this run does not separate from the rest). The
congestion-aware router with a penalty and a wrapped view (not kept) gain nothing from either change.

**A fixed set of 2,450 route requests** between 50 random nodes of a 2,500-node lattice, free-flow view, one router object
for the set (`scratch-task-9/route_requests.py`, seed 9939001; three runs per side, alternated; the answer digests are equal
on both sides in every run). The baseline side is `trees/ad27ede`, a `git archive` of the commit (the same `src` as the
baseline tree of Task 2b).

| Router | `ad27ede`, three runs | this head, three runs | Part 1 (head at `80310d5`) |
|---|---|---|---|
| shortest, Dijkstra | 7.97, 8.16, 8.18 s | 0.132, 0.131, 0.128 s | 0.126, 0.124, 0.124 s |
| shortest, A* | 2.77, 2.84, 2.84 s | 1.893, 1.896, 1.841 s | 1.68, 1.67, 1.66 s |
| fastest, profile with limits | 20.71, 21.02, 20.87 s | 0.186, 0.183, 0.179 s | 0.183, 0.180, 0.181 s |
| fastest, turning model | 86.28, 85.55, 85.87 s | 1.688, 1.678, 1.661 s | 1.70, 1.67, 1.66 s |
| congestion-aware (a penalty) | 31.08, 31.05, 31.04 s | 27.10, 27.05, 27.21 s | 25.3, 25.1, 25.1 s |

(Load before each run 0.8 to 1.1. The seed of the graph differs from Part 1's, so the baseline column is not comparable with Part 1's baseline column.)

**`benchmarks/intralogistics.py`**, baseline `ad27ede`'s source against this head, three rounds, alternating (before
first in rounds 1 and 3, after first in round 2), each alone under the exclusive lock, from `benchmarks/` of the head's tree:
`PYTHONPATH=<ad27ede src> .venv/bin/python intralogistics.py --mode none --warmup 1 --repeat 5 --processes 3 --no-memory`
for "before" (`simulatte.__file__` printed from the baseline copy), the same without `PYTHONPATH` for "after";
`compare.py --report-only`:

| Round | Before median (IQR) | After median (IQR) | Ratio | Load before the after run (1 min) |
|---|---|---|---|---|
| 1 | 9.160 s (0.066) | 7.334 s (0.043) | 0.801 | 0.94 |
| 2 | 9.144 s (0.161) | 7.333 s (0.103) | 0.802 | 0.95 |
| 3 | 9.252 s (0.074) | 7.382 s (0.115) | 0.798 | 0.97 |

This is the scaled-up advanced example (20 AGVs, 20 shifts, free flow): the head takes 0.80 of the time of the baseline
(Part 1: 0.82). Ungated.

## Tests

What the branch added to the suite, on strangelove, each file alone under the exclusive lock
(`.venv/bin/python -m pytest tests/intralogistics/<file> --no-cov -q -p no:cacheprovider --durations=5`, load 0.97 to
1.5 before):

| File | Tests | Wall time |
|---|---|---|
| `test_route_oracle.py` (the oracle of Task 1 and its sweeps) | 111 | 291.99 s (4 min 52 s) |
| `test_route_search.py` (the continued searches, Tasks 4, 5 and 7) | 866 | 151.01 s |
| `test_idle_search_oracle.py` (the oracle of Task 8) | 142 | 59.53 s |
| `test_large_fleet_benchmark.py` (the benchmark's own tests) | 33 | 40.61 s |
| together | 1,152 | 543.1 s (9.05 min) |

The whole-branch review's rough figures on the same machine (one process, load 4 to 9): 312.8, 157.9, 61.7 and 42.3 s,
about 9.6 minutes; the figures above, taken alone, are the ones this record stands on. The suite grew from 5,334 tests at
`d0a3205` and 6,168 at `80310d5` to 6,538 (6,537 passed and 1 failed under load, below). The oracle file is still the
largest addition. `test_large_fleet_benchmark.py` passes on Linux now: `test_a_run_cut_by_its_budget_exits_one`, which
failed 6 of 6 on strangelove at `80310d5`, was fixed in `8a5b400` (the alarm is armed inside the `try`); 33 of 33 here, and
in the full suite on strangelove.

## Gates (design §8.6)

CI has never run on this branch. The gates below are the lanes of `ci.yml` that this work could run locally, not all of
them: the CPython 3.11 run is `tests/intralogistics tests/layout --no-cov` (CI's lane runs the whole suite with
coverage), and the CPython 3.12, 3.13 and 3.15 lanes and `uv lock --check` were not run. Everything below ran from `git
archive dfd4bfd` copies, one gate after another, nothing edited. The documents of this task (`docs/`, `CHANGELOG.md`,
`CLAUDE.md`, `specs/`) are edited after these runs; the tests that read them, and the docs build, were repeated on the
working tree (last row).

On bigboss (Apple M4 Pro, CPython 3.14.3), copy `/tmp/t9-dfd4bfd`, another project loading the machine: the one-minute
load average at the start of the gates of rows 1 to 7 was 51.1 to 63.8 (`gates/log.txt`; 43.3 at their end, no sample
during or after the second PyPy run) and 34.8 to 56.5 during row 8 (`gates/gate9.txt`):

| # | Gate | Command | Result |
|---|---|---|---|
| 1 | Lint | `uv run --all-extras ruff check src tests benchmarks` | `All checks passed!` |
| 2 | Format | `uv run --all-extras ruff format --check` | `554 files already formatted` |
| 3 | Types | `uv run --all-extras ty check src` | `All checks passed!` |
| 4 | Docs | `uv run --all-extras zensical build` | `No issues found`, `Build finished in 4.08s` |
| 5 | Tests and coverage | `uv run --all-extras pytest` | `Required test coverage of 99% reached. Total coverage: 99.21%`; `1 failed, 6537 passed, 1 skipped, 3 warnings in 997.85s (0:16:37)`. The failure is `tests/execution/test_replay.py::test_digest_mismatch_is_unverified_not_hidden` (the harness warns it can fail under load: `RuntimeError: Every compatible slot is busy; replay again when one is idle`); the file alone on strangelove under the shared lock at a load of 10: `6 passed in 17.23s` (`gates/replay-strangelove.txt`) |
| 6 | CPython 3.11 | `UV_PROJECT_ENVIRONMENT=<scratch>/py311-venv uv run --python 3.11 --frozen --all-extras pytest tests/intralogistics tests/layout --no-cov -q` | `4193 passed in 542.94s (0:09:02)` (Python 3.11.13) |
| 7 | PyPy lane (`ci.yml`) | `UV_PROJECT_ENVIRONMENT=<scratch>/pypy-venv uv sync --dev --python pypy-3.11 --frozen`, then `MPLBACKEND=Agg UV_PROJECT_ENVIRONMENT=<scratch>/pypy-venv uv run --python pypy-3.11 --frozen pytest tests/core tests/execution tests/intralogistics tests/layout -o addopts="-q -p no:cacheprovider"` | first run `6296 passed, 24 skipped, 110 errors in 1420.44s (0:23:40)`: every error is `FileNotFoundError: [Errno 2] No such file or directory: b'/private/var/folders/.../pytest-of-davide/pytest-1345'` in the temporary-directory fixture, in 2 files of `tests/intralogistics` and 9 of `tests/layout`: another pytest session of the same user on the machine removed the base temporary directory while this one used it (a race of pytest's cleanup of old directories, not of the code); the lane was run again with `TMPDIR=/tmp/t9-tmp` (a directory of its own) and the same command: `6406 passed, 24 skipped in 1372.21s (0:22:52)` (the installed `pypy-3.11`; the first run started at a load of 63.8,
and the second has no load sample). `gates/pypy.txt`, `gates/pypy2.txt` |
| 8 | Overhead gate | the `bench` job's step "Mode none against released and stripped 0.12.0 (gate)": `--mode none --warmup 1 --repeat 5 --processes 3`, both CI workloads, three rounds, `gate9.sh` (`scratch-task-9`), the released and stripped environments of the layout branch's Task 11, limits +5.0 % and +12.5 % | pass in all 12 comparisons (below) |
| 9 | Studio (`pnpm typecheck`, `test`, `build`, `test:browser`) | | **Not run**: `git diff --stat ad27ede dfd4bfd -- studio` is empty, and the Studio tests read only `studio/` and the trace fixtures |

**Overhead gate (row 8).** Branch side `/private/tmp/t9-dfd4bfd/src/simulatte/__init__.py` (CPython 3.14.3); released
0.12.0 and the stripped copy in the environments of the layout branch's Task 11; each baseline run just before the branch run
of the same workload; one-minute load average 34.8 to 56.5 during the gate (the machine's other work and the gate's own
three-process runs):

| Round | Workload | vs released: base, head, overhead (limit +5.0 %) | vs stripped: base, head, overhead (limit +12.5 %) | Verdict |
|---|---|---|---|---|
| 1 | u90 | 0.942 s, 0.722 s, -23.3 % | 0.722 s, 0.722 s, -0.1 % | pass, pass |
| 1 | u95 | 1.000 s, 0.788 s, -21.2 % | 0.708 s, 0.788 s, +11.3 % | pass, pass |
| 2 | u90 | 0.956 s, 0.713 s, -25.4 % | 0.660 s, 0.713 s, +8.1 % | pass, pass |
| 2 | u95 | 1.017 s, 0.778 s, -23.5 % | 0.731 s, 0.778 s, +6.4 % | pass, pass |
| 3 | u90 | 1.051 s, 0.762 s, -27.5 % | 0.706 s, 0.762 s, +7.9 % | pass, pass |
| 3 | u95 | 1.090 s, 0.787 s, -27.8 % | 0.710 s, 0.787 s, +10.8 % | pass, pass |

Against the stripped copy the comparisons run from -0.1 % to +11.3 % (the highest, round 1 u95, is 1.2 points under the
limit; Part 1's run at `80310d5` ran +6.9 to +9.7 %). The workloads are job shops, which this work does not touch, and the
machine was loaded; it is a pass with less margin than a quiet run would show, not a measurement of any cost of this work.
`gates/gate9.txt`.

On strangelove (Ubuntu, CPython 3.14.0), tree `trees/dfd4bfd`, shared lock (the full suite and the PyPy run side by side,
two processes; load 4 to 7 at the start, about 1 at the end):

| # | Gate | Command | Result |
|---|---|---|---|
| 10 | Tests and coverage | `~/.local/bin/uv run --all-extras pytest` | `Required test coverage of 99% reached. Total coverage: 99.20%`; `6534 passed, 5 skipped, 3 warnings in 1368.75s (0:22:48)` (Linux skips four more tests than macOS, named below); no failure, `test_replay.py` and `test_large_fleet_benchmark.py` included |
| 11 | PyPy 3.11, `tests/intralogistics` | `UV_PROJECT_ENVIRONMENT=<scratch>/pypy-venv ~/.local/bin/uv run --python pypy-3.11 --frozen pytest tests/intralogistics -o addopts='-q -p no:cacheprovider'` | `3202 passed, 1 skipped in 757.33s (0:12:37)` (PyPy 3.11.16). The preceding `uv sync --dev --python pypy-3.11 --frozen` failed for lack of `cargo` (`rpds-py` could not be built: "maturin failed ... Cargo metadata failed"), so the environment is incomplete; the lane of row 7 on bigboss is the lane's result and this row is a second run of the intralogistics tests only |

Rows 5 and 10 ran the same 6,539 tests; the replay test passes on Linux. Linux skips four more of them:
`tests/core/test_g1_acceptance.py::test_golden_reference_digest_and_trace_content` and
`tests/layout/test_environment_layout.py::test_a_production_model_keeps_its_ids_events_and_fingerprint`, whose pinned
values are of macOS arm64 ("libm-dependent samples"), and two cases of `tests/core/test_studio_packaging.py` ("Node is
not available"; `-rs` on strangelove from `trees/dfd4bfd`). So "no pin moved" rests for those two pins on bigboss's run
(row 5).

Working tree after the documents. Task 9 repeated the docs build and the tests that read the documents on its working
tree but kept no log of them. The fix wave after the documents review (2026-11-29; it changes docstrings and comments
only under `src/`, `tests/` and `benchmarks/`: their abstract syntax trees with docstrings stripped equal `dfd4bfd`'s)
ran them again on its working tree, bigboss at a load of 12.4 before and 6.2 after (log
`WS/scratch-final-fix-2/gates-worktree.out`): `uv run --all-extras zensical build`: `No issues found`; `ruff check src
tests benchmarks`: `All checks passed!`; `ruff format --check`: `554 files already formatted`; `ty check src`: `All
checks passed!`; `pytest tests/intralogistics/test_large_fleet_benchmark.py
tests/intralogistics/test_idle_search_oracle.py -q --no-cov`: `175 passed`; `pytest tests/layout/test_acceptance.py
tests/test_docs_links.py tests/test_docs_run_blocks.py -q --no-cov`: `8 passed`. `git diff ad27ede dfd4bfd -- studio` is
empty.

## Seeds used by Assignment 2

Random-world seeds, in addition to Part 1's table (the earlier ranges of the layout branch are in
`specs/research/2026-11-23-layout-only-models-acceptance.md`):

| Range | Used for |
|---|---|
| 9920500..9920549 | the standing sample of the tests of Task 8 (`test_idle_search_oracle.py`) |
| 9937000..9937999 | the implementer of Task 7 |
| 9938000..9938599 | the implementer of Task 8: paired records and the checking wrapper |
| 9938600..9938999 | Task 8's fix round: the worlds in which a rule of the search decides a result |
| 9939000..9939999 | Task 9, other uses: `idle_claims.py` (9939000..9939039, 9939000..9939019, the first 20 worlds with a `priority_fn` from 9939100) and the graph of the fixed request set (9939001) |
| 9941000..9941999 | the review of Task 7 |
| 9942000..9942999 | the review of Task 8 (the safety monitor on 9942700..9942999) |
| 9943000..9943999 | the whole-branch review of the Assignment 2 code (9943000..9943659 used, and 9943900..9943921 for its fuzz of the idle search; its report to the controller) |
| 9944000..9944099 | the re-review of Task 8's fix |
| 9945000..9945999 | the reviews of the documents and records of Tasks 6 and 9 (9945100..9945399 used by the review of the guide and the other documents) |
| 9950000..9952999 | this part: same routes, idle search and runs; the variants on 9950000..9950299; the safety monitor on 9950000..9950999 |

## Open for the maintainer, at the head `dfd4bfd`

Part 1's list, item by item: its items 1 and 7 (the target and its confirmation) are item 1 below, the 8 hours now
being under 600 s on strangelove; its item 2 (the load rule) is in item 3; its item 3 (memory) is item 4; its item 4
(the oracle's share of the suite's time) is item 5; its item 5 (CI) is item 2; its item 6 (the test that failed on
Linux) is closed by `8a5b400`; of its item 8, the design's text was aligned in `0b15965`, and P13's count of sleeping
waits is answered by the upper bound in The target. The idea Part 1 left open, a kept cost per (origin, destination)
pair, is E1.

1. **The confirmation of the target on the workstation.** P14 wants the 10-minute figure confirmed on the workstation
   (bigboss) itself, quiet, before the acceptance record is written; it has not been timed there. From the root of a
   checkout of the head, one process:
   `uv run --all-extras python benchmarks/large_fleet.py --until 28800 --slice 3600 --digest`. For that span (8
   simulated hours) and that slice (3,600 s) it must print the fingerprint
   `cf6f8d6e63bb50d0b3bc1d696e9c5b289ba9e0c7a5f68a1c8598793c80458324` and 2,515,080 events; its `wall time:` line is the
   figure to compare with 600 s. Another `--until` prints another fingerprint, and another `--slice` another event
   count (The target). The one calibration between the machines is the free-flow hour of the release coordinator's
   assignment quoted in The target; no figure for the workstation follows from it.
2. **The first CI run.** CI has never run on this branch. The PyPy lane's limit was raised to 45 minutes (`46bea20`) on
   an estimate: about 22 minutes at the baseline against the earlier limit of 30, about 33 minutes estimated at the head
   by the whole-branch review of the Assignment 2 code, 22 min 52 s on a loaded bigboss here. The lanes of CPython 3.12,
   3.13 and 3.15 and `uv lock --check` have not run; the CPython 3.11 lane ran on `tests/intralogistics tests/layout`
   only (Gates). Also left to CI: the Studio gate (nothing under `studio/` changed), the PyPy environment on Linux
   (strangelove cannot build `rpds-py` without `cargo`), and `test_replay.py`'s two load-sensitive tests, which failed
   on a loaded bigboss and pass alone and on strangelove.
3. **Decisions of the controller that await the maintainer's confirmation**, each with its place:
   - the benchmark's load rule, calibrated under reservation control (design §11 and §8 point 4, P8; ruling R-i);
   - kept searches and the direct arc read only for a graph that is exactly a `LayoutGraph` (design §5.1 and §11; R-l;
     the alternative, narrowing design §5.6 to such graphs, is the maintainer's);
   - the states of a collected graph freed at the router's next use, not at the collection (design §5.3; R-m);
   - the numbers of a key exactly `float` or `int`, with their types in the key (design §5.1 and §11; R-o);
   - the two corrections of §12.2's first wording, for costs that do not order and for exceptions of user code (design
     §12.2; R-u);
   - the purity required of `priority_fn` and of custom views and controllers (design §12.2; R-x): a run with a
     `priority_fn` that draws from its own random generator differs in 15 of 20 random worlds (Task 9, worlds with a
     `priority_fn` from seed 9939100) and in 40 of 60 (the review of Task 8), silently. The requirement is stated in
     the guide (the controller's paragraph and The idle search), the changelog (Changed and Migration), the traffic
     design (§7.9 and its amendment) and the docstrings of `standard_target` (`travel.py`) and `ReservationController`
     (`reservation.py`). The code alternative is the earlier loop for a controller that has a `priority_fn`, at the
     price of the gain for those models;
   - the documentation written while the work was stopped under P10 (Task 6) and after it (Task 9 and the fix wave
     after the documents review): the guide, the changelog, the traffic design's amendment, `CLAUDE.md` (R-n).
4. **Memory.** The default bound of 1,024 kept searches is a count, per router object (a default router per fleet) and
   per process; a state is allocated whole when it is made. By graph size, for states by length (the whole-branch
   review's reading of the docstrings' figures, Memory): about 55 to 65 MB at 2,562 nodes, 219 to 232 MB at 10,062,
   488 to 509 MB at 22,562, about 2.2 to 2.5 GB extrapolated at the layout's limit of 100,000 nodes. A `FastestRouter`
   with the default `TrapezoidalProfile` fills the bound with states used once (about 44 MB at 2,562 nodes, 210 MB with
   a turning model). Turning states whose key moves at every request took 166 to 187 MB by `tracemalloc` at the default
   bound on 2,562 nodes, 283 to 387 MB resident (the review of Task 5; a bound of 205 made the same states as 1,024).
   The only control is `max_states`; whether the default should be a memory budget is a change to decision P6.
5. **The suite's time.** The four test files of this work take 291.99, 151.01, 59.53 and 40.61 s alone on strangelove
   (`test_route_oracle.py`, `test_route_search.py`, `test_idle_search_oracle.py`, `test_large_fleet_benchmark.py`;
   543.1 s together); the suite took 16 min 37 s on a loaded bigboss and 22 min 48 s on strangelove with a second job
   beside it. What could be cut: the oracle's random-world sample, at the price of detections (the reviews of Tasks 1
   and 8 found that every smaller sample loses or thins one), and five checked runs that `test_idle_search_oracle.py`
   makes twice.
6. **The deferred findings that remain** (the ledger's minor and parked lines that no later change closed, read
   against the code at the head):
   - `route_oracle.py` compares a cost by its bits and not its type, so an `int` or `bool` cost equal to the float
     passes, and it compares neither the type of `nodes` nor that of the answer.
   - `checked_worlds(routers=("default",))` raises `KeyError` (its router names are `shortest`, `fastest`,
     `congestion`).
   - `_checked_run` raises from a wrapper's `differences` when a caller swallowed a mismatch; no test reaches it.
   - The oracle takes a congestion base that is not a `ShortestDistanceRouter` for a `FastestRouter`.
   - `test_route_oracle.py`: `calls > 0` is summed over a world's fleets, not per fleet; one assertion uses
     `pytest.approx(rel=1e-12)`; `test_wrapping_the_routers_changes_no_record` reruns runs the 50-world test made.
   - `_ScaledView` forwards `resources`, `blockers`, `pending` and `mean_hold`, so a state reused for a view that
     differs only there is not seen by the `wrapped_view` variant.
   - `benchmarks/large_fleet.py`: `events_processed` parses the repr of the private `env._eid` (not run on PyPy);
     `--slice` of 0 or below is not refused; the summary's `deadlocks` includes the unresolved reports; an alarm that
     lands after the last slice but before it is cancelled reports a finished run as cut short.
   - `test_large_fleet_benchmark.py`: the per-slice columns `dlk`, `mw`, `waits`, `maxopen`, `strand` and `events` are
     not checked (the summary pins them); standing unresolved deadlocks are 0 in both stressed worlds; the printed
     utilisation is checked against the library's own value. Parked: the caller test does not reach
     `fleet._reachable`, the charger rankings or other repositioning policies.
   - A callable that edits a hand-built graph during an expansion sees the arcs read at its start (a breach of purity,
     accepted).
   - `routing.py` lists `graph.neighbors(node)` eagerly for a graph that is not exactly a `LayoutGraph` (a subclass with
     a generator `neighbors` would see another call order); reversing that order survives the tests; a monkeypatched
     `LayoutGraph.length` or `length` of a built-in view instance is ignored by the arc-reading path.
   - An unhashable destination raises `TypeError` where the baseline returns None (not reachable with a `Node`).
   - `max_states` of type `numpy.int64` is refused, and a wrong type raises `ValueError`, not `TypeError`.
   - `test_route_search.py`: `views()` builds two environments at collection time; mutant L6 (the stale-entry skip
     removed from `_NodeSearch._continue`) passes every test (same routes, `travel_time` called again for arguments
     already seen); no router-level test that an overflowing `path_length` raises and leaves no state (a state-level one
     exists); the penalised-cost mutants are each caught by one test only.
   - A request for a new key that raises does not evict the least recently used state (eviction is at `put`).
   - `SearchStates.get` and `discard` are used only by tests; `route_search.py` imports from `routing` inside functions
     (the modules depend on each other); `TurningSearch._answer` re-implements `_Timing.path_cost`; `_start` sits on
     `_NodeSearch` and is unused by `TimedSearch` (8 bytes per state); `_NodeSearch._expand` is a silent placeholder;
     the exact-graph rule is written in three places.
   - A single-use state to a destination one arc away is 1.5 to 6 times slower by the median (5 to 72 microseconds);
     the guide does not say so.
   - No public way to read a router's bound or to empty it; the kept searches rely, unstated, on the layout giving
     lengths and limits as Python floats; `shortest_path` and `_Timing.search` carry no note that `route_search.py`
     holds their continued twins; the benchmark's docstring gives no expected wall time, and no fingerprint of the 12 x
     12 world is pinned per router.
   - Parked: the docstrings' "at most 24.7 bytes per node" is a maximum over the destinations sampled (24.77 with dense
     checkpoints) on the graphs measured, not a bound for smaller graphs; "settled 21.1 to 22.2" is about 1 B per node
     above the review's measurement.
   - A `route` attribute set on a built-in router instance, `CongestionAwareRouter.base` replaced after construction, or
     the router swapped during pass 1 give a node where the baseline raises `ValueError` (outside the protocol, not
     guarded).
   - `test_idle_search_oracle.py`: `WITHOUT_SEARCHES` hard-codes two seeds; `_observed` needs a router with a
     `__dict__`.
7. **A follow-up measured and not done.** A route is built (`_path`, 12.6 % of the profile) for every candidate the
   idle search asks the router about, 2.9 million in the first hour, though 13.8 % of them are examined. Building it
   only when examined would change what `Router.route` returns to its callers (a `Route`), which design §1.3 and §5.6
   keep, so it was not tried.
