# Example: a plant in one short script

A whole plant run in one short script: the small reference plant, `sr01_config()`, with a named policy in every
slot, run for three simulated hours and recorded for Studio. Copy it as the start of your own. It is the script
of the [overview](../index.md#a-first-plant), which shows and explains it; this page says how to run the file.

**File:** [`examples/plant_mini.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_mini.py)

## What it shows

- **A reference configuration with two values changed.** `with_overrides` sets an order every 900 s and a run
  of three hours.
- **Policies by name.** `plant_controller` fills the eight slots this plant needs.
- **The plant's KPIs.** `attach_kpis()` before the run, then the orders completed, the late share and the
  utilisation of each fleet.
- **A recording.** A `TraceRecorder` on the environment before `build_plant`, and `env.close()` after the run,
  write `plant_mini.simtrace`.

## Run it

```bash
python examples/plant_mini.py
simulatte view plant_mini.simtrace
```

The second command needs the `studio` extra and opens the recording in your browser.

It prints the orders issued and completed, the orders due, the late share and the utilisation of each fleet.
[A first plant](../index.md#a-first-plant) in the overview shows the script whole, with its output and what the
lines of the output mean.
