"""Generate ``malformed.json``: small hand-made traces that both trace readers refuse, for one reason each.

The file maps a group to the traces in it, each a base64 string under the name of its damage: ``accepted`` is read
whole, ``open`` is refused when it is opened, ``read`` opens and is refused when its events are read. The Python tests
(``tests/core/test_trace_reader.py``) and the TypeScript ones (``studio/packages/trace/test/records.test.ts``) run
through all of it, so a rule added here is a rule of both readers.
"""

from __future__ import annotations

import base64
import io
import json
import zlib
from pathlib import Path
from typing import Any

from simulatte._wire import pack
from simulatte.kpi import KPI, RECORDED_FIELDS
from simulatte.trace import RecordType
from simulatte.trace.format import TRAILER, write_preamble, write_record

MALFORMED = Path(__file__).with_name("malformed.json")
NAN = float("nan")
STATE: Any = {"cell": {"$kind": "cell", "value": 0, "values": ("a", "b"), "map": {"x": 1.0}}}
RULES = {"interpolation": "linear", "missing": "hold"}


def trace_bytes(
    *,
    state: Any = STATE,
    start: Any = (0.0, -1),
    event: Any = (0, 0, "test.record", 1.0, {}, ()),
    kpis: tuple[Any, ...] = (),
    entry_changes: Any = None,
    footer_changes: Any = None,
) -> bytes:
    """A complete trace with one chunk holding `event`. The chunk is stored, not compressed: zlib builds differ in
    the compressed bytes."""
    cursor = (event[3], event[0])
    bounds: Any = {"first": cursor, "last": cursor, "t_start": event[3], "t_end": event[3], "epoch": 0}
    header: Any = {
        "features": {"required": ["wire-v1", "deltas-v1", "chunks-zlib"]},
        "level": "full",
        "manifest": {},
        "catalog": {},
        "kinds": {},
    }
    out = io.BytesIO()
    write_preamble(out)
    write_record(out, RecordType.HEADER, pack(header))
    write_record(out, RecordType.INITIAL, pack({"state": state, "cursor": start, "manifest": {}}))
    for record in kpis:
        write_record(out, RecordType.KPI, pack(record))
    offset = out.tell()
    chunk = zlib.compress(pack({**bounds, "snapshot": state, "events": (event,)}), 0)
    length = write_record(out, RecordType.CHUNK, chunk)
    entry = {**bounds, "offset": offset, "length": length, **(entry_changes or {})}
    write_record(out, RecordType.INDEX, pack(entry))
    footer: Any = {
        "index": [entry],
        "epochs": [12],
        "outcome": "completed",
        "cursor": cursor,
        "manifest": None,
        "fingerprint": {"digest": None, "kpis": {}},
        **(footer_changes or {}),
    }
    at = out.tell()
    write_record(out, RecordType.FOOTER, pack(footer))
    out.write(TRAILER.pack(at, b"SIMTEND\0"))
    return out.getvalue()


def _event(*deltas: Any) -> dict[str, Any]:
    return {"event": (0, 0, "test.record", 1.0, {}, deltas)}


def _kpi(*records: Any) -> dict[str, Any]:
    return {"kpis": records}


def _declared(**changes: Any) -> dict[str, Any]:
    kpi = KPI("x", unit="time", kind=("series",))
    return {"declarations": {"scope/x": {name: getattr(kpi, name) for name in RECORDED_FIELDS} | changes}}


def _display(rules: Any) -> dict[str, Any]:
    return {"series_display": {"scope/x": rules}}


CASES: dict[str, dict[str, dict[str, Any]]] = {
    "accepted": {
        "well_formed": {
            **_event(("set", "cell", "value", 7)),
            **_kpi(
                {**_declared(), **_display(RULES), "samples": ((0, 1.0, "scope/x", NAN),), "scalars": {"cell/x": 1.0}}
            ),
        },
    },
    "open": {
        # A NaN footer time would hide a recorded event, and CPython and PyPy order NaN event times differently.
        "nan_initial_time": {"start": (NAN, -1)},
        "nan_footer_time": {"footer_changes": {"cursor": (NAN, 0)}},
        "nan_event_time": {"event": (0, 0, "test.record", NAN, {}, ())},
        "nan_index_first": {"entry_changes": {"first": (NAN, 0)}},
        "nan_index_t_start": {"entry_changes": {"t_start": NAN}},
        "nan_sample_time": _kpi({"samples": ((0, NAN, "cell/kpi", 1.0),)}),
        "kpi_not_a_map": _kpi((1, 2)),
        "kpi_scalars_not_a_map": _kpi({"scalars": (1,)}),
        "scalar_not_a_number": _kpi({"scalars": {"cell/x": "1"}}),
        "samples_out_of_order": _kpi({"samples": ((1, 1.0, "cell/kpi", 1.0), (0, 1.0, "cell/kpi", 2.0))}),
        "samples_out_of_order_across_records": _kpi(
            {"samples": ((0, 1.0, "cell/kpi", 1.0),)}, {"samples": ((0, 1.0, "cell/kpi", 2.0),)}
        ),
        "kpi_samples_not_an_array": _kpi({"samples": {"a": 1}}),
        "kpi_key_not_a_string": _kpi({"samples": ((0, 1.0, 5, 1.0),)}),
        "kpi_value_not_a_number": _kpi({"samples": ((0, 1.0, "cell/kpi", "1"),)}),
        "declarations_not_a_map": _kpi({"declarations": ()}),
        "declaration_not_a_map": _kpi({"declarations": {"scope/x": ()}}),
        "declaration_without_fields": _kpi({"declarations": {"scope/x": {}}}),
        "declaration_repeated": _kpi(_declared(), _declared()),
        "declaration_other_name": _kpi(_declared(name="wrong")),
        "declaration_empty_name": _kpi(_declared(name="")),
        "declaration_name_with_slash": _kpi(_declared(name="a/b")),
        "declaration_name_with_nul": _kpi(_declared(name="a\0b")),
        "declaration_number_unit": _kpi(_declared(unit=4)),
        "declaration_null_description": _kpi(_declared(description=None)),
        "declaration_boolean_observation": _kpi(_declared(observation=False)),
        "declaration_array_aggregation": _kpi(_declared(aggregation=())),
        "declaration_empty_kind": _kpi(_declared(kind=())),
        "declaration_kind_a_map": _kpi(_declared(kind={"scalar": None})),
        "declaration_repeated_kind": _kpi(_declared(kind=("series", "series"))),
        "declaration_unknown_kind": _kpi(_declared(kind=("bad",))),
        "declaration_unknown_cohort": _kpi(_declared(cohort="unknown")),
        "declaration_unknown_clip": _kpi(_declared(clip="unknown")),
        "declaration_unknown_censoring": _kpi(_declared(censoring="unknown")),
        "declaration_number_ema_reset": _kpi(_declared(ema_reset=1)),
        "declaration_string_empty": _kpi(_declared(empty="zero")),
        "declaration_unknown_field": _kpi(_declared(extra="unknown")),
        "display_of_a_scalar": _kpi({**_declared(kind=("scalar",)), **_display(RULES)}),
        "display_undeclared": _kpi(_display(RULES)),
        "display_repeated": _kpi({**_declared(), **_display(RULES)}, _display(RULES)),
        "display_not_a_map": _kpi({**_declared(), **_display(("linear", "hold"))}),
        "display_without_missing": _kpi({**_declared(), **_display({"interpolation": "linear"})}),
        "display_unknown_field": _kpi({**_declared(), **_display({**RULES, "extra": True})}),
        "display_unknown_interpolation": _kpi({**_declared(), **_display({**RULES, "interpolation": "cubic"})}),
        "display_unknown_missing": _kpi({**_declared(), **_display({**RULES, "missing": "zero"})}),
    },
    "read": {
        "remove_on_string": {
            "state": {"cell": {"$kind": "cell", "values": "ab"}},
            **_event(("remove", "cell", "values", "a")),
        },
        "create_with_array_state": _event(("create", "new", "cell", ())),
        "create_with_number_kind": _event(("create", "new", 42, {})),
        "event_type_not_a_string": {"event": (0, 0, None, 1.0, {}, ())},
        "event_ordinal_not_an_integer": {"event": (0, "0", "test.record", 1.0, {}, ())},
        "event_deltas_not_an_array": {"event": (0, 0, "test.record", 1.0, {}, {"a": 1})},
        "event_operation_not_an_array": _event("set"),
    },
}


def encoded() -> str:
    """The text of ``malformed.json``."""
    document = {
        group: {name: base64.b64encode(trace_bytes(**changes)).decode() for name, changes in cases.items()}
        for group, cases in CASES.items()
    }
    return json.dumps(document, indent=2) + "\n"


if __name__ == "__main__":
    MALFORMED.write_text(encoded())
