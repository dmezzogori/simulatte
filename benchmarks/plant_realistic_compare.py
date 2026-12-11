"""Two sets of runs of the realistic plant compared seed by seed: the examples page's tables of "Plant realistic".

Run from the repository root, on two files that ``benchmarks/plant_realistic_seeds.py --json`` wrote on the same seeds:
  uv run --all-extras python benchmarks/plant_realistic_compare.py release.jsonl reference.jsonl \\
      --labels "AssignAtRelease" "Reference set's area assignment (the script)"

What it prints. A Markdown table with a row for each KPI of the runs (the orders due and completed, the late orders, the
yard wait's mean and maximum, the rack stock's mean and maximum, the charges of each fleet in the window, each line's
idle share and wait for a pick-up, the utilisation of each fleet) and three columns: the second file's runs, the first
file's runs, and the difference, second minus first, paired by seed: the mean of the seeds' differences with its 95 % t
interval (``simulatte.statistics.paired``). A column of runs gives the total or the mean over the seeds and, after it,
the least and the largest of a seed. The yard wait's mean is over the trucks of every seed; its difference is that of
the seeds' means. A difference that is the same on every seed has no interval and says so. Only the seeds that
completed in both files are compared; the first line names them. The table is a pure function of the two files.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.plant_realistic_seeds import seed_ranges  # noqa: E402
from simulatte.statistics import Estimate, paired  # noqa: E402

FLEETS = ("A", "B", "C")


def read(path: Path) -> dict[int, dict[str, Any]]:
    """The completed runs of a ``--json`` file of ``plant_realistic_seeds.py``, by seed."""
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {r["seed"]: r for r in records if r.get("outcome") == "completed"}


def _late_share(r: dict[str, Any]) -> float | None:
    """The late share of a run, absent when no due order was completed (a record's ``late`` is then absent)."""
    return r["late"] / r["completed"] if r["late"] is not None and r["completed"] else None


def difference(estimate: Estimate, digits: int, unit: str = "") -> str:
    """``-23.7 s [-44.5, -3.0]``; a difference that is the same on every seed has no interval."""
    if estimate.mean is None:
        return "none"
    if estimate.state == "degenerate":
        text = f"{estimate.mean:+.{digits}f}{unit}"
        if estimate.mean == 0:  # an exact zero has no sign; a small non-zero difference keeps its own
            text = text.removeprefix("+")
        return f"{text} (the same on every seed, no interval)"
    if estimate.state != "ok":
        return f"{estimate.mean:+.{digits}f}{unit} (one seed, no interval)"
    return f"{estimate.mean:+.{digits}f}{unit} [{estimate.lower:.{digits}f}, {estimate.upper:.{digits}f}]"


def _values(runs: dict[int, dict[str, Any]], get: Callable[[dict[str, Any]], float | None]) -> dict[int, float | None]:
    return {seed: get(r) for seed, r in runs.items()}


def _known(values: dict[int, float | None]) -> list[float]:
    return [v for v in values.values() if v is not None]


def _range(values: dict[int, float | None], digits: int) -> str:
    known = _known(values)
    return "absent" if not known else f"{min(known):,.{digits}f} to {max(known):,.{digits}f}"


def _mean(values: dict[int, float | None], digits: int) -> str:
    known = _known(values)
    return "absent" if not known else f"{sum(known) / len(known):,.{digits}f}"


def compare(
    first: dict[int, dict[str, Any]], second: dict[int, dict[str, Any]], labels: Sequence[str] = ("first", "second")
) -> str:
    """The Markdown of the comparison, second minus first, over the seeds that completed in both."""
    seeds = sorted(set(first) & set(second))
    if not seeds:
        raise ValueError("the two files have no completed seed in common")
    a = {s: first[s] for s in seeds}
    b = {s: second[s] for s in seeds}
    lines = sorted({name for r in (*a.values(), *b.values()) for name in r.get("line_idle", {})})
    rows: list[tuple[str, str, str, str]] = []

    def diff(get: Callable[[dict[str, Any]], float | None], digits: int, unit: str = "") -> str:
        return difference(paired(_values(a, get), _values(b, get)).estimate, digits, unit)

    def orders(runs: dict[int, dict[str, Any]]) -> str:
        due = sum(r["due"] for r in runs.values())
        completed = sum(r["completed"] for r in runs.values())
        return f"{due:,}, {completed:,} ({_range(_values(runs, lambda r: r['due']), 0)} due on a seed)"

    rows.append(("Orders due, completed", orders(b), orders(a), diff(lambda r: r["completed"], 0)))

    def late(runs: dict[int, dict[str, Any]]) -> str:
        values = _values(runs, lambda r: r["late"])
        return (
            "0 on every seed"
            if not any(_known(values))
            else f"{sum(_known(values)):,.0f} ({_range(values, 0)} on a seed)"
        )

    rows.append(("Late orders (difference: of the late share)", late(b), late(a), diff(_late_share, 4)))

    def yard(runs: dict[int, dict[str, Any]]) -> str:
        trucks = sum(r["yard_wait_count"] for r in runs.values())
        total = sum((r["yard_wait_mean"] or 0.0) * r["yard_wait_count"] for r in runs.values())
        mean = f"{total / trucks:,.0f} s over {trucks:,} trucks" if trucks else "absent"
        return f"{mean}; {_range(_values(runs, lambda r: r['yard_wait_mean']), 0)} s on a seed"

    rows.append(("Yard wait, mean", yard(b), yard(a), diff(lambda r: r["yard_wait_mean"], 1, " s")))

    def largest(runs: dict[int, dict[str, Any]], key: str, unit: str) -> str:
        values = _values(runs, lambda r: r[key])
        known = _known(values)
        return "absent" if not known else f"{max(known):,.0f}{unit}; {_range(values, 0)}{unit} on a seed"

    rows.append(
        (
            "Yard wait, largest",
            largest(b, "yard_wait_max", " s"),
            largest(a, "yard_wait_max", " s"),
            diff(lambda r: r["yard_wait_max"], 0, " s"),
        )
    )

    def stock(runs: dict[int, dict[str, Any]]) -> str:
        values = _values(runs, lambda r: r["rack_occupancy_mean"])
        return f"{_mean(values, 0)}; {_range(values, 0)} on a seed"

    rows.append(("Rack stock, mean (pallets)", stock(b), stock(a), diff(lambda r: r["rack_occupancy_mean"], 0)))
    rows.append(
        (
            "Rack stock, largest (pallets)",
            largest(b, "rack_occupancy_max", ""),
            largest(a, "rack_occupancy_max", ""),
            diff(lambda r: r["rack_occupancy_max"], 0),
        )
    )

    def counts(runs: dict[int, dict[str, Any]], gets: Sequence[Callable[[dict[str, Any]], float | None]]) -> str:
        means = ", ".join(_mean(_values(runs, get), 1) for get in gets)
        return f"{means} ({', '.join(_range(_values(runs, get), 0) for get in gets)})"

    charges = [(lambda k: lambda r: r.get(f"charges_{k}"))(k) for k in FLEETS]
    rows.append(
        (
            "Charges in the window, fleets A, B, C",
            counts(b, charges),
            counts(a, charges),
            ", ".join(diff(get, 1) for get in charges),
        )
    )

    def per_line(key: str) -> list[Callable[[dict[str, Any]], float | None]]:
        return [(lambda n: lambda r: r.get(key, {}).get(n))(name) for name in lines]

    def shares(runs: dict[int, dict[str, Any]], key: str) -> str:
        gets = per_line(key)
        every = [v for get in gets for v in _known(_values(runs, get))]
        span = "absent" if not every else f"{min(every):.2f} to {max(every):.2f} on a line and seed"
        return f"{', '.join(_mean(_values(runs, get), 2) for get in gets)} ({span})"

    names = ", ".join(name.removeprefix("line-") for name in lines)
    for key, label in (("line_idle", "Line idle"), ("pickup_wait", "Line's wait for a pick-up")):
        rows.append(
            (
                f"{label} (share of the window), lines {names}",
                shares(b, key),
                shares(a, key),
                ", ".join(diff(get, 3) for get in per_line(key)),
            )
        )

    def utilisation(runs: dict[int, dict[str, Any]]) -> str:
        return ", ".join(_range(_values(runs, (lambda k: lambda r: r.get(f"utilization_{k}"))(k)), 2) for k in FLEETS)

    rows.append(("Utilisation, fleets A, B, C (least to largest of a seed)", utilisation(b), utilisation(a), ""))

    head = [
        f"Seeds {seed_ranges(seeds)} ({len(seeds)} completed in both); difference: "
        f"{labels[1]} minus {labels[0]}, paired by seed, mean and 95 % t interval",
        "",
        f"| KPI | {labels[1]} | {labels[0]} | Difference [95 % interval] |",
        "|---|---|---|---|",
    ]
    return "\n".join(head + [f"| {kpi} | {x} | {y} | {d} |" for kpi, x, y, d in rows]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first", type=Path, help="the --json file of the baseline")
    parser.add_argument("second", type=Path, help="the --json file compared with it, on the same seeds")
    parser.add_argument("--labels", nargs=2, default=None, help="the two columns' names, first then second")
    args = parser.parse_args(argv)
    labels = args.labels or [args.first.stem, args.second.stem]
    try:
        text = compare(read(args.first), read(args.second), labels)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
