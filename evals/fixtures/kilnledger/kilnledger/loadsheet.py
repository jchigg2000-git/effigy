"""Read a KLS load sheet, the text file the kiln shed laptop writes when a
load is signed off.

    KLS 2
    firing: 0412  kiln: BERTHA  kind: glaze  atm: red  cone: 10
    start: 2025-03-14T07:30  loader: RHY
    ramp: 55 > 120 / 30
    ramp: 140 > 600
    ramp: 60 > 1300 / 20
    shelf: 117 x 1.5 batch=TENMOKU-7
    shelf: 203 x 0.5 "tall jars, keep off the bag wall"
    end

A ramp line is `rate > target / hold minutes`; the hold is optional. A shelf
line is `member x shelves`, then an optional glaze batch and an optional note
in double quotes.
"""

from __future__ import annotations

import re
from datetime import datetime

from .models import Atmosphere, Firing, FiringKind, RampSegment, ShelfBooking

SUPPORTED_VERSIONS = (1, 2)

_PAIR_RE = re.compile(r"(\w+):\s*(\S+)")
_RAMP_RE = re.compile(r"ramp:\s*(\d+(?:\.\d+)?)\s*>\s*(\d+)(?:\s*/\s*(\d+))?\s*$")
_SHELF_RE = re.compile(
    r'shelf:\s*(\d+)\s*x\s*(\d+(?:\.5)?)(?:\s+batch=(\S+))?(?:\s+"([^"]*)")?\s*$')


class LoadSheetError(ValueError):
    def __init__(self, line_no: int, message: str):
        super().__init__(f"load sheet line {line_no}: {message}")
        self.line_no = line_no


def parse_load_sheet(text: str) -> Firing:
    lines = [(n, raw.strip()) for n, raw in enumerate(text.splitlines(), 1)]
    lines = [(n, line) for n, line in lines if line and not line.startswith(";")]
    if not lines:
        raise LoadSheetError(1, "the sheet is empty")

    first_no, first = lines[0]
    magic, _, version = first.partition(" ")
    if magic != "KLS" or not version.isdigit() or int(version) not in SUPPORTED_VERSIONS:
        raise LoadSheetError(first_no, "not a KLS 1 or KLS 2 load sheet")

    header: dict[str, str] = {}
    segments: list[RampSegment] = []
    bookings: list[ShelfBooking] = []
    ended = False
    for line_no, line in lines[1:]:
        if ended:
            raise LoadSheetError(line_no, "text after the end line")
        if line == "end":
            ended = True
        elif line.startswith("ramp:"):
            m = _RAMP_RE.match(line)
            if not m:
                raise LoadSheetError(line_no, "a ramp is written `rate > target / hold`")
            segments.append(RampSegment(float(m[1]), int(m[2]), int(m[3] or 0)))
        elif line.startswith("shelf:"):
            m = _SHELF_RE.match(line)
            if not m:
                raise LoadSheetError(line_no, "a shelf is written `member x shelves`")
            if int(version) == 1 and m[3]:
                raise LoadSheetError(line_no, "glaze batches need a KLS 2 sheet")
            bookings.append(ShelfBooking(int(m[1]), float(m[2]), m[3], m[4] or ""))
        else:
            pairs = _PAIR_RE.findall(line)
            if not pairs:
                raise LoadSheetError(line_no, f"cannot read {line!r}")
            header.update(pairs)
    if not ended:
        raise LoadSheetError(lines[-1][0], "the sheet has no end line; was the load signed off?")

    missing = [k for k in ("firing", "kiln", "kind", "atm", "cone", "start") if k not in header]
    if missing:
        raise LoadSheetError(first_no, f"header is missing {', '.join(missing)}")
    try:
        return Firing(
            firing_no=int(header["firing"]),
            kiln_code=header["kiln"].upper(),
            kind=FiringKind(header["kind"]),
            atmosphere=Atmosphere(header["atm"]),
            target_cone=header["cone"],
            started_at=datetime.fromisoformat(header["start"]),
            segments=segments,
            bookings=bookings,
            loaded_by=header.get("loader", ""),
        )
    except ValueError as e:
        raise LoadSheetError(first_no, f"bad header value: {e}") from None
