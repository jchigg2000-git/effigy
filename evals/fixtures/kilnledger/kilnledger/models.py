"""What a firing is made of: a kiln, a program of ramp segments, and the
shelves members rent in it."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Atmosphere(Enum):
    OXIDATION = "ox"
    REDUCTION = "red"
    SODA = "soda"


class FiringKind(Enum):
    BISQUE = "bisque"
    GLAZE = "glaze"
    LUSTRE = "lustre"


@dataclass(frozen=True)
class Kiln:
    """One of the co-op's kilns. `shelf_count` is full shelves; half shelves
    are booked as 0.5."""

    kiln_code: str
    shelf_count: int
    max_temp_c: int
    kwh_per_hour_at_full: float
    gas_fired: bool = False


@dataclass(frozen=True)
class RampSegment:
    """Climb (or fall) at `rate_c_per_hour` to `target_c`, then hold."""

    rate_c_per_hour: float
    target_c: int
    hold_minutes: int = 0

    def hours_from(self, start_c: float) -> float:
        climb = abs(self.target_c - start_c) / self.rate_c_per_hour
        return climb + self.hold_minutes / 60


@dataclass(frozen=True)
class ShelfBooking:
    member_no: int
    shelves: float
    glaze_batch: str | None = None
    note: str = ""


@dataclass
class Firing:
    firing_no: int
    kiln_code: str
    kind: FiringKind
    atmosphere: Atmosphere
    target_cone: str
    started_at: datetime
    segments: list[RampSegment] = field(default_factory=list)
    bookings: list[ShelfBooking] = field(default_factory=list)
    witness_cone_bent: bool | None = None
    loaded_by: str = ""

    @property
    def shelves_booked(self) -> float:
        return sum(b.shelves for b in self.bookings)

    @property
    def peak_c(self) -> int:
        return max((s.target_c for s in self.segments), default=0)
