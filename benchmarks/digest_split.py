"""Where the time of mode ``digest`` goes: event construction, projection, packing and hashing (issue #59).

Runs a workload of ``feeder.py`` in five stages, each in a fresh interpreter, and prints the median wall time of
each and what it adds to the one before:

- ``none``: no subscriber of domain events (the mode of ``run.py``);
- ``construct``: the digest is enabled but returns at once for every event, so the run pays for building and
  delivering the events and their deltas only;
- ``project``: the digest projects every event, with a packer that encodes nothing and a hash that takes nothing;
- ``pack``: the projection is encoded with MessagePack and the hash takes nothing;
- ``digest``: the digest as it ships (the mode of ``run.py``).

The difference between ``digest`` and ``pack`` is the time spent in ``hashlib.blake2b``: the interpreter's part.
``--hash-probe`` measures that part alone: the throughput of ``hashlib.blake2b`` and, for comparison,
``hashlib.sha256`` on 32 MB, in one call and in items of 164 bytes with their 8-byte length prefix (the mean
item of the CI workload). It imports nothing of simulatte and is the minimal reproducer of a slow BLAKE2 build.

Usage::

    python benchmarks/digest_split.py --workload benchmarks/workloads/jobshop10-u90-5k.json --warmup 8 --repeat 5
    python benchmarks/digest_split.py --hash-probe

A measurement, not a CI gate. The stages replace names of ``simulatte.digest`` in the child process only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
from typing import Any

STAGES = ("none", "construct", "project", "pack", "digest")


class _NullHash:
    def update(self, data: bytes) -> None:
        pass

    def hexdigest(self) -> str:
        return ""


class _NullPacker:
    def pack(self, obj: Any) -> bytes:
        return b""


def _install(stage: str) -> None:
    """Replace, in this process, what `stage` leaves out of the digest."""
    import types

    from simulatte import digest

    if stage == "construct":
        digest.SemanticDigest._on_event = lambda self, event: None
    if stage in ("project", "pack"):
        digest.hashlib = types.SimpleNamespace(blake2b=lambda digest_size: _NullHash())  # ty: ignore[invalid-assignment]
    if stage == "project":
        digest.new_packer = _NullPacker  # ty: ignore[invalid-assignment]


def run_stage(stage: str, workload_path: str, warmup: int, repeat: int) -> float:
    """Median wall time of `repeat` runs of `stage` in this process, after `warmup` untimed runs."""
    import feeder

    _install(stage)
    workload = feeder.load(workload_path)
    samples = []
    for i in range(warmup + repeat):
        result = feeder.run(workload, mode="none" if stage == "none" else "digest")
        if i >= warmup:
            samples.append(result.wall_s)
    return statistics.median(samples)


def _best(function: Any, repeat: int = 5) -> float:
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        function()
        times.append(time.perf_counter() - start)
    return min(times)


def hash_probe() -> dict[str, float]:
    """Throughput in MB/s of BLAKE2b-256 and SHA-256, in one call and in length-prefixed items of 164 bytes."""
    item = bytes(range(164))
    prefix = len(item).to_bytes(8, "big")
    count = 32_000_000 // (len(item) + len(prefix))
    data = (prefix + item) * count

    def items() -> None:
        update = hashlib.blake2b(digest_size=32).update
        for _ in range(count):
            update(prefix)
            update(item)

    megabytes = len(data) / 1e6
    return {
        "blake2b_one_call_mb_s": megabytes / _best(lambda: hashlib.blake2b(data, digest_size=32).digest()),
        "blake2b_items_mb_s": megabytes / _best(items),
        "sha256_one_call_mb_s": megabytes / _best(lambda: hashlib.sha256(data).digest()),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workload")
    parser.add_argument("--warmup", type=int, default=2, help="untimed runs first (8 on PyPy for the CI workload)")
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--hash-probe", action="store_true", help="measure hashlib alone and exit")
    parser.add_argument("--stage", choices=STAGES, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    runtime = f"{sys.implementation.name} {platform.python_version()} ({platform.python_build()[0]})"
    if args.hash_probe:
        print(f"{runtime}, {platform.system()} {platform.machine()}")
        for name, value in hash_probe().items():
            print(f"{name:24s} {value:8.0f}")
        return 0
    if not args.workload:
        parser.error("--workload is required")
    if args.stage:
        json.dump(run_stage(args.stage, args.workload, args.warmup, args.repeat), sys.stdout)
        return 0
    print(f"{runtime}, {platform.system()} {platform.machine()}, warm-up {args.warmup}, repeat {args.repeat}")
    print(f"{'stage':10s} {'median s':>9s} {'added s':>9s} {'x none':>7s}")
    medians: list[float] = []
    for stage in STAGES:
        command = [sys.executable, __file__, "--stage", stage, "--workload", args.workload]
        command += ["--warmup", str(args.warmup), "--repeat", str(args.repeat)]
        median = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)
        added = median - medians[-1] if medians else 0.0
        medians.append(median)
        print(f"{stage:10s} {median:9.4f} {added:9.4f} {median / medians[0]:7.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
