"""Motion arithmetic the tests check the library's with: the position and the speed along an arc profile, the profile of
an arc entered and left at rest, and the evaluation of a ``piecewise`` motion description."""

from __future__ import annotations

import math
from typing import TypeGuard

from simulatte.intralogistics.kinematics import ArcProfile, Kinematics, arc_profile
from simulatte.intralogistics.speed import MotionDescription


def rest_to_rest(length: float, cap: float, kin: Kinematics) -> ArcProfile:
    """The profile of an arc entered and left at rest."""
    return arc_profile(0.0, 0.0, cap, length, kin)


def position(profile: ArcProfile, t: float) -> float:
    """Distance covered at elapsed time `t`, which must lie in ``[0, duration]``."""
    _check_time(profile, t)
    if t >= profile.duration:
        return profile.length
    covered, v, accel, tau = _locate(profile, t)
    return covered + v * tau + 0.5 * accel * tau * tau


def speed(profile: ArcProfile, t: float) -> float:
    """Speed at elapsed time `t`, which must lie in ``[0, duration]``."""
    _check_time(profile, t)
    if t >= profile.duration:
        return profile.v_out
    _, v, accel, tau = _locate(profile, t)
    return max(0.0, v + accel * tau)


def _locate(profile: ArcProfile, t: float) -> tuple[float, float, float, float]:
    """(distance, speed, acceleration, elapsed) at the start of the phase holding `t`; needs ``t < duration``."""
    covered, v = 0.0, profile.v_in
    for duration, accel in profile.phases[:-1]:
        if t <= duration:
            return covered, v, accel, t
        covered += v * duration + 0.5 * accel * duration * duration
        v = max(0.0, v + accel * duration)
        t -= duration
    duration, accel = profile.phases[-1]
    return covered, v, accel, min(t, duration)  # rounding may leave t a little past the last phase


def _check_time(profile: ArcProfile, t: float) -> None:
    if t < 0 or t > profile.duration:
        raise ValueError(f"time {t} is outside the profile [0, {profile.duration}]")


def motion_fraction(
    description: MotionDescription, duration: float, elapsed: float, *, t_start: float = 0.0
) -> float | None:
    """The position fraction of a ``piecewise`` description `elapsed` seconds into a motion of `duration` seconds.

    `elapsed` is clamped to ``[0, duration]``. Returns ``None`` for any other curve and for an invalid
    description: no phase, a duration that is not positive and finite, durations that do not sum to
    `duration` (within the tolerance of ``keyframes``, which depends on the event times), a speed below -1e-9 at
    a phase boundary, an integrated distance that differs from ``distance`` by more than
    ``max(1e-9, 1e-9 * distance)``, or a ``distance`` that is not positive and finite. A caller that has the event
    times passes ``duration = t_end - t_start`` and `t_start`, so that the tolerance is the one Studio computes.
    Speeds are floored at zero between phases, as :class:`ArcProfile` does. A number beyond the float range (a huge
    integer read from JSON) makes the description invalid.
    """
    if description.get("curve") != "piecewise" or not _finite(duration) or duration < 0:
        return None
    v0, phases, distance = description.get("v0"), description.get("phases"), description.get("distance")
    if (
        not _is_number(v0)
        or not _is_number(distance)
        or not isinstance(phases, list | tuple)
        or not phases
        or not _finite(v0)
        or not _finite(distance)
        or v0 < -1e-9
        or distance <= 0
    ):
        return None
    parsed: list[tuple[float, float]] = []
    for phase in phases:
        if not isinstance(phase, list | tuple) or len(phase) != 2 or not all(_is_number(x) for x in phase):
            return None
        length, accel = phase
        if not (_finite(length) and length > 0 and _finite(accel)):
            return None
        parsed.append((float(length), float(accel)))
    # The tolerance of ``keyframes`` and of Studio: eight ulps of the larger absolute event time, at least 1e-12.
    try:
        magnitude = max(abs(t_start), abs(t_start + duration), 5e-324)
        tolerance = max(1e-12, 8 * math.ldexp(1.0, math.frexp(magnitude)[1] - 1 - 52))
    except OverflowError:  # a start time beyond the float range
        return None
    if abs(sum(length for length, _ in parsed) - duration) > tolerance:
        return None
    t = min(max(elapsed, 0.0), duration)
    covered, speed, position = 0.0, float(v0), None
    for length, accel in parsed:
        if position is None and t <= length:
            position = covered + speed * t + 0.5 * accel * t * t
        covered += speed * length + 0.5 * accel * length * length
        speed += accel * length
        if speed < -1e-9:
            return None
        speed = max(0.0, speed)
        t -= length
    if abs(covered - distance) > max(1e-9, 1e-9 * distance):
        return None
    return min(1.0, max(0.0, (covered if position is None else position) / distance))


def _is_number(value: object) -> TypeGuard[float]:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _finite(value: float) -> bool:
    """``math.isfinite``, false rather than `OverflowError` for an integer beyond the float range."""
    try:
        return math.isfinite(value)
    except OverflowError:
        return False
