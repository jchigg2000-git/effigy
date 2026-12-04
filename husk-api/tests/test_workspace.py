"""The blind-edit workspace (app/workspace.py): each test pins one of the
guarantees its module docstring states, on the committed corpus or on a small
tree written here."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from app import cli
from app import workspace as ws

CORPUS = Path(__file__).resolve().parents[2] / "corpus"
KEY = {"FPE_KEY": "0f1e2d3c4b5a69788796a5b4c3d2e1f0"}


def _tree(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode())
    return root


def _manifest(report: ws.HuskReport) -> dict:
    return json.loads((report.state / "manifest.json").read_text())


@pytest.fixture(scope="module")
def corpus_husk(tmp_path_factory):
    with patch.dict(os.environ, KEY):
        return ws.husk_tree(CORPUS, tmp_path_factory.mktemp("corpus") / "husk")


def test_every_corpus_file_reverses_to_its_source_byte_for_byte(corpus_husk):
    """The gate inside husk_tree, re-checked from the files it wrote: all six
    corpus domains, Go and TS/TSX, husk and come back exactly."""
    manifest = _manifest(corpus_husk)
    maps = ws._Maps(manifest["identifiers"], manifest["placeholders"], manifest["imports"],
                    manifest["path_words"])
    supported = [p for p in ws._walk(CORPUS) if p.suffix in ws.LANGUAGES]
    assert corpus_husk.refused == {}
    assert corpus_husk.files == len(manifest["files"]) == len(supported) >= 80
    for husked, entry in manifest["files"].items():
        husk = (corpus_husk.out / husked).read_bytes().decode()
        source = (CORPUS / entry["source"]).read_bytes().decode()
        assert husk != source
        assert husk.count("\n") == source.count("\n"), entry["source"]
        assert ws._restore(husk, entry["language"], maps) == source, entry["source"]
    # An unedited husk lands as no change at all.
    landed = ws.land(corpus_husk.out)
    assert landed.changes == [] and landed.conflicts == {}
    # And it is still code: every Go husk parses (E7: 18 of 18 committed fpe Go
    # husks once did not).
    if gofmt := shutil.which("gofmt"):
        go = [str(corpus_husk.out / h) for h in manifest["files"] if h.endswith(".go")]
        run = subprocess.run([gofmt, "-e", *go], capture_output=True, text=True, check=False)
        assert len(go) >= 40 and run.returncode == 0 and run.stderr == "", run.stderr[:400]


def test_no_authored_vocabulary_survives_in_the_corpus_husk(corpus_husk):
    """Measured on the husk, not assumed from the transform: identifiers,
    prose and path names. What does survive is what `residue` says survives."""
    manifest = _manifest(corpus_husk)
    husks = {h: (corpus_husk.out / h).read_bytes().decode() for h in manifest["files"]}
    everything = "\n".join(husks.values())
    # Code: every identifier left in plain text is on fpe's fixed spared lists.
    assert set(corpus_husk.residue["plain_identifiers"]) <= ws._tree_spared({"go", "ts", "tsx"}, 1)
    # Prose: no comment line or string-literal line of the source is in the husk.
    hidden = [t for t in manifest["placeholders"].values() if len(t) >= 16 and len(t.split()) >= 3]
    assert len(hidden) > 700
    assert [t for t in hidden if t in everything] == []
    # Paths: no source directory or file name is a husked one, and each of the
    # nine pathology anchors' homes is renamed (LIMITATIONS §3: `ls -R` used to
    # give the domain away).
    spared = ws._tree_spared({"go"}, 1) | ws._KEEP_STEMS | ws._KEEP_DOT_PARTS
    source_words = {w for e in manifest["files"].values()
                    for w in ws._WORD_RE.findall(e["source"].replace("_test.", "."))} - spared
    husked_words = {w for h in husks for w in ws._WORD_RE.findall(h)}
    assert {"stacks", "marc21", "dublincore", "holdings", "HoldingDetail"} <= source_words
    assert source_words & husked_words == set()
    # The husk still resolves against itself: every in-tree Go import names a
    # directory that exists in the husk under the module's own husked root.
    dirs = {str(Path(h).parent) for h in husks}
    for husked_spec in manifest["imports"]:
        if not husked_spec.startswith("."):
            tail = husked_spec.split("/", 1)[1]
            assert any(d.endswith(tail) for d in dirs), husked_spec


SOURCE = {
    "pkg/billing/ledger.py": (
        '"""Ledger for patron fines."""\n'
        "from pkg.billing.rates import late_fee\n"
        "\n"
        "# TODO: waive fines under one dollar\n"
        "def assess_fine(patron_id, days_overdue):\n"
        "    if days_overdue <= 0:\n"
        "        return 0\n"
        "    return late_fee(days_overdue)\n"
    ),
    "pkg/billing/rates.py": "def late_fee(days_overdue):\n    return days_overdue * 25  # cents\n",
    "web/src/FineBadge.tsx": (
        'import { formatFine } from "./lib/formatFine";\n'
        "\n"
        "export function FineBadge({ cents }: { cents: number }) {\n"
        '  return <span className="fine-badge">{formatFine(cents)}</span>;\n'
        "}\n"
    ),
    "web/src/lib/formatFine.ts": (
        "// Formats a fine in cents as dollars.\r\n"
        "export function formatFine(cents: number): string {\r\n"
        "  return `$${(cents / 100).toFixed(2)}`;\r\n"
        "}"
    ),
    "web/package.json": '{"name": "fines-web"}\n',
}


def test_edits_made_to_the_husk_land_on_the_source(tmp_path, capsys):
    """The write path end to end, through the CLI: a rename done on pseudonyms,
    new code that uses them, a moved placeholder, a new file. Twice, because
    landing advances the state."""
    src, out = _tree(tmp_path / "src", SOURCE), tmp_path / "husk"
    with patch.dict(os.environ, KEY):
        assert cli.main(["husk", str(src), "-o", str(out)]) == 0
    manifest = json.loads((ws.default_state(out) / "manifest.json").read_text())
    pseudo = {v: k for k, v in manifest["identifiers"].items()}
    husked = {e["source"]: h for h, e in manifest["files"].items()}
    assert sorted(husked) == sorted(k for k in SOURCE if not k.endswith(".json"))

    # What the editor is given: nothing of the source's vocabulary, the TODO's
    # speech act, imports that resolve inside the husk, and a note.
    seen = "\n".join(p.read_text() for p in out.rglob("*") if p.is_file()) + "\n".join(husked.values())
    for word in ("billing", "ledger", "fine", "Fine", "patron", "overdue", "dollar", "cents"):
        assert word not in seen, word
    ledger = out / husked["pkg/billing/ledger.py"]
    assert "# <TODO:0>" in ledger.read_text()
    badge = out / husked["web/src/FineBadge.tsx"]
    spec = re.search(r'from "(\./[^"]+)"', badge.read_text()).group(1)
    assert (badge.parent / (spec + ".ts")).is_file()
    module = re.search(r"from (\S+) import", ledger.read_text()).group(1)
    assert (out / (module.replace(".", "/") + ".py")).is_file()
    assert (out / ws.NOTE_NAME).is_file()

    # The edits. Every name the editor uses is a pseudonym or its own invention.
    for rel in ("pkg/billing/ledger.py", "pkg/billing/rates.py"):
        p = out / husked[rel]
        p.write_text(p.read_text().replace(pseudo["late_fee"], "overdue_charge"))
    lines = ledger.read_text().split("\n")
    lines[6:7] = [lines[6],
                  f"    # {pseudo['patron_id']} is only logged, see <TODO:0>",
                  f"    note = f\"charging {{{pseudo['patron_id']}}} for {{{pseudo['days_overdue']}}}\""]
    ledger.write_text("\n".join(lines))
    (ledger.parent / "waivers.py").write_text(
        f"def waived({pseudo['patron_id']}):\n    return False\n")

    assert cli.main(["land", str(out)]) == 0                     # dry run
    assert "+    return overdue_charge(days_overdue)" in capsys.readouterr().out
    assert (src / "pkg/billing/ledger.py").read_text() == SOURCE["pkg/billing/ledger.py"]
    assert cli.main(["land", str(out), "--apply"]) == 0
    assert (src / "pkg/billing/ledger.py").read_text() == (
        '"""Ledger for patron fines."""\n'
        "from pkg.billing.rates import overdue_charge\n"
        "\n"
        "# TODO: waive fines under one dollar\n"
        "def assess_fine(patron_id, days_overdue):\n"
        "    if days_overdue <= 0:\n"
        "        return 0\n"
        "    # patron_id is only logged, see TODO: waive fines under one dollar\n"
        '    note = f"charging {patron_id} for {days_overdue}"\n'
        "    return overdue_charge(days_overdue)\n"
    )
    assert (src / "pkg/billing/rates.py").read_text() == SOURCE["pkg/billing/rates.py"].replace(
        "late_fee", "overdue_charge")
    assert (src / "pkg/billing/waivers.py").read_text() == "def waived(patron_id):\n    return False\n"
    # Files the editor did not touch are not rewritten, CRLF and all.
    assert (src / "web/src/lib/formatFine.ts").read_bytes() == SOURCE["web/src/lib/formatFine.ts"].encode()

    # Second round on the same husk: a deletion, held back unless asked for.
    assert ws.land(out).changes == []
    (out / husked["web/src/FineBadge.tsx"]).unlink()
    held = ws.land(out, apply=True)
    assert held.deletes_held == 1 and (src / "web/src/FineBadge.tsx").is_file()
    ws.land(out, apply=True, delete=True)
    assert not (src / "web/src/FineBadge.tsx").exists()


def test_a_protected_term_that_survives_refuses_the_run(tmp_path):
    """Fail closed: an external import path stays in plain text by design, so a
    private package name in one is exactly what `protect` exists to catch."""
    src = _tree(tmp_path / "src", {
        "app.ts": 'import { adjudicate } from "@northwind-claims/core";\n'
                  'export const run = adjudicate;\n'
                  'export const origin = "@northwind-claims/core";\n'})
    out = tmp_path / "husk"
    with pytest.raises(ws.WorkspaceError, match="'Northwind' in app.ts"):
        ws.husk_tree(src, out, protect=["Northwind"])
    assert not out.exists() and not ws.default_state(out).exists()
    # Without the declaration it ships, under a key made for this run, and the
    # residue says what is exposed: the import, not the later string that
    # merely equals it.
    report = ws.husk_tree(src, out)
    assert report.key_id == "random-per-run" and "FPE_KEY" not in os.environ
    assert report.residue["external_imports"] == {"@northwind-claims/core": 1}
    husk = next(p for p in out.iterdir() if p.suffix == ".ts").read_text()
    assert husk.count("northwind") == 1
    # A term is looked for in what is plain. Four letters that happen to sit
    # inside a pseudonym are cipher output, not a survivor, and refuse nothing.
    with patch.dict(os.environ, KEY):
        first = ws.husk_tree(src, tmp_path / "h1")
        inside = next(iter(_manifest(first)["identifiers"]))[:4]
        assert ws.husk_tree(src, tmp_path / "h3", protect=[inside]).files == 1
    # The state re-identifies the source, so it may not sit inside the husk.
    with pytest.raises(ws.WorkspaceError, match="outside the husk"):
        ws.husk_tree(src, tmp_path / "h2", tmp_path / "h2" / "state")
    # An in-tree import is read too. At crumb 3 short path words are spared, so
    # the module's own name is in plain text in every import of it.
    mod = _tree(tmp_path / "mod", {
        "go.mod": "module github.com/acme/payroll\n",
        "a/a.go": "package a\n",
        "main.go": 'package main\n\nimport _ "github.com/acme/payroll/a"\n'})
    with pytest.raises(ws.WorkspaceError, match="'acme' in main.go"):
        ws.husk_tree(mod, tmp_path / "h4", crumb_level=3, protect=["acme"])


def test_a_source_that_changed_after_husking_is_a_conflict(tmp_path):
    src = _tree(tmp_path / "src", {"rates.py": SOURCE["pkg/billing/rates.py"]})
    out = tmp_path / "husk"
    ws.husk_tree(src, out)
    husked = next(p for p in out.iterdir() if p.suffix == ".py")
    husked.write_text(husked.read_text().replace("25", "50"))
    (src / "rates.py").write_text(SOURCE["pkg/billing/rates.py"] + "# reviewed\n")
    report = ws.land(out, apply=True)
    assert report.changes == [] and list(report.conflicts) == ["rates.py"]
    assert (src / "rates.py").read_text().endswith("# reviewed\n")
    # Landing somewhere else is allowed, but never onto the husk or its state:
    # that would write the real names where the husk's reader looks.
    for inside in (out / "landed", ws.default_state(out)):
        with pytest.raises(ws.WorkspaceError, match="must not contain each other"):
            ws.land(out, into=inside, apply=True)


def test_a_rename_reaches_interpolated_code_and_new_paths_land_with_real_names(tmp_path):
    """Regression for three ways an edit used to land half-restored: a name
    used inside an f-string was hidden with its text, so a rename missed it; a
    new Go test file kept its pseudonym; so did a short path word in an import
    the editor wrote."""
    src = _tree(tmp_path / "src", {
        "go.mod": "module example.com/ledgerhouse\n\ngo 1.22\n",
        "pay/vault.go": "package pay\n\nfunc OpenVault() int { return 1 }\n",
        "main.go": 'package main\n\nimport "example.com/ledgerhouse/pay"\n\n'
                   "func main() { _ = pay.OpenVault() }\n",
        "billing/ledger.py": "def describe(account_holder, balance_due):\n"
                             '    return f"Holder {account_holder!r} owes {balance_due:>10.2f}"\n'})
    out = tmp_path / "husk"
    with patch.dict(os.environ, KEY):
        manifest = _manifest(ws.husk_tree(src, out))
    husked = {entry["source"]: out / path for path, entry in manifest["files"].items()}
    names = {name: pseudonym for pseudonym, name in manifest["identifiers"].items()}
    pay = names["pay"]
    # Short and shaped like a word: the pseudonym the prose rule leaves alone.
    assert pay != "pay" and len(pay) < 5 and ws._WORDLIKE_RE.fullmatch(pay)

    holder = names["account_holder"]
    ledger = husked["billing/ledger.py"].read_text()
    assert f"{{{holder}!r}}" in ledger and ":>10.2f}" in ledger
    assert "Holder" not in ledger and "owes" not in ledger
    husked["billing/ledger.py"].write_text(ledger.replace(holder, "payer"))

    vault = husked["pay/vault.go"]
    vault.with_name(vault.stem + "_test.go").write_text(f"package {pay}\n")
    _tree(vault.parent / "audit", {"trail.go": "package audit\n"})
    main = husked["main.go"].read_text()
    spec = f'"{manifest["modules"][0]}/{pay}"'
    assert spec in main
    husked["main.go"].write_text(main.replace(spec, f'{spec}\n\nimport _ {spec[:-1]}/audit"'))

    report = ws.land(out, apply=True)
    assert not report.conflicts and report.applied
    assert (src / "billing/ledger.py").read_text() == (
        "def describe(payer, balance_due):\n"
        '    return f"Holder {payer!r} owes {balance_due:>10.2f}"\n')
    assert (src / "pay/vault_test.go").read_text() == "package pay\n"
    assert (src / "pay/audit/trail.go").read_text() == "package audit\n"
    assert 'import _ "example.com/ledgerhouse/pay/audit"\n' in (src / "main.go").read_text()


def _husked_workspace(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A one-file tree, husked, beside a directory nothing may write to."""
    src = _tree(tmp_path / "src", {"rates.py": SOURCE["pkg/billing/rates.py"]})
    outside = tmp_path / "outside"
    outside.mkdir()
    out = tmp_path / "husk"
    ws.husk_tree(src, out)
    return src, out, outside


def _lands_nothing(out: Path, outside: Path, path: str, why: str) -> None:
    """The dry run refuses `path` for `why`, and applying writes nothing outside."""
    dry = ws.land(out)
    assert why in dry.refused[path] and not any(c.path == path for c in dry.changes)
    applied = ws.land(out, apply=True)
    assert why in applied.refused[path]
    assert list(outside.iterdir()) == []


def test_land_does_not_write_through_a_directory_symlink(tmp_path):
    src, out, outside = _husked_workspace(tmp_path)
    (src / "linked").symlink_to(outside, target_is_directory=True)
    _tree(out / "linked", {"newfile.py": "x = 1\n"})
    # A safe add in the same run still lands: a refusal is per path.
    _tree(out, {"fine.py": "y = 2\n"})
    _lands_nothing(out, outside, "linked/newfile.py", "symbolic link")
    assert (src / "fine.py").read_text() == "y = 2\n"


def test_land_does_not_write_through_a_dangling_file_symlink(tmp_path):
    src, out, outside = _husked_workspace(tmp_path)
    (src / "dangle.py").symlink_to(outside / "dangle_target.py")
    _tree(out, {"dangle.py": "x = 1\n"})
    _lands_nothing(out, outside, "dangle.py", "symbolic link")
    assert (src / "dangle.py").is_symlink()


def test_land_does_not_follow_a_manifest_path_out_of_the_tree(tmp_path):
    src, out, outside = _husked_workspace(tmp_path)
    state = ws.default_state(out) / "manifest.json"
    manifest = json.loads(state.read_text())
    (husk_path, entry), = manifest["files"].items()
    entry["source"] = "../outside/m.py"
    state.write_text(json.dumps(manifest))
    husked = out / husk_path
    husked.write_text(husked.read_text().replace("25", "50"))
    _lands_nothing(out, outside, "../outside/m.py", "not a path inside the tree")
    assert (src / "rates.py").read_text() == SOURCE["pkg/billing/rates.py"]
    # Nor is such a path deleted: with the husk file gone it is still refused.
    (outside / "m.py").write_text("keep\n")
    husked.unlink()
    assert "../outside/m.py" in ws.land(out, apply=True, delete=True).refused
    assert (outside / "m.py").read_text() == "keep\n"


def test_land_does_not_add_files_where_the_husk_step_never_reads(tmp_path):
    src, out, outside = _husked_workspace(tmp_path)
    _tree(out, {"node_modules/pkg/index.js": "module.exports = 1;\n", ".git": ""})
    dry = ws.land(out)
    assert "node_modules/" in dry.refused["node_modules/pkg/index.js"] and dry.changes == []
    ws.land(out, apply=True)
    assert sorted(p.name for p in src.iterdir()) == ["rates.py"]
    # The gate itself, for the paths a husk walk cannot produce.
    for rel in (".git/hooks/pre-commit.py", ".github/x.py", "a/.git", "/etc/x.py", "a/../../x.py"):
        with pytest.raises(ws.WorkspaceError):
            ws._target(src, rel)


LANGUAGE_SAMPLES = {
    "ledger.py": (
        "#!/usr/bin/env python3\n"
        '"""Ledger docs.\n\n    Indented "quoted" line, and don\'t.\n"""\n'
        "import os  # noqa: F401\n"
        "def total(rows, width=8):\n"
        "    # FIXME: handle refunds\n"
        "    label = f\"total={sum(r['cents'] for r in rows)!r:>{width}}\"\n"
        "    return label, rb\"\\d+\", width // 2\n"
    ),
    "router.rs": (
        "//! Claims router.\n#![allow(dead_code)]\n"
        "/* outer /* nested */ still a comment */\n"
        "pub fn route<'a>(claim: &'a str) -> String {\n"
        "    let pattern = r#\"member=\"(\\w+)\" and code\"#;\n"
        "    'outer: loop { break 'outer; }\n"
        "    format!(\"{}:{} {}\", claim, pattern, 'x')\n}\n"
    ),
    "meter.c": (
        "#include <stdio.h>\n#include \"meter.h\"\n#define MAX_READINGS 1'000\n"
        "/* Reads the register.\n * Returns kWh.\n */\n"
        "int read_register(const char *meter_id) {\n"
        "    printf(\"meter %s\\n\", meter_id); // TODO(ops): debounce\n    return 'k';\n}\n"
    ),
    "meter.h": "int read_register(const char *meter_id);\n",
    "Loan.java": (
        "package org.stacks.loans;\n/** A loan of one holding. */\n"
        "public record Loan(String patronId) {\n"
        "    String describe() { return \"Loan[\" + patronId + \"]\"; }\n}\n"
    ),
    "Loan.kt": "data class Loan(val patronId: String, val days: Int) {\n"
               "    fun describe() = \"Loan $patronId for ${days + 1} days\"\n}\n",
    "Loan.cs": (
        "#nullable enable\nnamespace Stacks.Loans {\n    /// <summary>A loan.</summary>\n"
        "    public class Loan {\n"
        "        public string Describe(int days) => $\"Loan for {days,3:D} days at {Rate:C2}\";\n"
        "    }\n}\n"
    ),
    "widget.jsx": (
        "'use client';\nimport helper from './helper.js';\n"
        "// eslint-disable-next-line no-unused-vars\n"
        "export const Widget = ({ patron }) => (\n"
        "  <div title={`Patron ${patron.name} owes ${helper(`x${patron.id}`)}`}>Don't panic</div>\n);\n"
    ),
    "helper.js": "export default (x) => x; // identity\n",
}


@pytest.mark.parametrize("crumb_level", [0, 1, 2, 3])
def test_every_supported_language_passes_the_round_trip_gate(tmp_path, crumb_level):
    """One awkward file per lexer the corpus does not exercise: nested Rust
    comments and raw strings, f-string fields, C# holes, Kotlin templates,
    nested JS templates, a C digit separator, directive comments."""
    src = _tree(tmp_path / "src", LANGUAGE_SAMPLES)
    with patch.dict(os.environ, KEY):
        report = ws.husk_tree(src, tmp_path / "husk", crumb_level=crumb_level)
    assert report.refused == {} and report.files == len(LANGUAGE_SAMPLES)
    husk = "\n".join(p.read_text() for p in report.out.rglob("*") if p.name != ws.NOTE_NAME)
    for kept in ("#!/usr/bin/env python3", "# noqa: F401", "'use client'", "#include <stdio.h>",
                 "// eslint-disable-next-line no-unused-vars", "#![allow("):
        assert kept in husk, kept
    for gone in ("refunds", "Claims router", "nested", "member=", "Reads the register",
                 "debounce", "A loan", "Loan for", "Patron ", "identity"):
        assert gone not in husk, gone
    assert ws.land(report.out).changes == []
