"""Rules a firing program has to pass before the kiln is switched on.

The limits are the co-op's own, written after the 2023 season cracked two
loads of bisque: slow through water smoking and quartz inversion, never past
the kiln's rating, and a glaze load has to reach its cone.
"""

from __future__ import annotations

from .models import Atmosphere, Firing, FiringKind, Kiln, RampSegment

ROOM_C = 20.0
WATER_SMOKE_CEILING_C = 120
WATER_SMOKE_MAX_RATE = 60.0
QUARTZ_LOW_C, QUARTZ_HIGH_C = 550, 600
QUARTZ_MAX_RATE = 100.0
BISQUE_MAX_RATE = 150.0
LUSTRE_CEILING_C = 800

# End temperatures the co-op fires to, at the standard 60 C/hour final ramp.
CONE_END_C = {
    "018": 717, "06": 999, "04": 1060, "1": 1154, "5": 1196, "6": 1222, "9": 1280, "10": 1305,
}
CONE_TOLERANCE_C = 12


class ProgramError(ValueError):
    """The program would damage the load or the kiln."""


def _spans(segments: list[RampSegment]) -> list[tuple[float, RampSegment]]:
    """Each segment paired with the temperature it starts from."""
    out, at = [], ROOM_C
    for seg in segments:
        out.append((at, seg))
        at = float(seg.target_c)
    return out


def _crosses(start_c: float, seg: RampSegment, low: float, high: float) -> bool:
    lo, hi = sorted((start_c, float(seg.target_c)))
    return lo < high and hi > low


def total_hours(segments: list[RampSegment]) -> float:
    return sum(seg.hours_from(start) for start, seg in _spans(segments))


def check_program(firing: Firing, kiln: Kiln) -> list[str]:
    """Raise ProgramError on anything dangerous; return the warnings."""
    if not firing.segments:
        raise ProgramError("a firing needs at least one ramp segment")
    if firing.target_cone not in CONE_END_C:
        raise ProgramError(f"cone {firing.target_cone} is not one the co-op fires to")
    if firing.peak_c > kiln.max_temp_c:
        raise ProgramError(
            f"program peaks at {firing.peak_c} C, kiln {kiln.kiln_code} is rated to {kiln.max_temp_c} C")
    if firing.atmosphere is not Atmosphere.OXIDATION and not kiln.gas_fired:
        raise ProgramError(f"kiln {kiln.kiln_code} is electric: oxidation only")
    if firing.kind is FiringKind.LUSTRE and firing.peak_c > LUSTRE_CEILING_C:
        raise ProgramError(f"a lustre firing must stay under {LUSTRE_CEILING_C} C")

    warnings = []
    for start, seg in _spans(firing.segments):
        if seg.rate_c_per_hour <= 0:
            raise ProgramError("a ramp rate must be above zero")
        rising = seg.target_c > start
        if rising and _crosses(start, seg, ROOM_C, WATER_SMOKE_CEILING_C) \
                and seg.rate_c_per_hour > WATER_SMOKE_MAX_RATE:
            raise ProgramError(
                f"{seg.rate_c_per_hour:g} C/hour through water smoking; the limit is {WATER_SMOKE_MAX_RATE:g}")
        if _crosses(start, seg, QUARTZ_LOW_C, QUARTZ_HIGH_C) and seg.rate_c_per_hour > QUARTZ_MAX_RATE:
            raise ProgramError(
                f"{seg.rate_c_per_hour:g} C/hour through quartz inversion; the limit is {QUARTZ_MAX_RATE:g}")
        if firing.kind is FiringKind.BISQUE and rising and seg.rate_c_per_hour > BISQUE_MAX_RATE:
            warnings.append(f"bisque ramp of {seg.rate_c_per_hour:g} C/hour to {seg.target_c} C is fast")

    short = CONE_END_C[firing.target_cone] - firing.peak_c
    if short > CONE_TOLERANCE_C:
        if firing.kind is FiringKind.GLAZE:
            raise ProgramError(
                f"peak of {firing.peak_c} C is {short} C short of cone {firing.target_cone}")
        warnings.append(f"peak is {short} C under cone {firing.target_cone}")
    if firing.shelves_booked > kiln.shelf_count:
        raise ProgramError(
            f"{firing.shelves_booked:g} shelves booked, kiln {kiln.kiln_code} has {kiln.shelf_count}")
    if firing.shelves_booked < kiln.shelf_count / 2:
        warnings.append("kiln is under half full; consider holding the load for more work")
    return warnings


def energy_kwh(firing: Firing, kiln: Kiln) -> float:
    """A planning estimate, not a meter reading: full draw while climbing,
    40% of it on a hold, nothing on the way down."""
    kwh = 0.0
    for start, seg in _spans(firing.segments):
        if seg.target_c > start:
            kwh += (seg.target_c - start) / seg.rate_c_per_hour * kiln.kwh_per_hour_at_full
        kwh += seg.hold_minutes / 60 * kiln.kwh_per_hour_at_full * 0.4
    return round(kwh, 1)
