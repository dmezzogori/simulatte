# Exporting a recording

Studio exports a recording in three forms: a single HTML page that plays without Simulatte, a video, and a
series of PNG images. The exports are made in your browser; nothing is uploaded.

This page shows how to make each one and which to choose. You need a recording open in Studio, as in the
[quickstart](index.md).

| You want | Use |
|---|---|
| a colleague to play, seek and inspect the run without installing anything | **Export HTML** |
| a clip for a talk or a paper | **Export video / PNG**, as MP4 or WebM |
| frames to edit or to assemble yourself | **Export video / PNG**, as PNG frames |
| the window without its side panels, for a live demonstration | **Present** |

## A page that plays anywhere

Press **Export HTML** in the toolbar. The browser saves one `.html` file. Opened
from disk in any current browser, it shows the same scene, timeline, legend and detail of a selection as
Studio, with no server and no network. It has no Overview panel.

!!! warning "The page contains the whole recording"
    Every event, label, payload and parameter of the run is inside the file. Look at what the recording holds
    before you share the page.

Studio warns when the recording is larger than 25 MiB, since the page is then slow to open, and refuses one
larger than 100 MiB. For a larger recording, export a video, or record at level `kpi` (see
[Events, traces and KPIs](../guides/events-and-traces.md)).

## A video or images

Press **Export video / PNG**.

![The Export recording dialog: format, frames per second, start and end time, simulation units per second, width, height, background and time overlay](../assets/studio/export-dialog.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from examples/plant_mini.py (the environment's seed, 0). -->

| Field | Meaning |
|---|---|
| Format | `MP4 · H.264`, `WebM · VP9 / VP8` or `PNG frames · ZIP64`, a zip archive of numbered images. |
| Frames per second | 24, 30 or 60. |
| Start time, End time | The interval of simulation time to export. The whole run by default. |
| Simulation units per second | How much simulation time one second of video shows. |
| Width, Height | The size in pixels: even numbers, at most 3840 × 2160. 1920 × 1080 by default. |
| Background | The colour behind the scene. |
| Time overlay | Writes the simulation time on each frame. |

Press **Start export** and, where the browser asks, choose where to save the file. **Cancel export** stops it.

The export draws its own scene, fitted to the frame, so the view you have in the window does not change and
does not matter: every export shows the whole map. The legend and the panels are not part of the picture; the
scale bar is.

### How long the result is

The number of frames is `(end − start) × fps / rate + 1`, rounded up, where `rate` is the simulation units per
second. The run of the picture lasts 10,800 s: at a rate of 1 it would be three hours of video. Set the rate
to 120 and it is 90 seconds, 2,701 frames at 30 frames per second.

A video has at most 100,000 frames and a PNG archive at most 10,000. The archive also holds `timing.json`, with
the simulation time of each image.

### If the format is not available

Which video formats a browser can write depends on the browser, the operating system and the size of the
frame. When the chosen one is not available, the dialog says so and offers another. WebM is the one to try in
Firefox. PNG frames need no video encoder and work everywhere.

### If the browser cannot save to a file directly

Some browsers cannot write a large file straight to disk. Studio then keeps the export in the browser's
private storage and shows **Download** and **Remove temporary copy**. Keep the dialog open until the download
ends, then remove the copy; closing the dialog removes it too.

After a crash a temporary copy can remain. Studio offers to remove it the next time you open the dialog on the
same address and port. Since `simulatte view` picks a new port each time, start it with `--port` and the port
of the crashed session to get that offer, or clear the site data for `127.0.0.1` in the browser's settings.

## Presenting

**Present** hides the Inspector, the Overview, the KPIs and the events and leaves the scene with the transport
and the timeline. **Exit presentation** brings them back. Panels can also be resized, moved and closed one by
one; **Reset panels**, under the **?** button, restores the default arrangement.

## Exporting from a model's runs

In [Studio with a model](running-a-model.md), an export is of the run selected in **Run history**, with its
layout as shown. A run that is still advancing can be exported once it has finished.
