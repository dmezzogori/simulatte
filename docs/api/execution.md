# Execution

This page lists the part of managed execution that a script can use: the store that holds the runs of a
project, the slots that execute replications and the remote workers. Use it to look up how to read a finished
run from a script.

Most users reach these through the command line and Studio and never import them. The rest of
`simulatte.execution` is internal and can change in any release.
[Experiments and comparisons](../observe/experiments.md) and [Remote workers](../observe/remote-workers.md)
describe how runs are executed.

## Run store

The store is the `.simulatte` directory of a project. Open it with `RunStore.open(".simulatte")`, as a context
manager.

::: simulatte.execution.store.RunStore
    options:
      members: ["open", "experiment", "experiment_run", "replications", "replication_kpis", "replication_artifacts", "result", "close"]


## Slots

A slot runs one replication at a time. `run(..., slots=SlotConfig(local=2))` gives two local slots.

::: simulatte.execution.slots.SlotConfig

::: simulatte.execution.slots.default_local_slots


## Remote workers

The hosts named in `workers.toml`.

::: simulatte.execution.workers.WorkerSpec

::: simulatte.execution.workers.load_workers

::: simulatte.execution.workers.default_workers_path
