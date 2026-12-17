# Galleries

The galleries are runnable comparisons: each page runs every release policy or dispatching rule of one family on
the same shop and the same seed, and shows the table it prints. Use them to see a mechanism at work before you
choose it, and as programs to start from.

Every program runs in your browser. Press **Run** on the code block: the first run downloads Python and
Simulatte, later ones start at once. The same scripts are in
[`examples/`](https://github.com/dmezzogori/simulatte/tree/main/examples) in the repository.

| Gallery | Compares |
|---|---|
| [Benchmark shops](benchmark-shops.md) | the pure job shop, the general flow shop and the pure flow shop |
| [Dispatching: stateless rules](dispatching-stateless.md) | SPT, EDD, ODD, MODD, CR, FCFS and WINQ |
| [Dispatching: parameterized rules](dispatching-parameterized.md) | PST, S/RO, ATC, COVERT and Raghu and Rajendran |
| [Dispatching: FOCUS](dispatching-focus.md) | three sets of FOCUS weights against first come first served |
| [Release: workload control](release-workload.md) | immediate release, LUMS COR, SLAR, SLAR-Limit and continuous release |
| [Release: WIP cap](release-wip.md) | ConWIP and DRACO |
| [Release: triggers and starvation avoidance](release-triggers.md) | a periodic rule and a starvation rule against immediate release |

Each run is one seed, so a table shows how the mechanisms differ on one sequence of arrivals, not which is best.
[Many seeds with Runner](../tutorials/multi-run-experiments.md) shows how to compare over replications.

The examples with vehicles are on the [intralogistics examples](../intralogistics/examples/index.md) page.
