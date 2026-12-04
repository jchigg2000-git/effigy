"""`kilnledger` command line: check a load sheet, post a firing, print a statement."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .ledger import DuplicateFiring, Ledger, firing_cost_pence
from .loadsheet import LoadSheetError, parse_load_sheet
from .models import Kiln
from .schedule import ProgramError, check_program, energy_kwh, total_hours

# The shed's three kilns. BERTHA is the gas kiln; the other two are electric.
KILNS = {
    "BERTHA": Kiln("BERTHA", shelf_count=12, max_temp_c=1320, kwh_per_hour_at_full=38.0, gas_fired=True),
    "WREN": Kiln("WREN", shelf_count=4, max_temp_c=1260, kwh_per_hour_at_full=6.5),
    "OLD-NO-2": Kiln("OLD-NO-2", shelf_count=6, max_temp_c=1240, kwh_per_hour_at_full=9.0),
}


def _pounds(pence: int) -> str:
    return f"£{pence / 100:,.2f}"


def _load(path: Path):
    try:
        firing = parse_load_sheet(path.read_text(encoding="utf-8"))
    except LoadSheetError as e:
        raise SystemExit(f"{path.name}: {e}") from None
    kiln = KILNS.get(firing.kiln_code)
    if kiln is None:
        raise SystemExit(f"{path.name}: the shed has no kiln called {firing.kiln_code}")
    return firing, kiln


def _check(a: argparse.Namespace) -> int:
    firing, kiln = _load(a.sheet)
    try:
        warnings = check_program(firing, kiln)
    except ProgramError as e:
        print(f"DO NOT FIRE {firing.firing_no:04d}: {e}", file=sys.stderr)
        return 2
    for w in warnings:
        print(f"warning: {w}")
    print(f"firing {firing.firing_no:04d} in {kiln.kiln_code}: {total_hours(firing.segments):.1f} hours, "
          f"about {energy_kwh(firing, kiln):.0f} kWh, {_pounds(firing_cost_pence(firing, kiln))} "
          f"across {firing.shelves_booked:g} shelves")
    return 0


def _post(a: argparse.Namespace) -> int:
    firing, kiln = _load(a.sheet)
    firing.witness_cone_bent = not a.underfired
    try:
        check_program(firing, kiln)
    except ProgramError as e:
        print(f"posting anyway, the kiln has already been fired: {e}", file=sys.stderr)
    ledger = Ledger(a.ledger)
    try:
        charged = ledger.post_firing(firing, kiln)
    except DuplicateFiring as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        ledger.close()
    print(f"posted firing {firing.firing_no:04d}: {_pounds(charged)} charged to "
          f"{len({b.member_no for b in firing.bookings})} members")
    return 0


def _statement(a: argparse.Namespace) -> int:
    ledger = Ledger(a.ledger)
    try:
        rows = ledger.member_statement(a.member, a.since)
    finally:
        ledger.close()
    if not rows:
        print(f"member {a.member} has no firings since {a.since}")
        return 0
    for firing_no, started_on, shelves, pence in rows:
        print(f"{started_on}  firing {firing_no:04d}  {shelves:>4g} shelves  {_pounds(pence):>9}")
    print(f"{'total':>38}  {_pounds(sum(r[3] for r in rows)):>9}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kilnledger")
    ap.add_argument("--ledger", default="kilnledger.sqlite3", help="ledger database file")
    sub = ap.add_subparsers(dest="command", required=True)

    c = sub.add_parser("check", help="check a load sheet before the kiln is lit")
    c.add_argument("sheet", type=Path)
    c.set_defaults(fn=_check)

    p = sub.add_parser("post", help="post a finished firing and charge the shelves")
    p.add_argument("sheet", type=Path)
    p.add_argument("--underfired", action="store_true", help="the witness cone did not bend")
    p.set_defaults(fn=_post)

    s = sub.add_parser("statement", help="what one member owes")
    s.add_argument("member", type=int)
    s.add_argument("--since", type=date.fromisoformat, default=date(date.today().year, 1, 1))
    s.set_defaults(fn=_statement)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
