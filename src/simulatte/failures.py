"""Typed failures of a run.

A model that reaches a state it cannot continue from (a decision that breaks a rule, a deadlock no policy resolves,
a battery drained below zero, an instant that never settles) ends the run with :func:`fail`, which raises a
:class:`RunFailure` carrying the kind of the failure and a :class:`Diagnosis` of the state that caused it.

A failure raised inside a SimPy process reaches :meth:`Environment.run <simulatte.environment.Environment.run>` as
a copy: SimPy re-raises a failed process as ``type(exc)(*exc.args)``. Every attribute of a :class:`RunFailure` is
rebuilt from its ``args``, so the copy has the same kind, message and diagnosis; ``__cause__`` links it to the
original.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, Literal, NoReturn, cast, get_args

from simulatte._wire import FrozenMap, Wire, freeze, wire_time

if TYPE_CHECKING:  # pragma: no cover
    from simulatte.environment import Environment

__all__ = ["FAILURE_KINDS", "Diagnosis", "FailureKind", "RunFailure", "fail"]

FailureKind = Literal["invalid_decision", "deadlock", "battery_depleted", "stalled"]
"""What ended the run: a decision that breaks a rule, an unresolved deadlock, a drained battery, or an instant at
which settling never ends."""

FAILURE_KINDS: Final[tuple[str, ...]] = get_args(FailureKind)
"""The failure kinds, in the order of :data:`FailureKind`."""


@dataclass(frozen=True, slots=True)
class Diagnosis:
    """The state of the run that a failure reports.

    `time` is the failure instant. `vehicles`, `missions` and `positions` are the ids involved. `held` and
    `requested` pair each vehicle involved, in id order, with the ids of the resources it holds or asks for. For an
    ``invalid_decision``, `slot` names the decision slot, `inputs` the view's inputs relevant to the decision,
    `decision` the decision and `rule` the rule it breaks. `detail` holds anything else the detector knows (battery
    levels, settle passes).

    Every field is checked and normalised at construction, so a diagnosis that exists always serialises: `time`
    becomes a ``float`` (`TypeError` for a non-number, `ValueError` for NaN), sequences of ids become tuples of
    ``str``, and `inputs` and `detail` become canonical wire maps. Anything else raises `TypeError` naming the field.
    """

    time: float
    vehicles: tuple[str, ...] = ()
    missions: tuple[str, ...] = ()
    positions: tuple[str, ...] = ()
    held: tuple[tuple[str, tuple[str, ...]], ...] = ()
    requested: tuple[tuple[str, tuple[str, ...]], ...] = ()
    slot: str | None = None
    inputs: FrozenMap | None = None
    decision: str | None = None
    rule: str | None = None
    detail: FrozenMap | None = None

    def __post_init__(self) -> None:
        normalise = object.__setattr__
        normalise(self, "time", wire_time(self.time))
        for name in ("vehicles", "missions", "positions"):
            normalise(self, name, _ids(getattr(self, name), name))
        for name in ("held", "requested"):
            pairs = _frozen(getattr(self, name), name)
            if type(pairs) is not tuple or not all(
                type(pair) is tuple and len(pair) == 2 and type(pair[0]) is str and _is_ids(pair[1]) for pair in pairs
            ):
                raise TypeError(f"Diagnosis.{name} must be a sequence of (vehicle id, resource ids) pairs")
            normalise(self, name, pairs)
        for name in ("slot", "decision", "rule"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, str):
                    raise TypeError(f"Diagnosis.{name} must be a str or None, got {type(value).__name__}")
                normalise(self, name, freeze(value))
        for name in ("inputs", "detail"):
            value = getattr(self, name)
            if value is not None:
                frozen = _frozen(value, name)
                if type(frozen) is not FrozenMap:
                    raise TypeError(f"Diagnosis.{name} must be a map with str keys, got {type(value).__name__}")
                normalise(self, name, frozen)

    def to_dict(self) -> dict[str, Any]:
        """Every field as plain JSON data (lists for tuples, dicts for maps), keys sorted at every level."""
        return {
            "decision": self.decision,
            "detail": _plain(self.detail),
            "held": [[vehicle, list(resources)] for vehicle, resources in self.held],
            "inputs": _plain(self.inputs),
            "missions": list(self.missions),
            "positions": list(self.positions),
            "requested": [[vehicle, list(resources)] for vehicle, resources in self.requested],
            "rule": self.rule,
            "slot": self.slot,
            "time": self.time,
            "vehicles": list(self.vehicles),
        }


def _frozen(value: object, name: str) -> Wire:
    try:
        return freeze(value)
    except (TypeError, OverflowError) as error:
        raise TypeError(f"Diagnosis.{name} is not wire data: {error}") from error


def _is_ids(value: Wire) -> bool:
    return type(value) is tuple and all(type(item) is str for item in value)


def _ids(value: object, name: str) -> tuple[str, ...]:
    frozen = None if isinstance(value, str) else _frozen(value, name)  # a str is not a sequence of ids
    if not _is_ids(frozen):
        raise TypeError(f"Diagnosis.{name} must be a sequence of str ids")
    return cast("tuple[str, ...]", frozen)


def _plain(value: Wire) -> Any:
    if isinstance(value, Mapping):
        return {key: _plain(value[key]) for key in sorted(value)}
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    return value


class RunFailure(Exception):
    """The run failed: `kind` says how, `message` says what happened, `diagnosis` holds the state involved.

    ``args == (kind, message, diagnosis)``, and the attributes are read from them, so the copy SimPy makes when it
    re-raises a failed process is an equal failure. Raises `ValueError` for a kind that is not one of
    :data:`FailureKind`. Models raise it through :func:`fail`.

    A failure raised without :func:`fail` is reported only when it reaches the environment's step (or
    ``Environment.run``): until then :attr:`Environment.failure <simulatte.environment.Environment.failure>` is None,
    so the cleanup code it passes on its way out (the ``finally`` blocks of the processes it fails) runs as for any
    other error, and cannot leave the model as it was at the failure. ``fail`` reports it before raising it.
    """

    kind: FailureKind
    message: str
    diagnosis: Diagnosis

    def __init__(self, kind: FailureKind, message: str, diagnosis: Diagnosis) -> None:
        if kind not in FAILURE_KINDS:
            raise ValueError(f"unknown failure kind {kind!r}; expected one of {list(FAILURE_KINDS)}")
        super().__init__(kind, message, diagnosis)
        self.kind = kind
        self.message = message
        self.diagnosis = diagnosis

    def __str__(self) -> str:
        return f"{self.kind}: {self.message}"


def fail(env: Environment, kind: FailureKind, message: str, diagnosis: Diagnosis) -> NoReturn:
    """End the run with a :class:`RunFailure`.

    Marks the run of `env` as failed (trace recorders then report the outcome ``failed``), emits ``run.failed`` with
    the diagnosis when a subscriber wants it, then raises the failure. This function never returns.

    Args:
        env: The environment whose run fails.
        kind: ``"invalid_decision"``, ``"deadlock"``, ``"battery_depleted"`` or ``"stalled"``.
        message: What happened, for a person.
        diagnosis: The instant and the vehicles, missions, positions and resources involved.

    Raises:
        RunFailure: Always.
    """
    failure = RunFailure(kind, message, diagnosis)
    env._report_failure(failure)
    raise failure
