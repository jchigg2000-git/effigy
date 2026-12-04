"""`effigy` command line: the blind-edit workspace (app/workspace.py).

    effigy husk SRC -o OUT        husk a source tree
    effigy land OUT               show the diff an edited husk makes on the source
    effigy land OUT --apply       write it
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.workspace import WorkspaceError, default_state, husk_tree, land


def _top(counter: dict, n: int = 12) -> str:
    items = list(counter.items())
    shown = ", ".join(f"{k} {v}" for k, v in items[:n])
    return shown + (f", ... {len(items) - n} more" if len(items) > n else "")


def _husk(a: argparse.Namespace) -> int:
    r = husk_tree(a.src, a.out, a.state, crumb_level=a.crumb, protect=a.protect,
                  spare=a.spare, keep_external_names=a.keep_external_names)
    total = r.files + len(r.refused)
    c, res = r.counts, r.residue
    print(f"husk     {r.out}")
    print(f"state    {r.state}   PRIVATE: re-identifies the source, never send it")
    print(f"key      {r.key_id}")
    print()
    print(f"round trip   {r.files}/{total} files reverse to their source byte for byte"
          + ("" if not r.refused else f"; {len(r.refused)} refused and left out"))
    for rel, why in r.refused.items():
        print(f"  refused    {rel}: {why}")
    print(f"hidden       {c['identifiers']:,} identifiers, {c['literal_lines']:,} literal lines, "
          f"{c['comment_lines']:,} comment lines, {c['path_words']:,} path words, "
          f"{c['in_repo_imports']:,} in-tree import paths")
    if r.not_husked:
        print(f"left out     {sum(r.not_husked.values())} files of other types "
              f"({_top(dict(r.not_husked.most_common()), 8)})")
    print()
    print("still in plain text, measured on the husk:")
    print(f"  identifiers       {len(res['plain_identifiers'])} distinct"
          + (f" ({c['spared_by_caller']} spared by request)" if c["spared_by_caller"] else "")
          + f": {_top(res['plain_identifiers'])}")
    print(f"  external imports  {len(res['external_imports'])}: {_top(res['external_imports'], 8)}")
    print(f"  tool directives   {len(res['tool_directives'])}"
          + (f": {_top(res['tool_directives'], 4)}" if res["tool_directives"] else ""))
    print(f"  numbers, 5+ digits {len(res['long_numbers'])}"
          + (f": {_top(res['long_numbers'], 8)}" if res["long_numbers"] else ""))
    print("  and all numbers, operators and structure. Structure alone identifies a")
    print("  problem domain above chance (LIMITATIONS.md §2.0.2): this hides the")
    print("  vocabulary, not the architecture.")
    return 1 if r.refused else 0


def _land(a: argparse.Namespace) -> int:
    r = land(a.out, a.state, a.into, apply=a.apply, delete=a.delete)
    diff = r.diff()
    if diff:
        print(diff, flush=True)
    kinds = [c.kind for c in r.changes]
    summary = (f"{kinds.count('modify')} modified, {kinds.count('add')} added, "
               f"{kinds.count('delete')} deleted, {len(r.conflicts)} conflicts"
               + (f", {len(r.refused)} refused" if r.refused else ""))
    err = sys.stderr
    for path, why in r.conflicts.items():
        print(f"conflict  {path}: {why}", file=err)
    for path, why in r.refused.items():
        print(f"refused   {path}: {why}", file=err)
    if r.ignored:
        print(f"ignored   {len(r.ignored)} files of unsupported types in the husk", file=err)
    if not r.changes and not r.conflicts and not r.refused:
        print("nothing to land: the husk is unchanged", file=err)
    elif r.applied:
        held = (f"; {r.deletes_held} deletions held back (pass --delete)" if r.deletes_held else "")
        print(f"applied to {r.source_root}: {summary}{held}", file=err)
    else:
        print(f"dry run against {r.source_root}: {summary}. Pass --apply to write.", file=err)
    return 1 if r.conflicts or r.refused else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="effigy",
        description="Husk a source tree, let a model edit the husk, land its edits on the source.")
    sub = ap.add_subparsers(dest="command", required=True)

    h = sub.add_parser("husk", help="husk a source tree into a new directory")
    h.add_argument("src", type=Path)
    h.add_argument("-o", "--out", type=Path, required=True, help="husk directory to create")
    h.add_argument("--state", type=Path,
                   help="private state directory (default: OUT.effigy-state, beside the husk)")
    h.add_argument("--crumb", type=int, default=1, choices=range(4),
                   help="crumb level, as the API takes it (default 1)")
    h.add_argument("--protect", action="append", default=[], metavar="TERM",
                   help="refuse the run if TERM survives anywhere in the husk (repeatable)")
    h.add_argument("--spare", action="append", default=[], metavar="WORD",
                   help="leave this identifier in plain text (repeatable)")
    h.add_argument("--keep-external-names", action="store_true",
                   help="leave the names of external imports and their members in plain "
                        "text (Go, JS/TS, Python)")
    h.set_defaults(fn=_husk)

    l = sub.add_parser("land", help="carry the edits made to a husk back to its source")
    l.add_argument("out", type=Path, help="the (edited) husk directory")
    l.add_argument("--state", type=Path, help="state directory (default: OUT.effigy-state)")
    l.add_argument("--into", type=Path, help="source tree (default: the one that was husked)")
    l.add_argument("--apply", action="store_true", help="write the changes; default is a dry run")
    l.add_argument("--delete", action="store_true",
                   help="with --apply, also delete source files the husk deleted")
    l.set_defaults(fn=_land)

    a = ap.parse_args(argv)
    if getattr(a, "state", None) is None and hasattr(a, "out"):
        a.state = default_state(a.out.resolve())
    try:
        return a.fn(a)
    except WorkspaceError as e:
        print(f"effigy: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
