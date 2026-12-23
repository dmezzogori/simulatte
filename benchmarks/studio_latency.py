"""Benchmark-only Studio wrapper: timestamp the commits of trace segments, never credentials.

Invoked by studio_latency.mjs with an installed Python and an owned temporary
project. Runtime instrumentation is local to this process; no package is edited.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

from studio_execution import MODEL

from simulatte import Trace
from simulatte.cli import main
from simulatte.execution.coordinator import Coordinator
from simulatte.execution.publication import assemble
from simulatte.execution.receipts import SegmentReceiver

root = Path(sys.argv[1])
(root / "pyproject.toml").write_text('[tool.simulatte.bundle]\ninclude = ["plant.py"]\n')
(root / "plant.py").write_text(
    "import time\n"
    + MODEL.replace("EVENTS", "160").replace(
        "yield env.timeout(1)", "time.sleep(.05)\n            yield env.timeout(1)"
    )
)
commits = {}
receive = SegmentReceiver.receive
emit = Coordinator._emit


def received(self, descriptor, offset, payload):
    receipt = receive(self, descriptor, offset, payload)
    if receipt.segment_complete and descriptor["stream"] == "trace":
        commits[self.key.attempt_id] = time.time() * 1000
    return receipt


def emitted(self, kind, key, body):
    emit(self, kind, key, body)
    if kind == "trace_available" and key is not None:
        # Read after the event is out, so that the measured latency does not contain it.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prefix.simtrace"
            assemble(self.store, key, "trace", path, body["sha256"], body["length"])
            cursors = Trace.open(path).cursor_range
        cursor = None if cursors is None else cursors[1]
        print("STUDIO_COMMIT:" + json.dumps({"epoch_ms": commits[key.attempt_id], "cursor": cursor}), flush=True)


SegmentReceiver.receive = received
Coordinator._emit = emitted
raise SystemExit(main(["studio", str(root / "plant.py"), "--no-browser", "--port", "0"]))
