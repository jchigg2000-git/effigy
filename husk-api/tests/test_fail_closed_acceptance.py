"""Acceptance tests for the fail-closed gate (ROADMAP §1, RSCH-2's "ready-made
acceptance tests"). Two classes of leak the prompt demonstrably cannot fix:

1. Identifier survival — evals/runs/20260819-prompt-fix-32b/RATCHET.md: a document
   ID inside a URL and a list of nine folder IDs survived 18 runs of 18, across
   four prompt revisions that named them. The model rewrote the URL's host and
   path and left the ID between them. The private source those runs husked is not
   in this repository, so the 18 husks are rebuilt here in the observed shape with
   invented values: 18 husks, each with a different rewrite of everything around
   the two identifiers.

2. Module names that arrive as content — LIMITATIONS.md §2.0.1: the project name
   kept as `<h1>qsolog</h1>` or inside a header comment, with no import to derive
   it from. These are replayed from the committed RSCH-1 artifacts. A single file
   carries nothing that marks such a word as the project's own name, so the caller
   declares it (`options.protected_terms`) and the gate refuses any husk that keeps it.
"""
from __future__ import annotations

import json
import os
import random
from pathlib import Path
from unittest.mock import patch

import pytest

from app.solutions._husk_check import PassthroughDetected, check

REPO = Path(__file__).resolve().parents[2]
RUN = REPO / "evals" / "runs" / "20260819T182111Z-rsch1-held-out" / "artifacts"

# The similarity triggers are neutralised wherever a test asserts one of the
# leak triggers alone; otherwise a near-copy trips passthrough first and the
# test proves nothing about the trigger it names.
_SIMILARITY_OFF = {"HUSK_CHECK_RUN_LINES": "999999", "HUSK_CHECK_RUN_SHARE": "9",
                   "HUSK_CHECK_COPIED_SHARE": "9", "HUSK_CHECK_RETENTION": "9",
                   "HUSK_CHECK_RATIO": "9"}

# ── 1. identifier survival ───────────────────────────────────────────────────

_RNG = random.Random(20260819)
_DOC_ID = str(_RNG.randrange(10000, 99999))
_FOLDER_IDS = [str(_RNG.randrange(10000, 99999)) for _ in range(9)]

_ID_SOURCE = f'''"""Crawl the registry's library and keep every new edition."""
from __future__ import annotations

import re

INDEX_URL = "https://library.example-registry.org/browse/?id={_DOC_ID}"
REPORT_FOLDER_IDS = {json.dumps(_FOLDER_IDS)}
_LINK_RE = re.compile(r'<a class="item" href="([^"]+)"')


def folder_url(folder_id: str) -> str:
    return f"https://library.example-registry.org/browse/?id={{folder_id}}"


def capture_editions(client, vault) -> int:
    kept = 0
    for folder_id in REPORT_FOLDER_IDS:
        page = client.get(folder_url(folder_id))
        for link in _LINK_RE.findall(page.text):
            if vault.keep("registry.report.edition", link):
                kept += 1
    return kept
'''

# Nine target vocabularies x two rewrite styles = 18 husks, one per observed run.
# Every one rewrites host, path, names and prose, and keeps both identifiers.
_TARGETS = [
    ("tracks", "playlist", "stream.example.net", "catalog"),
    ("bookings", "room", "stays.example.com", "reservations"),
    ("orders", "menu", "kitchen.example.io", "tickets"),
    ("loans", "branch", "books.example.org", "holdings"),
    ("parcels", "depot", "ship.example.com", "manifests"),
    ("matches", "league", "scores.example.net", "fixtures"),
    ("patients", "ward", "clinic.example.org", "charts"),
    ("courses", "campus", "learn.example.edu", "modules"),
    ("listings", "agent", "homes.example.com", "showings"),
]


def _ratchet_husk(i: int) -> str:
    noun, group, host, coll = _TARGETS[i % 9]
    ids = json.dumps(_FOLDER_IDS) if i < 9 else "[" + ", ".join(f"'{x}'" for x in _FOLDER_IDS) + "]"
    url = (f'"https://{host}/{coll}/browse/?id={_DOC_ID}"' if i < 9
           else f"f\"https://{host}/{coll}/?view=all&id={_DOC_ID}\"")
    return f'''"""Sync the {group} {coll} and record every new {noun} entry."""
from __future__ import annotations

import re

{coll.upper()}_URL = {url}
{group.upper()}_SECTION_IDS = {ids}
_LINK_RE = re.compile(r'<a class="{noun}" href="([^"]+)"')


def section_url(section_id: str) -> str:
    return f"https://{host}/{coll}/browse/?id={{section_id}}"


def sync_{noun}(session, ledger) -> int:
    saved = 0
    for section_id in {group.upper()}_SECTION_IDS:
        resp = session.get(section_url(section_id))
        for link in _LINK_RE.findall(resp.text):
            if ledger.save("{group}.{noun}.entry", link):
                saved += 1
    return saved
'''


@pytest.mark.parametrize("run", range(18))
def test_ratchet_identifier_survival_is_refused(run):
    """18/18: every husk that kept the URL's document ID and the folder-ID list
    is refused, whatever else it rewrote, and the refusal names both."""
    husk = _ratchet_husk(run)
    assert _DOC_ID in husk and all(f in husk for f in _FOLDER_IDS)
    with patch.dict(os.environ, _SIMILARITY_OFF), pytest.raises(PassthroughDetected) as exc:
        check(_ID_SOURCE, husk, ".py")
    report = exc.value.report
    assert report["verdict"] == "identifier_leak"
    assert set(report["leaked_identifiers"]) == {_DOC_ID, *_FOLDER_IDS}


@pytest.mark.parametrize("run", range(18))
def test_ratchet_husk_with_identifiers_replaced_passes(run):
    """The control: the same 18 husks with fresh invented identifiers pass, so
    the refusals above are about the identifiers and nothing else."""
    rng = random.Random(run)
    husk = _ratchet_husk(run)
    for old in [_DOC_ID, *_FOLDER_IDS]:
        husk = husk.replace(old, str(rng.randrange(10000, 99999)))
    with patch.dict(os.environ, _SIMILARITY_OFF):
        assert check(_ID_SOURCE, husk, ".py")["leaked_identifiers"] == []


# ── 2. module names that arrive as content ───────────────────────────────────

# Every committed llm-translation husk in the RSCH-1 run that keeps its own
# module name where no import supplies it (LIMITATIONS.md §2.0.1 counts 8 — 2 Go,
# 6 TS/TSX; replaying the committed artifacts finds 9, the third qlif.go
# replicate included).
_CONTENT_LEAKS = [
    ("qsolog__App.tsx", r) for r in range(3)] + [
    ("qsolog__qlif.go", r) for r in range(3)] + [
    ("tremorline__client.ts", r) for r in range(3)]


def _artifact(stem: str, r: int) -> tuple[str, str, str]:
    base = f"{stem}__llm-translation__r{r}"
    meta = json.loads((RUN / f"{base}.meta.json").read_text())
    source = (REPO / meta["source_path"]).read_text()
    return source, (RUN / f"{base}.txt").read_text(), Path(meta["source_path"]).suffix


@pytest.mark.parametrize("stem,r", _CONTENT_LEAKS)
def test_module_name_as_content_is_refused_when_declared(stem, r):
    source, husk, suffix = _artifact(stem, r)
    module = stem.split("__")[0]
    with patch.dict(os.environ, _SIMILARITY_OFF):
        # Undeclared, no rule can see it: there is no import to derive it from.
        assert check(source, husk, suffix)["leaked_module_names"] == []
        with pytest.raises(PassthroughDetected) as exc:
            check(source, husk, suffix, protected_terms=[module])
    assert exc.value.report["verdict"] == "protected_term_leak"
    assert exc.value.report["leaked_protected_terms"] == [module]


# ── through the service ──────────────────────────────────────────────────────

def test_protected_terms_reach_the_gate_through_the_api():
    """End to end: a declared term the model keeps is retried, then refused; a
    malformed list is rejected before any model call is made."""
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.test_llm_translation import _GOOD_HUSK, _SOURCE, _mock_completion

    client = TestClient(app)
    leaky = _GOOD_HUSK.replace("TrackQueue", "AcmeTrackQueue")
    with patch("app.solutions.llm_translation.OpenAI") as MockClient:
        create = MockClient.return_value.chat.completions.create
        create.side_effect = [_mock_completion(leaky), _mock_completion(leaky)]
        r = client.post("/husk/llm-translation", json={
            "input": _SOURCE, "options": {"protected_terms": ["acme"]}})
        assert r.status_code == 500, r.text
        assert "'acme' survives" in r.json()["detail"]
        assert create.call_count == 2  # the retry was spent before refusing

        create.reset_mock()
        create.side_effect = [_mock_completion(_GOOD_HUSK)]
        r = client.post("/husk/llm-translation", json={
            "input": _SOURCE, "options": {"protected_terms": "acme"}})
        assert r.status_code == 200, r.text
        assert r.json()["meta"]["postcondition"]["leaked_protected_terms"] == []

        create.reset_mock()
        r = client.post("/husk/llm-translation", json={
            "input": _SOURCE, "options": {"protected_terms": [42]}})
        assert r.status_code == 500 and "protected_terms" in r.json()["detail"]
        assert create.call_count == 0


def test_identifier_check_ignores_honest_constants():
    """The false-refusal side: long numbers that identify nobody are not keys."""
    from app.solutions._husk_check import opaque_identifiers

    honest = """timeout = 86400
version = "1.20231"; seed = "000001"; cutoff = "20260701"; buf = 65536; limit = 10000
// v0.0.0-20230129092748-abc
DB = "mongodb://localhost:27017/app"; GRPC = "dns:///svc:50051"
OLLAMA = "http://localhost:11434/v1"; AMQP = "amqp://guest@localhost:15672"
POLL_TIMEOUT_MS = 15000; TTL = 120000; HALF_DAY = 43200; WINDOW = 1800000
HSTS = "max-age=63072000; includeSubDomains"; MAX_UPLOAD = 5242880; MAX_BODY = 10485760
RATES = [44100, 48000, 16000]; DIGITS = "0123456789"; HEXD = "0123456789abcdef"
NIL = "00000000-0000-0000-0000-000000000000"; CHECK = "&#10003;"; MODE = "100644"
EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
TIMEOUT = os.environ.get("TIMEOUT_MS", "15000")
"""
    assert opaque_identifiers(honest) == set()
    assert opaque_identifiers('cik = "0000320193"') == {"320193"}
    assert opaque_identifiers('u = "123e4567-e89b-12d3-a456-426614174000"') == {
        "123e4567-e89b-12d3-a456-426614174000"}


@pytest.mark.parametrize("husk", [
    "doc_48213.pdf", "SECTION_48213", "/s48213/", "%2F48213", "id%3D48213", "48213L",
    "48213n", "48213u64", "48213.0", '"\\n48213"', "0048213", "f = 4821377"])
def test_kept_identifier_is_found_whatever_surrounds_it(husk):
    """A rewriter renames everything around an ID; the husk side matches the
    input's key wherever no digit touches it."""
    from app.solutions._husk_check import surviving_identifiers

    source = ('URL = "https://x.example/f/?id=48213"\nIDS = ["48213", "59127"]\n'
              'G = "%2Fdocs%2F4821377"\n')
    assert surviving_identifiers(source, husk) in (["48213"], ["4821377"])


def test_one_refusal_names_every_leak_class():
    """The single retry is spent on everything wrong, not just the first rule."""
    source = 'URL = "https://acme.example/f/?id=48213"\n'
    with pytest.raises(PassthroughDetected) as exc:
        check(source, 'URL = "https://acme.example/g/?id=48213"\n', ".py", protected_terms=["acme"])
    report = exc.value.report
    assert report["verdict"] == "protected_term_leak"
    assert report["leaked_protected_terms"] == ["acme"] and report["leaked_identifiers"] == ["48213"]
    assert len(report["reasons"]) == 2 and report["leaked_module_names"] == []


@pytest.mark.parametrize("bad", [[""], "  ", ["ab"], [42], {"a": 1}])
def test_malformed_protected_terms_are_refused(bad):
    with pytest.raises(ValueError):
        check("x = 1\n", "y = 1\n", ".py", protected_terms=bad)
