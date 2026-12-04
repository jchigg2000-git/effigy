"""The ledger: firings that happened, and what each member owes for them.

A firing costs its energy plus a wear levy per shelf. Members split the
energy by shelf share; a load that came out under-fired (the witness cone did
not bend) is charged at half, and the other half comes out of the kiln fund.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import date

from .models import Firing, Kiln
from .schedule import energy_kwh, total_hours

PENCE_PER_KWH = 31
GAS_SURCHARGE = 1.35
WEAR_LEVY_PENCE_PER_SHELF = 220
UNDERFIRED_SHARE = 0.5

_SCHEMA = """
CREATE TABLE IF NOT EXISTS firings (
    firing_no     INTEGER PRIMARY KEY,
    kiln_code     TEXT NOT NULL,
    kind          TEXT NOT NULL,
    target_cone   TEXT NOT NULL,
    started_on    TEXT NOT NULL,
    hours         REAL NOT NULL,
    est_kwh       REAL NOT NULL,
    cone_bent     INTEGER,
    loaded_by     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shelf_charges (
    firing_no     INTEGER NOT NULL REFERENCES firings(firing_no),
    member_no     INTEGER NOT NULL,
    shelves       REAL NOT NULL,
    glaze_batch   TEXT,
    charge_pence  INTEGER NOT NULL,
    PRIMARY KEY (firing_no, member_no, glaze_batch)
);
CREATE TABLE IF NOT EXISTS kiln_fund (
    firing_no     INTEGER NOT NULL REFERENCES firings(firing_no),
    pence         INTEGER NOT NULL,
    reason        TEXT NOT NULL
);
"""


class DuplicateFiring(Exception):
    pass


def firing_cost_pence(firing: Firing, kiln: Kiln) -> int:
    energy = energy_kwh(firing, kiln) * PENCE_PER_KWH
    if kiln.gas_fired:
        energy *= GAS_SURCHARGE
    return round(energy + firing.shelves_booked * WEAR_LEVY_PENCE_PER_SHELF)


def split_charges(firing: Firing, kiln: Kiln) -> tuple[dict[tuple[int, str | None], int], int]:
    """Charges keyed by (member, glaze batch), and what the kiln fund absorbs.

    Rounding always favours the member; the fund takes the odd pence."""
    total = firing_cost_pence(firing, kiln)
    booked = firing.shelves_booked
    if booked == 0:
        return {}, total
    payable = total * UNDERFIRED_SHARE if firing.witness_cone_bent is False else total
    charges: dict[tuple[int, str | None], int] = defaultdict(int)
    for booking in firing.bookings:
        charges[booking.member_no, booking.glaze_batch] += int(payable * booking.shelves / booked)
    return dict(charges), total - sum(charges.values())


class Ledger:
    def __init__(self, path: str = "kilnledger.sqlite3"):
        self._db = sqlite3.connect(path)
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    def post_firing(self, firing: Firing, kiln: Kiln) -> int:
        """Record a finished firing and its charges. Returns the total charged
        to members, in pence."""
        charges, fund = split_charges(firing, kiln)
        try:
            with self._db:
                self._db.execute(
                    "INSERT INTO firings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (firing.firing_no, firing.kiln_code, firing.kind.value, firing.target_cone,
                     firing.started_at.date().isoformat(), round(total_hours(firing.segments), 2),
                     energy_kwh(firing, kiln), firing.witness_cone_bent, firing.loaded_by))
                self._db.executemany(
                    "INSERT INTO shelf_charges VALUES (?, ?, ?, ?, ?)",
                    [(firing.firing_no, member, sum(b.shelves for b in firing.bookings
                                                    if (b.member_no, b.glaze_batch) == (member, batch)),
                      batch, pence)
                     for (member, batch), pence in charges.items()])
                if fund:
                    reason = "under-fired load" if firing.witness_cone_bent is False else "rounding"
                    self._db.execute("INSERT INTO kiln_fund VALUES (?, ?, ?)",
                                     (firing.firing_no, fund, reason))
        except sqlite3.IntegrityError:
            raise DuplicateFiring(f"firing {firing.firing_no:04d} is already in the ledger") from None
        return sum(charges.values())

    def member_statement(self, member_no: int, since: date) -> list[tuple[int, str, float, int]]:
        """(firing, date, shelves, pence) for one member, oldest first."""
        return self._db.execute(
            """SELECT f.firing_no, f.started_on, SUM(c.shelves), SUM(c.charge_pence)
                 FROM shelf_charges c JOIN firings f USING (firing_no)
                WHERE c.member_no = ? AND f.started_on >= ?
                GROUP BY f.firing_no ORDER BY f.started_on""",
            (member_no, since.isoformat())).fetchall()

    def kiln_fund_drawn(self, since: date) -> int:
        row = self._db.execute(
            """SELECT COALESCE(SUM(k.pence), 0) FROM kiln_fund k JOIN firings f USING (firing_no)
                WHERE f.started_on >= ?""", (since.isoformat(),)).fetchone()
        return int(row[0])

    def batch_failures(self, glaze_batch: str) -> list[int]:
        """Firings where this glaze batch sat in an under-fired load: the
        glaze committee asks before blaming the recipe."""
        rows = self._db.execute(
            """SELECT DISTINCT f.firing_no FROM shelf_charges c JOIN firings f USING (firing_no)
                WHERE c.glaze_batch = ? AND f.cone_bent = 0 ORDER BY f.firing_no""",
            (glaze_batch,)).fetchall()
        return [r[0] for r in rows]
