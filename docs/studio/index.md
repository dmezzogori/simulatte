# Studio quickstart

Studio is Simulatte's viewer. It opens the recording of a run in your browser and plays it back: the floor to
scale, the vehicles moving on it, every event and the state of every entity at any instant.

This tutorial records a small run and opens it. After it you can record your own model, open the recording, play
it, move to any instant and inspect what you see. You need Python 3.12 or later and some familiarity with
Simulatte's `Environment`; nothing else on this site is required first.

## 1. Install Studio

Studio is an optional part of the package. Install Simulatte with the `studio` extra:

```bash
pip install 'simulatte[studio]'
```

Recording a run needs only the core package. The extra adds the local server that shows a recording.

## 2. Record a run

Create an empty file `record.py` and write this program in it. It builds a small transport system, one vehicle
that carries pallets from a source buffer to a sink buffer along a line of five nodes, and records the run.

```python
from simulatte import Environment, TraceRecorder
from simulatte.intralogistics import FleetKPIs
from simulatte.intralogistics.builders import build_simple_system

with Environment(seed=17) as env:
    TraceRecorder(env, "fleet.simtrace")  # attach the recorder before you build the model
    system = build_simple_system(env, n_agvs=1)
    kpis = FleetKPIs(system.fleet)
    kpis.attach(env)
    for _ in range(4):
        system.transfer()  # ask for one pallet to be carried from the source to the sink
    env.run(until=120)

print(f"missions completed: {kpis.scalars()['fleet/missions']:.0f}")
print("recorded fleet.simtrace")
```

Run it:

```bash
python record.py
```

```text
missions completed: 2
recorded fleet.simtrace
```

Two lines of the program make the recording:

- `TraceRecorder(env, "fleet.simtrace")` writes every event of the run and the state it changes to a file. Create
  it before the model, so that the recording holds the model's entities from the start.
- The `with` block closes the environment when the run ends. The file is complete only after that.

In 120 simulated seconds the vehicle carries two of the four pallets and then drives to the charging station.
You will see both in the viewer.

## 3. Open the recording

```bash
simulatte view fleet.simtrace
```

```text
Simulatte viewer: http://127.0.0.1:53124
Ctrl-C to stop. Enter link for a fresh one-time browser link.
```

The command starts a server on your own machine, on a free port, and opens the viewer in your browser. It does
not run the model again: it reads the file. Press Ctrl-C in the terminal to stop it.

![The Studio viewer with the recording of the quickstart open: the map of a line of five nodes with one vehicle, and seven numbered parts of the window](../assets/studio/quickstart-viewer.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from the program of this page (seed 17), at t = 15 s. -->

The numbers in the picture mark the parts of the window:

1. **The toolbar.** Open another recording, hide the side panels for a presentation, and export the recording.
2. **The Scene.** The map of the run at the current instant. Here: the source `WH-A` on the left, the parking
   area, the charging station, the sink `WH-B`, and the vehicle carrying a pallet to `WH-B`.
3. **The Inspector and the Overview.** Two tabs. The Inspector lists every entity and shows the one you select.
   The Overview summarises the vehicles, the missions, the traffic and the facilities, one line each.
4. **Recorded KPIs and Events.** The KPIs the run recorded, and the list of its events.
5. **The transport.** Play, step to the previous or the next event, and choose the playback speed.
6. **The timeline.** The whole run, from its first instant to its last.
7. **The camera.** Fit the map to the window, focus on the selection, show the legend, zoom.

## 4. Play and seek

- Press **Play**, or the space bar. The vehicle drives to `WH-A`, picks a pallet up and carries it to `WH-B`.
  The time is shown beside the speed, in the model's time unit.
- Choose a speed from the list beside the Play button, from 0.1× to 100×. At 1×, one unit of simulation time
  takes one second.
- Drag the timeline to move to any instant. Drag it to 80: the vehicle stands on the charging station and is
  drawn green, which is how the map shows a vehicle that is charging.
- Press the two buttons either side of Play to step to the previous or the next event. Several events can
  happen at the same instant; a step moves by one event, and the time display shows its sequence number.

Drag the map to pan it, and use **+**, **−** and **Fit** to zoom. With the map focused, the arrow keys pan and
`+` and `-` zoom.

## 5. Inspect

Click the vehicle on the map. The Inspector shows a description of it: its state, the pallet it carries and its
mission, where it is, its battery and its route. The names in the description are buttons that select what they
name. Under the description, **Recorded fields** holds the raw state as it was recorded. Press Escape with the
map focused to clear the selection.

Open the **Overview** tab for the whole picture at this instant: the vehicle and what it is doing, the missions
under way, the transport requests that no vehicle has taken yet, and the fill of each buffer. A click on a line
selects that element and centres the map on it.

Open the **Events** tab and click a row. The viewer moves to the state just after that event. Filter the list
by event type, by the entity an event changes, by a time range or by text in the payload.

## What to read next

- [Reading the map](reading-the-map.md) explains every mark on the map, the Overview panel and the detail of a
  selection.
- [Running a model](running-a-model.md) runs a model from Studio, with a form for its parameters, instead of
  opening a file.
- [Exporting](exporting.md) saves a recording as a page that plays without Simulatte, as a video or as images.
- [Events, traces and KPIs](../guides/events-and-traces.md) describes the recorder and how to read a recording in
  Python.
