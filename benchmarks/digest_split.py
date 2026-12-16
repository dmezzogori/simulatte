"""Where the time of mode ``digest`` goes: event construction, projection, packing and hashing (issue #59).

Runs a workload of ``feeder.py`` in five stages, each in ``--processes`` fresh interpreters whose samples are
pooled, and prints the median wall time of each and what it adds to the one before:

- ``none``: no subscriber of domain events (the mode of ``run.py``);
- ``construct``: the digest is enabled but returns at once for every event, so the run pays for building and
  delivering the events and their deltas only;
- ``project``: the digest projects every event, with a packer that encodes nothing and a hash that takes nothing;
- ``pack``: the projection is encoded with MessagePack and the hash takes nothing;
- ``digest``: the digest as it ships (the mode of ``run.py``).

The difference between ``digest`` and ``pack`` is the time spent in ``hashlib.blake2b``: the interpreter's part.
``pack`` over ``none`` is the digest without hashing, the part of the ratio that Simulatte controls; it is the figure to
watch on PyPy, whose BLAKE2 build is slow, and is reported by the CI bench job (``--json``, ``--summary``).
``--hash-probe`` measures that part alone: the throughput of ``hashlib.blake2b`` and, for comparison, ``hashlib.sha256``
on 32 MB, in one call and in items of 164 bytes with their 8-byte length prefix (the mean item of the CI workload). It
imports nothing of simulatte and is the minimal reproducer of a slow BLAKE2 build.
Usage::

    python benchmarks/digest_split.py --workload benchmarks/workloads/jobshop10-u90-5k.json --warmup 8 --repeat 5
    python benchmarks/digest_split.py --hash-probe

Reported in CI, never gated. The stages replace names of ``simulatte.digest`` in the child process only.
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
from pathlib import Path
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


def run_stage(stage: str, workload_path: str, warmup: int, repeat: int) -> list[float]:
    """Wall times of `repeat` runs of `stage` in this process, after `warmup` untimed runs."""
    import feeder

    _install(stage)
    workload = feeder.load(workload_path)
    samples = []
    for i in range(warmup + repeat):
        result = feeder.run(workload, mode="none" if stage == "none" else "digest")
        if i >= warmup:
            samples.append(result.wall_s)
    return samples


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


def _table(result: dict[str, Any]) -> str:
    """Markdown of a result of :func:`split`: the stages, the hash-free ratio and the hash probe."""
    stages = result["stages"]
    none = stages["none"]
    lines = [
        f"**Digest split, {result['runtime']}, {result['platform']}** ({result['workload']}, "
        f"{result['processes']} x {result['repeat']} runs, warm-up {result['warmup']})",
        "",
        "| Stage | Median s | Added s | x none |",
        "|---|---:|---:|---:|",
    ]
    previous = None
    for stage in STAGES:
        median = stages[stage]
        added = 0.0 if previous is None else median - previous
        previous = median
        lines.append(f"| `{stage}` | {median:.4f} | {added:.4f} | {median / none:.2f} |")
    lines += ["", f"Digest without hashing / `none`: **{result['without_hash_ratio']:.3f}x**", ""]
    probe = ", ".join(f"{name} {value:.0f}" for name, value in result["hash_probe"].items())
    lines += [f"Hash probe (MB/s): {probe}", ""]
    return "\n".join(lines)


def split(workload: str, warmup: int, repeat: int, processes: int) -> dict[str, Any]:
    """Every stage in `processes` fresh interpreters, samples pooled, with the hash probe of this interpreter."""
    stages: dict[str, float] = {}
    samples: dict[str, list[float]] = {}
    for stage in STAGES:
        command = [sys.executable, __file__, "--stage", stage, "--workload", workload]
        command += ["--warmup", str(warmup), "--repeat", str(repeat)]
        pooled: list[float] = []
        for _ in range(processes):
            pooled += json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)
        samples[stage] = pooled
        stages[stage] = statistics.median(pooled)
    return {
        "format": "simulatte-bench-digest-split-v1",
        "runtime": f"{sys.implementation.name} {platform.python_version()} ({platform.python_build()[0]})",
        "platform": f"{platform.system()} {platform.machine()}",
        "workload": Path(workload).name,
        "warmup": warmup,
        "repeat": repeat,
        "processes": processes,
        "stages": stages,
        "samples_s": samples,
        "without_hash_ratio": stages["pack"] / stages["none"],
        "digest_ratio": stages["digest"] / stages["none"],
        "hash_probe": hash_probe(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workload")
    parser.add_argument("--warmup", type=int, default=2, help="untimed runs first (8 on PyPy for the CI workload)")
    parser.add_argument("--repeat", type=int, default=5, help="timed runs (per process)")
    parser.add_argument("--processes", type=int, default=1, help="fresh interpreters per stage, samples pooled")
    parser.add_argument("--json", help="also write the result here")
    parser.add_argument("--summary", help="also append the printed Markdown to this file")
    parser.add_argument("--hash-probe", action="store_true", help="measure hashlib alone and exit")
    parser.add_argument("--stage", choices=STAGES, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.hash_probe:
        print(f"{sys.implementation.name} {platform.python_version()}, {platform.system()} {platform.machine()}")
        for name, value in hash_probe().items():
            print(f"{name:24s} {value:8.0f}")
        return 0
    if not args.workload:
        parser.error("--workload is required")
    if args.stage:
        json.dump(run_stage(args.stage, args.workload, args.warmup, args.repeat), sys.stdout)
        return 0
    result = split(args.workload, args.warmup, args.repeat, args.processes)
    text = _table(result)
    print(text)
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2) + "\n")
    if args.summary:
        with Path(args.summary).open("a") as f:
            f.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
