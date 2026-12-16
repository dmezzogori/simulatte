# Plant warehouse examples

Five complete scripts, each a plant you can read, run and change. This page says what each one shows, so that you
can pick the one nearest to your study. Each example has a page with what to look at, its output and the whole
script.

Read the [overview](../index.md) first if you have not run a plant yet, and do the [tutorial](../tutorial.md) to
learn the plant step by step: the examples are longer and explain less.

| Example | Plant | What it shows |
|---|---|---|
| [A plant in one short script](plant-mini.md) | the small reference plant, `sr01_config()` | named policies in every slot, the KPIs, a recording for Studio |
| [Demand drawn from profiles](plant-reference.md) | the small reference plant | orders drawn from SKU profiles, `prepare_demand` and its report, the registry of named policies |
| [One policy of your own, on a replayed demand](plant-user-policy.md) | the small reference plant | a retrieval policy written in the script, a demand trace written and replayed |
| [A policy of your own in every slot](plant-warehouse.md) | the small reference plant, written out field by field | area assignment, storage, retrieval and both missions slots written in the script |
| [A realistic plant](plant-realistic.md) | 1,080 rack slots, 22 vehicles | the sizer, batteries and charging, the policies for a large fleet |

They are in the order of the code you write yourself: none in the first two, one policy in the third, five in the
fourth. The last one writes no policy and sizes a large plant.

## What each example uses

| | One short script | Profiles | Replayed demand | Every slot | Realistic |
|---|---|---|---|---|---|
| Demand | fixed orders | drawn from profiles | drawn, then replayed | a trace of five orders | drawn from profiles |
| Policies of your own | none | none | retrieval | five slots | none |
| Traffic policy | `WaitOnly` | `WaitOnly` | `WaitOnly` | `WaitOnly` | `StandardTrafficPolicy` |
| Battery | off | off | off | off | on, with `EnergyAware` |
| Simulated time | 3 hours | 1 hour | 3 hours, twice | 1 hour | 11 hours |
| Runs in your browser | no: it writes a recording | yes | yes | yes | no: it takes minutes there |

## Run an example

The scripts are in [`examples/`](https://github.com/dmezzogori/simulatte/tree/main/examples) of the repository.
In a checkout, run one from the repository's root:

```bash
uv run python examples/plant_mini.py
```

With Simulatte installed in a project of your own, copy the script from its page and run it with
`python <name>.py`. No plant example needs an extra; opening the recording of the first one in Studio needs the
`studio` extra ([Installation](../../introduction/installation.md)).
