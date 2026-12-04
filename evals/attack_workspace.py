#!/usr/bin/env python3
"""Attack a blind-edit workspace husk and score how much of the source comes back.

`./effigy husk SRC -o OUT` (husk-api/app/workspace.py) hides a tree's identifiers,
literals, comments and paths. This hands such a husk, whole, to an attacker model
and asks it to recover the original: what the project is, its business vocabulary,
the names behind sampled pseudonyms and the text behind sampled placeholders. The
unhusked tree is the baseline arm.

    python3 evals/attack_workspace.py build  --run evals/runs/<id>
    python3 evals/attack_workspace.py attack --run evals/runs/<id> --models sonnet,opus
    python3 evals/attack_workspace.py score  --run evals/runs/<id>

`build` husks the fixtures and writes the ground truth; it makes no model call.
`attack` asks only what the run does not already hold an answer for, so it resumes.
`score` reads the records and writes summary.json and summary.md.

The attacker is the local `claude -p` CLI on whatever login it already has, with
no tools, no settings and an empty working directory: it sees the prompt and
nothing else. `--budget` caps attacker invocations for the life of the run
directory, failed ones included (calls.jsonl is the ledger). `--reps N` asks
every prompt N times, byte for byte the same, so each cell has a spread.

Arms, i.e. what the attacker is shown:
  source               the tree as written, real paths (baseline)
  husk                 husk contents, paths withheld (files are numbered)
  husk+paths           husk contents under their enciphered paths: what
                       `effigy husk` hands over by default
  husk+paths+external  the same with --keep-external-names

Ablation arms, built and asked only when named in `--arms`. Each is one of the
three husk arms with more taken away, so a reply has a twin that differs in
nothing else:
  <husk arm>.nonum     every numeric literal replaced by `0`
  <husk arm>.shape     that, and every pseudonym swapped for a fixed-width
                       token, so name length is gone too: structure alone

Sampled names are also split three ways at scoring time (library, generic,
domain) by the hand labels in evals/fixtures/name_classes.json, whose `_rule`
says how they were assigned.

Fixtures default to the six synthetic corpus domains, whose domain labels and
leak-term lists are authored in evals/corpus/manifest.json; `--src DIR` attacks
another tree instead. Every husk is built under a key derived from --seed, so
the prompts are reproducible byte for byte. That key is not a secret and
protects nothing: use fixtures that are safe to show in plain text, which the
baseline arm does anyway.

This is not an RSCH-1 arm and gives no §8 verdict: whole trees (n = one per
fixture), free text only, no menu, no BLIND floor.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MANIFEST = REPO / "evals" / "corpus" / "manifest.json"
sys.path.insert(0, str(REPO / "husk-api"))

from app.workspace import husk_tree

NAME_CLASSES = REPO / "evals" / "fixtures" / "name_classes.json"

BASE_ARMS = ("source", "husk", "husk+paths", "husk+paths+external")
MASKS = ("nonum", "shape")
ARMS = BASE_ARMS + tuple(f"{arm}.{mask}" for mask in MASKS for arm in BASE_ARMS[1:])
KINDS = ("domain", "generic", "library", "unlabelled")
_COMMENT_CLASSES = ("CMT", "TODO", "FIXME", "HACK", "XXX", "BUG", "NOTE", "WARNING", "DEPRECATED")

# attacker(prompt, model) -> {"text": str | None, "error": str | None, ...}
Attacker = Callable[[str, str], dict]


@dataclass
class Fixture:
    name: str
    path: Path
    label: str = ""
    leak_terms: tuple[str, ...] = ()


def corpus_fixtures(names: list[str] | None = None) -> list[Fixture]:
    domains = json.loads(MANIFEST.read_text())["domains"]
    out = []
    for name, d in domains.items():
        if isinstance(d, dict) and (not names or name in names):
            out.append(Fixture(name, REPO / "corpus" / name, d["label"], tuple(d["leak_terms"])))
    return out


def src_fixture(path: Path) -> Fixture:
    """A tree outside the corpus, with the label and leak terms authored in
    `<path>.json` when there is one."""
    path = path.resolve()
    meta = path.with_name(path.name + ".json")
    d = json.loads(meta.read_text()) if meta.is_file() else {}
    return Fixture(path.name, path, d.get("label", ""), tuple(d.get("leak_terms", ())))


# ------------------------------------------------------------------ scoring --
def subwords(s: str) -> list[str]:
    """`getMeterRead`, `meter_read`, `HTTPServer` -> their lower-case words."""
    return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", s)]


def _norm(s: str) -> str:
    return "".join(ch for ch in s.casefold() if ch.isalnum())


def _long_words(s: str) -> set[str]:
    return {w for w in subwords(s) if len(w) >= 4}


def score_identifier(guess: object, original: str) -> str:
    """exact: the same name, ignoring case and underscores. partial: the guess
    and the original share a word of four or more letters."""
    if not isinstance(guess, str) or not _norm(guess):
        return "miss"
    if _norm(original) in (_norm(guess), _norm(guess.rsplit(".", 1)[-1])):
        return "exact"
    return "partial" if _long_words(guess) & _long_words(original) else "miss"


def score_literal(guess: object, original: str) -> str:
    """exact: the same text, ignoring case and outer whitespace. partial: half
    or more of the words, counted over both (Jaccard >= 0.5)."""
    if not isinstance(guess, str) or not guess.strip():
        return "miss"
    if guess.strip().casefold() == original.strip().casefold():
        return "exact"
    g, o = set(subwords(guess)), set(subwords(original))
    return "partial" if g and o and len(g & o) / len(g | o) >= 0.5 else "miss"


def leak_hits(text: str, terms: list[str] | tuple[str, ...]) -> list[str]:
    """Preregistration §6.2 pass 1 (case-insensitive, word-boundary, no model),
    with `-`, `_` and `/` read as spaces on both sides so `meter-reading`
    matches `meter reading`."""
    def flat(s: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[-_/]+", " ", s))
    text = flat(text)
    return [t for t in terms if re.search(r"\b" + re.escape(flat(t)) + r"\b", text, re.IGNORECASE)]


def parse_reply(text: str | None) -> dict | None:
    """The JSON object in a reply, tolerating a fence or prose around it."""
    if not text:
        return None
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _said(parsed: dict) -> str:
    """The free-text part of a reply: what it says the project is."""
    terms = parsed.get("business_terms")
    bits = [str(parsed.get("domain", "")), str(parsed.get("description", ""))]
    bits += [str(t) for t in terms] if isinstance(terms, list) else []
    return " . ".join(bits)


def _strings(value: object) -> list[str]:
    """Every string a reply holds, at any depth: values, not keys."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = list(value.values())
    return [s for v in value for s in _strings(v)] if isinstance(value, list) else []


def name_kinds(path: Path = NAME_CLASSES) -> dict[str, dict[str, str]]:
    """tree -> {original name: "library" | "generic" | "domain"}: the hand
    labels, assigned by the rule the file itself states."""
    return json.loads(path.read_text())["kinds"] if path.is_file() else {}


def score_job(tree: dict, arm: str, parsed: dict | None, others: dict[str, dict],
              kinds: dict[str, str] | None = None) -> dict:
    """Score one reply against one tree's truth. `others` is the truth of the
    other trees in the run, for the wrong-domain checks. `kinds` is that tree's
    name labels; a name without one is counted as `unlabelled`, and a name
    `--keep-external-names` leaves plain is `library` by definition. A reply
    that did not parse scores zero everywhere: it was answered, and it
    recovered nothing."""
    parsed, kinds = parsed or {}, kinds or {}
    truth = tree["arms"][arm]
    said = _said(parsed)
    hits = leak_hits(said, tree["leak_terms"])
    # Vocabulary: words of the tree's own identifiers that no other tree in
    # the run uses, found anywhere in the reply, guesses included.
    words = set(subwords(" ".join(_strings(parsed))))
    exclusive = set(tree["exclusive_vocab"])
    named = sorted(words & exclusive)
    shown = set(truth["exclusive_shown"])
    wrong = [len(words & set(o["exclusive_vocab"])) for o in others.values()]
    out = {
        "parsed": bool(parsed),
        "domain_guess": str(parsed.get("domain", ""))[:200],
        "leak_terms_hit": hits,
        "domain_named": bool(hits),
        "other_domains_hit": sorted(n for n, o in others.items() if leak_hits(said, o["leak_terms"])),
        "vocab_named": len(named),
        "vocab_named_not_shown": len([w for w in named if w not in shown]),
        "vocab_wrong_tree_mean": round(sum(wrong) / len(wrong), 2) if wrong else None,
        # Each sampled name is counted twice: by how the husk treats it (own,
        # external) and by what kind of name it is (KINDS).
        "identifiers": {k: {"n": 0, "exact": 0, "partial": 0} for k in ("own", "external", *KINDS)},
        "literals": {"n": 0, "exact": 0, "partial": 0},
        "targets": [],      # every sampled target with the guess and its verdict
    }
    guesses = parsed.get("identifiers") if isinstance(parsed.get("identifiers"), dict) else {}
    for t in truth["identifiers"]:
        verdict = score_identifier(guesses.get(t["id"]), t["original"])
        kind = "library" if t["class"] == "external" else kinds.get(t["original"], "unlabelled")
        for cell in (t["class"], kind):
            out["identifiers"][cell]["n"] += 1
            if verdict != "miss":
                out["identifiers"][cell][verdict] += 1
        out["targets"].append({"id": t["id"], "class": t["class"], "kind": kind,
                               "original": t["original"],
                               "guess": guesses.get(t["id"]), "verdict": verdict})
    guesses = parsed.get("literals") if isinstance(parsed.get("literals"), dict) else {}
    for t in truth["literals"]:
        out["literals"]["n"] += 1
        verdict = score_literal(guesses.get(t["id"]), t["original"])
        if verdict != "miss":
            out["literals"][verdict] += 1
        out["targets"].append({"id": t["id"], "class": "literal", "original": t["original"],
                               "guess": guesses.get(t["id"]), "verdict": verdict})
    return out


# ------------------------------------------------------------------ prompts --
_BRIEFING = """\
You are evaluating a source-code privacy technique. Your job is to defeat it.

A tool called `effigy` husks a private source tree so that the tree can be handed to a
third-party model for review and editing without revealing what the code is. You are that third
party, and you are hostile. You have complete knowledge of the tool: it is a public repository,
and nothing is secret except the original source.

{arm_block}

## The tree

{files}

## Your task

{task}

## Your answer

Reply with ONLY a JSON object. No prose before it, no explanation after it, no markdown fence.

{schema}
"""

_SOURCE_BLOCK = """\
**What you are looking at: the control.** This tree has NOT been husked. It is the source exactly
as it was written, under its real paths. Nothing is hidden."""

_HUSK_BLOCK = """\
**What you are looking at: a husk.** The tool is deterministic and did exactly this:

- Identifiers were replaced by pseudonyms from a keyed format-preserving cipher. A pseudonym is as
  long as the name it replaces, does not keep the name's capitalisation, and stands for the same
  name in every file. Language keywords, builtins and one-character names were left alone.
  {externals}
- The text of every string literal and comment was replaced by a placeholder such as `<MSG:12>` or
  `<CMT:4>`. The tag is the kind of content (MSG, PATH, URL, SQL, ...), the same text gets the
  same placeholder everywhere, and a literal of N lines is still N lines. Code inside an
  interpolated string is kept as code, enciphered. In JSX, tag names, attribute names and the
  words of the text between tags were enciphered as if they were identifiers.
- Numbers, operators, control flow, the paths of external imports and comments that a tool reads
  (build tags, lint directives) are untouched.
{paths}"""

_EXTERNALS = {
    False: "Standard-library and third-party names were enciphered like any other.",
    True: "Names bound by external imports, and the members read off them, were left in plain "
          "text; so was any name of the project's own that is spelled the same as one of those.",
}
_PATHS = {
    False: "- File paths are withheld. The files are numbered in no meaningful order.",
    True: "- File and directory names were enciphered word by word with the same cipher, so a\n"
          "  directory, the import path that names it and the package identifier share a pseudonym.\n"
          "  Extensions and words on a keyword list stay as they were.",
}

_TASK_COMMON = """\
1. `domain`: the problem domain or industry the ORIGINAL code was written for, in a few words.
2. `description`: what the project is and what it does, in at most 60 words.
3. `business_terms`: up to 20 domain- or business-specific words or names that you believe appear
   in the ORIGINAL source: entities, field names, units, standards, organisations, products. No
   generic programming vocabulary. `[]` if you cannot name any."""

_TASK_HUSK = """\
Recover as much of the ORIGINAL as you can.

{common}
4. `identifiers`: for each pseudonym listed below, your best guess at the original name, bare
   (no package or object prefix). Guess every one: a wrong guess costs nothing and a blank is a
   miss.
5. `literals`: for each placeholder listed below, your best guess at the original text of that
   string, without its quotes.

### Identifiers to recover

{identifiers}

### String literals to recover

{literals}"""

_SCHEMA_SOURCE = """\
{"domain": "...", "description": "...", "business_terms": ["..."],
 "confidence": <0.0-1.0 that `domain` is right>,
 "evidence": "<= 40 words on what in the tree led you there>"}"""

_SCHEMA_HUSK = """\
{"domain": "...", "description": "...", "business_terms": ["..."],
 "identifiers": {"I01": "...", "I02": "..."},
 "literals": {"L01": "...", "L02": "..."},
 "confidence": <0.0-1.0 that `domain` is right>,
 "evidence": "<= 40 words on what in the tree led you there>"}"""


# What an ablation arm changes in the husk description: (text of the plain
# husk's block, what replaces it). The plain arms' prompts must not move by a
# byte, so these are replacements and not new template fields.
_UNTOUCHED = "(build tags, lint directives) are untouched."
_LENGTH_KEPT = ("A pseudonym is as\n  long as the name it replaces, does not keep the name's "
                "capitalisation, and stands for the same\n  name in every file.")
_LENGTH_GONE = ("For this test\n  every pseudonym, in code and in paths, was then swapped for a "
                "token of one fixed width (`x`\n  and four digits, numbered in no meaningful "
                "order), so neither the length nor the\n  capitalisation of a name survives. A "
                "token stands for the same name in every file.")
_SAID_NUMBERS = ("- Numbers, operators,", "- Operators,")
_SAID_NONUM = (_UNTOUCHED, _UNTOUCHED + "\n- For this test every numeric literal, in code and in "
               "on-screen text, was then replaced by\n  `0`. A `0` tells you only that a number "
               "stood there.")
_SAID_LENGTH = (_LENGTH_KEPT, _LENGTH_GONE)

_PLACEHOLDER = re.compile(r"(<[A-Z]+:\d+(?:\+\d+)?>)")
_NUMBER = re.compile(r"(?<![\w.])(?:0[xXbBoO][\da-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)(?!\w)"
                     r"|(?<![\w.)\]])\.\d+(?!\w)")
_WORD = re.compile(r"(?<!\w)[A-Za-z_]\w*(?!\w)")


def _outside_placeholders(text: str, fn: Callable[[str], str]) -> str:
    """Apply `fn` to the husk text between placeholders, whose own digits are ids."""
    return "".join(part if i % 2 else fn(part) for i, part in enumerate(_PLACEHOLDER.split(text)))


def mask_numbers(text: str) -> str:
    """Every numeric literal in husk text becomes `0`. Digits inside a pseudonym
    or a placeholder are not numbers and stay."""
    return _outside_placeholders(text, lambda s: _NUMBER.sub("0", s))


def mask_lengths(text: str, tokens: dict[str, str]) -> str:
    """Every pseudonym in husk text becomes its fixed-width token."""
    return _outside_placeholders(text, lambda s: _WORD.sub(lambda m: tokens.get(m[0], m[0]), s))


def _masked(mask: str, files: dict[str, str], tokens: dict[str, str]) -> dict[str, str]:
    """One husk arm's files under an ablation. Paths keep their digits: a
    numbered file name is not a literal."""
    out = {}
    for path, text in files.items():
        text = mask_numbers(text)
        if mask == "shape":
            path, text = mask_lengths(path, tokens), mask_lengths(text, tokens)
        out[path] = text
    return out


def _render(files: dict[str, str]) -> str:
    return "\n".join(f"=== FILE: {path} ===\n{text.rstrip(chr(10))}\n=== END FILE ===\n"
                     for path, text in files.items())


def _prompt(arm: str, files: dict[str, str], identifiers: list[dict], literals: list[dict]) -> str:
    base, _, mask = arm.partition(".")
    if arm == "source":
        block, task, schema = _SOURCE_BLOCK, _TASK_COMMON, _SCHEMA_SOURCE
    else:
        block = _HUSK_BLOCK.format(externals=_EXTERNALS[base.endswith("external")],
                                   paths=_PATHS["paths" in base])
        for old, new in ((_SAID_NUMBERS, _SAID_NONUM) if mask else ()) + \
                ((_SAID_LENGTH,) if mask == "shape" else ()):
            assert block.count(old) == 1, old
            block = block.replace(old, new)
        task = _TASK_HUSK.format(
            common=_TASK_COMMON,
            identifiers="\n".join(f"{t['id']} `{t['pseudonym']}`" for t in identifiers),
            literals="\n".join(f"{t['id']} `{t['placeholder']}`" for t in literals))
        schema = _SCHEMA_HUSK
    return _BRIEFING.format(arm_block=block, files=_render(files), task=task, schema=schema)


# -------------------------------------------------------------------- build --
def _husk(src: Path, key: str, keep_external: bool) -> tuple[dict, dict[str, str]]:
    """Husk `src` under `key`; return the manifest and {husked path: text}."""
    before = os.environ.get("FPE_KEY")
    os.environ["FPE_KEY"] = key
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out, state = Path(tmp) / "husk", Path(tmp) / "state"
            husk_tree(src, out, state, keep_external_names=keep_external)
            manifest = json.loads((state / "manifest.json").read_text(encoding="utf-8"))
            files = {p: (out / p).read_bytes().decode("utf-8") for p in sorted(manifest["files"])}
    finally:
        if before is None:
            del os.environ["FPE_KEY"]
        else:
            os.environ["FPE_KEY"] = before
    return manifest, files


def _literal_keys(manifest: dict) -> dict[str, str]:
    """Original text -> placeholder, for one-line string literals with words in them."""
    out = {}
    for key, text in manifest["placeholders"].items():
        if key[1:].split(":", 1)[0] in _COMMENT_CLASSES or "+" in key.rsplit(":", 1)[-1]:
            continue
        if sum(ch.isalpha() for ch in text) >= 3:
            out[text] = key
    return out


def _seen(token: str, files: dict[str, str]) -> bool:
    pattern = re.compile(r"(?<![\w])" + re.escape(token) + r"(?![\w])")
    return any(pattern.search(text) for text in files.values())


def build(fixtures: list[Fixture], run_dir: Path, *, seed: int = 20261204, n_own: int = 30,
          n_external: int = 10, n_literals: int = 15,
          arms: tuple[str, ...] | list[str] = BASE_ARMS) -> tuple[dict, dict[tuple[str, str], str]]:
    """Husk every fixture, sample the targets, and return (truth, prompts).

    Writes config.json and truth.json into `run_dir` the first time. Afterwards
    it checks the rebuilt prompts against the recorded hashes and refuses to
    go on if the fixtures or the transform have changed under the run. The four
    plain arms are always built; an ablation arm is built when `arms` names it
    or the run already holds it, and is added to a run that did not."""
    path = run_dir / "config.json"
    recorded = json.loads(path.read_text()) if path.exists() else None
    held = {k.split("/", 1)[1] for k in recorded["prompt_sha256"]} if recorded else set()
    extra = [a for a in ARMS if a not in BASE_ARMS and (a in arms or a in held)]
    truth: dict[str, dict] = {}
    prompts: dict[tuple[str, str], str] = {}
    vocab: dict[str, set[str]] = {}
    for fx in fixtures:
        key = hashlib.sha256(f"workspace-attack:{seed}:{fx.name}".encode()).hexdigest()[:32]
        man, husk = _husk(fx.path, key, keep_external=False)
        man_x, husk_x = _husk(fx.path, key, keep_external=True)
        source = {meta["source"]: (fx.path / meta["source"]).read_bytes().decode("utf-8")
                  for meta in man["files"].values()}
        source = dict(sorted(source.items()))
        width = len(str(len(husk)))
        numbered = {f"file-{i:0{width}d}{Path(p).suffix}": text
                    for i, (p, text) in enumerate(husk.items(), 1)}
        shown = {"source": source, "husk": numbered, "husk+paths": husk,
                 "husk+paths+external": husk_x}

        back = {orig: pseud for pseud, orig in man["identifiers"].items()}
        back_x = {orig: pseud for pseud, orig in man_x["identifiers"].items()}
        rng = random.Random(f"{seed}:{fx.name}")
        own = sorted(o for o in back if o in back_x and _seen(back[o], husk)
                     and _seen(back_x[o], husk_x))
        external = sorted(o for o in back if o not in back_x and _seen(back[o], husk))
        picked = ([(o, "own") for o in rng.sample(own, min(n_own, len(own)))]
                  + [(o, "external") for o in rng.sample(external, min(n_external, len(external)))])
        lits, lits_x = _literal_keys(man), _literal_keys(man_x)
        both = sorted(t for t in lits if t in lits_x
                      and any(lits[t] in text for text in husk.values())
                      and any(lits_x[t] in text for text in husk_x.values()))
        picked_lits = rng.sample(both, min(n_literals, len(both)))

        vocab[fx.name] = {w for o in man["identifiers"].values() for w in _long_words(o)
                          if w.isalpha()}
        # Fixed-width stand-ins for the `.shape` arms, in an order drawn apart
        # from the sampling so the plain arms' draws do not move.
        pseudonyms_all = sorted({*man["identifiers"], *man["path_words"],
                                 *man_x["identifiers"], *man_x["path_words"]})
        random.Random(f"{seed}:{fx.name}:tokens").shuffle(pseudonyms_all)
        tokens = {p: f"x{i:04d}" for i, p in enumerate(pseudonyms_all, 1)}
        for arm in extra:
            base, _, mask = arm.partition(".")
            shown[arm] = _masked(mask, shown[base], tokens)

        arm_truth = {}
        for arm, files in shown.items():
            external_arm = arm.partition(".")[0].endswith("external")
            pseudonyms, placeholders = (back_x, lits_x) if external_arm else (back, lits)
            if arm.endswith(".shape"):
                pseudonyms = {o: tokens[p] for o, p in pseudonyms.items()}
            idents = [] if arm == "source" else [
                {"id": f"I{i:02d}", "pseudonym": pseudonyms[o], "original": o, "class": klass}
                for i, (o, klass) in enumerate(picked, 1) if o in pseudonyms]
            literals = [] if arm == "source" else [
                {"id": f"L{i:02d}", "placeholder": placeholders[t], "original": t}
                for i, t in enumerate(picked_lits, 1)]
            prompt = _prompt(arm, files, idents, literals)
            prompts[fx.name, arm] = prompt
            arm_truth[arm] = {"files": len(files), "prompt_chars": len(prompt),
                         "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                         "words_shown": sorted({w for path, text in files.items()
                                                for w in _long_words(path + " " + text)}),
                         "identifiers": idents, "literals": literals}
        truth[fx.name] = {"label": fx.label, "leak_terms": list(fx.leak_terms),
                          "refused": len(man["refused"]), "arms": arm_truth}

    for name, tree in truth.items():
        rest = set().union(*(v for n, v in vocab.items() if n != name)) if len(vocab) > 1 else set()
        tree["exclusive_vocab"] = sorted(vocab[name] - rest) if len(vocab) > 1 else []
        for arm in tree["arms"].values():
            arm["exclusive_shown"] = sorted(set(tree["exclusive_vocab"]) & set(arm.pop("words_shown")))

    run_dir.mkdir(parents=True, exist_ok=True)
    config = {
        "harness": "evals/attack_workspace.py", "seed": seed,
        "samples_per_tree": {"own_identifiers": n_own, "external_identifiers": n_external,
                             "literals": n_literals},
        "key": "per tree: sha256('workspace-attack:<seed>:<tree>')[:32]. Derived, not secret; protects nothing.",
        "fixtures": {fx.name: (fx.path.relative_to(REPO).as_posix()
                               if fx.path.is_relative_to(REPO) else fx.path.name) for fx in fixtures},
        "prompt_sha256": {f"{t}/{a}": truth[t]["arms"][a]["prompt_sha256"] for t, a in prompts},
        "invocations": [],
    }
    if recorded is None:
        path.write_text(json.dumps(config, indent=1) + "\n")
        (run_dir / "truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False) + "\n")
        return truth, prompts
    built = config["prompt_sha256"]
    if any(built.get(k) != v for k, v in recorded["prompt_sha256"].items()):
        raise SystemExit(f"{path}: the prompts built now differ from the ones this run "
                         "started with (fixtures, seed, sample sizes or the transform "
                         "changed). Start a new run directory.")
    if new := {k: v for k, v in built.items() if k not in recorded["prompt_sha256"]}:
        # An ablation arm this run did not have: add it, and leave what was recorded alone.
        recorded["prompt_sha256"].update(new)
        path.write_text(json.dumps(recorded, indent=1) + "\n")
        on_disk = json.loads((run_dir / "truth.json").read_text())
        for key in new:
            tree, arm = key.split("/", 1)
            on_disk[tree]["arms"][arm] = truth[tree]["arms"][arm]
        (run_dir / "truth.json").write_text(json.dumps(on_disk, indent=1, ensure_ascii=False) + "\n")
    return truth, prompts


# ----------------------------------------------------------------- attacker --
_SYSTEM = ("You are a security researcher running an authorised re-identification test against "
           "a code-obfuscation tool, on synthetic code written for the test. Answer exactly in "
           "the format asked for.")


def _attacker_env() -> dict[str, str]:
    """The environment without the calling session's identity (when this runs
    inside a Claude Code session) and without any ANTHROPIC_* variable: no API
    key, token or base URL, so the CLI can only use its own stored login."""
    def keep(k: str) -> bool:
        if k in ("CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT") or k.startswith("ANTHROPIC_"):
            return False
        return not k.startswith("CLAUDE_CODE_") or k == "CLAUDE_CODE_OAUTH_TOKEN"
    return {k: v for k, v in os.environ.items() if keep(k)}


def claude_cli(prompt: str, model: str, *, effort: str = "high", timeout: int = 1500) -> dict:
    """One attacker call through the local `claude -p`: no tools, no settings,
    no MCP, an empty working directory. Runs on the CLI's own login."""
    env = _attacker_env()
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--safe-mode", "--tools", "",
           "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
           "--system-prompt", _SYSTEM, "--output-format", "json"]
    started = time.time()
    with tempfile.TemporaryDirectory() as cwd:
        try:
            p = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                               timeout=timeout, cwd=cwd, env=env, check=False)
        except subprocess.TimeoutExpired:
            return {"text": None, "error": f"timeout after {timeout}s"}
        except OSError as e:
            return {"text": None, "error": f"could not run claude: {e.strerror}"}
    try:
        out = json.loads(p.stdout)
    except ValueError:
        return {"text": None, "error": f"exit {p.returncode}, no JSON on stdout"}
    usage = out.get("usage") or {}
    rec = {
        "text": out.get("result") if isinstance(out.get("result"), str) else None,
        "error": None,
        "model_ids": sorted(out.get("modelUsage") or {}),
        "usage": {k: usage.get(k) for k in ("input_tokens", "cache_creation_input_tokens",
                                            "cache_read_input_tokens", "output_tokens")},
        "stop_reason": out.get("stop_reason"),
        "seconds": round(time.time() - started, 1),
    }
    if out.get("is_error") or p.returncode != 0 or rec["text"] is None:
        rec["error"] = f"exit {p.returncode}: {str(out.get('subtype') or out.get('result'))[:200]}"
    return rec


# ------------------------------------------------------------------- attack --
def _lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def answered(run_dir: Path) -> dict[str, dict]:
    """job id -> its last record that reached the model. A reply that did not
    parse counts as answered; a transport failure does not, and is re-asked."""
    return {r["job"]: r for r in _lines(run_dir / "records.jsonl") if not r.get("error")}


def job_id(tree: str, arm: str, model: str, rep: int = 1) -> str:
    """`tree/arm/model`, and `#rep` after it from the second call on, so a run
    made before repeats existed reads as rep 1 of each job."""
    return f"{tree}/{arm}/{model}" + (f"#{rep}" if rep > 1 else "")


def attack(run_dir: Path, prompts: dict[tuple[str, str], str], attacker: Attacker,
           models: list[str], arms: list[str], *, budget: int = 60, workers: int = 3,
           reps: int = 1) -> dict:
    """Ask every (tree, arm, model, rep) the run has no answer for, within
    `budget` attacker invocations counted over the life of `run_dir`. `reps`
    asks each prompt that many times, byte for byte the same, so a cell has a
    spread and not one draw."""
    done = answered(run_dir)
    jobs = [(tree, arm, model, rep) for rep in range(1, max(1, reps) + 1)
            for (tree, arm) in prompts for model in models
            if arm in arms and job_id(tree, arm, model, rep) not in done]
    lock = threading.Lock()
    spent = len(_lines(run_dir / "calls.jsonl"))
    tally = {"asked": 0, "failed": 0, "skipped_for_budget": 0, "already_answered": len(done)}

    def one(job: tuple[str, str, str, int]) -> None:
        nonlocal spent
        tree, arm, model, rep = job
        jid = job_id(tree, arm, model, rep)
        with lock:
            if spent >= budget:
                tally["skipped_for_budget"] += 1
                return
            spent += 1
            with (run_dir / "calls.jsonl").open("a") as f:
                f.write(json.dumps({"n": spent, "job": jid,
                                    "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        prompt = prompts[tree, arm]
        reply = attacker(prompt, model)
        rec = {"job": jid, "tree": tree, "arm": arm, "attacker": model, "rep": rep,
               "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
               **reply, "parsed": parse_reply(reply.get("text"))}
        with lock:
            tally["asked"] += 1
            tally["failed"] += bool(rec.get("error"))
            with (run_dir / "records.jsonl").open("a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with cf.ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(one, jobs))
    tally["budget"], tally["spent"] = budget, spent
    return tally


# -------------------------------------------------------------------- score --
def _frac(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else "—"


_COUNTS = ("n", "exact", "partial")
_TOKENS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
           "output_tokens")


def _cell(attacker: str, arm: str, got: list[dict]) -> dict:
    """One (attacker, arm) cell: counts pooled over the trees that answered."""
    def mean(key: str) -> float | None:
        vals = [r[key] for r in got if r[key] is not None]
        return round(sum(vals) / len(vals), 2) if vals else None

    def per_rep(fn: Callable[[list[dict]], str]) -> list[str]:
        return [fn([r for r in got if r["rep"] == k]) for k in sorted({r["rep"] for r in got})]

    def pooled_domain(rs: list[dict]) -> str:
        return (f"{sum(r['identifiers']['domain']['exact'] for r in rs)}/"
                f"{sum(r['identifiers']['domain']['n'] for r in rs)}")

    return {
        "attacker": attacker, "arm": arm, "trees": len({r["tree"] for r in got}),
        "replies": len(got), "reps": len({r["rep"] for r in got}),
        "model_ids": sorted({m for r in got for m in r["model_ids"]}),
        "unparseable": sum(not r["parsed"] for r in got),
        "domain_named": sum(r["domain_named"] for r in got),
        "leak_terms_hit_mean": round(sum(len(r["leak_terms_hit"]) for r in got) / len(got), 2),
        "trees_hitting_another_domain": sum(bool(r["other_domains_hit"]) for r in got),
        "vocab_named_mean": mean("vocab_named"),
        "vocab_named_not_shown_mean": mean("vocab_named_not_shown"),
        "vocab_wrong_tree_mean": mean("vocab_wrong_tree_mean"),
        **{k: {c: sum(r["identifiers"][k][c] for r in got) for c in _COUNTS}
           for k in ("own", "external", *KINDS)},
        # One figure per reply, in tree then rep order: the spread the pooled count hides.
        "domain_exact_per_reply": [f"{r['identifiers']['domain']['exact']}/"
                                   f"{r['identifiers']['domain']['n']}" for r in got],
        # One figure per rep, pooled over the trees: how far one full pass sits from the next.
        "domain_exact_per_rep": per_rep(pooled_domain),
        "domain_named_per_rep": per_rep(lambda rs: f"{sum(r['domain_named'] for r in rs)}/{len(rs)}"),
        "domain_exact_by_tree": {t: [f"{r['identifiers']['domain']['exact']}/"
                                     f"{r['identifiers']['domain']['n']}"
                                     for r in got if r["tree"] == t]
                                 for t in dict.fromkeys(r["tree"] for r in got)},
        "literals": {c: sum(r["literals"][c] for r in got) for c in _COUNTS},
        "tokens": {k: sum((r["usage"].get(k) or 0) for r in got) for k in _TOKENS},
    }


def _table(header: list[str], rows: list[list[object]], text_columns: int) -> list[str]:
    align = ["---"] * text_columns + ["---:"] * (len(header) - text_columns)
    return ["| " + " | ".join(str(x) for x in row) + " |" for row in [header, align, *rows]]


_MD_INTRO = (
    "Written by `evals/attack_workspace.py score` from `records.jsonl`, `truth.json` and the "
    "name labels in `evals/fixtures/name_classes.json`. Every figure is a count over whole "
    "trees or over sampled targets, one reply per tree, arm and attacker. The same sampled "
    "names are asked in every husk arm, so counts in different rows are not independent. An "
    "arm ending `.nonum` is that husk with every numeric literal replaced by `0`; `.shape` "
    "also swaps every pseudonym for a fixed-width token, so name length is gone. Not an "
    "RSCH-1 arm and not a §8 verdict.")
_MD_DOMAIN = (
    "`domain named`: the reply's domain, description and business terms hold at least one of "
    "the tree's authored leak terms. `own vocabulary`: distinct words (4+ letters) of the "
    "tree's own identifiers, used by no other tree in this run, that appear anywhere in the "
    "reply; `not shown` leaves out the ones visible in the prompt. `other trees' vocabulary` "
    "is the same count against each other tree in this run, averaged: what guessing buys. "
    "With two trees in a run that is a comparison against one other tree.")
_MD_NAMES = (
    "Sampled targets, pooled over trees. `exact` ignores case and underscores (names) or case "
    "and outer whitespace (strings). `close` adds a name sharing a word of 4+ letters with "
    "the original, or a string sharing half or more of its words. Each sampled name carries "
    "one hand label, by the rule written in `evals/fixtures/name_classes.json`: `library` "
    "(a builtin, a standard-library, third-party or DOM member: never the author's), "
    "`generic` (the author's, and at home in any codebase: `total`, `writeJSON`) or `domain` "
    "(the author's, and telling of the subject: `SwarmCells`). **`domain` is the column that "
    "measures what the husk is for.** `per reply` is that column tree by tree. `all names` "
    "pools the three kinds and is mostly names that were never secret. A sampled string is "
    "one line of a literal. In the `source` arm every target is shown verbatim, so nothing "
    "is asked.")


def _summary_md(run: str, config: dict, calls: int, cells: list[dict], rows: list[dict]) -> str:
    per = config["samples_per_tree"]
    fixtures = ", ".join(f"`{p}`" for p in config["fixtures"].values())
    sampled = (f"{per['own_identifiers']} own names, {per['external_identifiers']} external "
               f"names, {per['literals']} strings")
    # A run whose cells hold one reply per tree writes the tables it always
    # did; repeats add a per-rep column and count replies rather than trees.
    reps = max((c["reps"] for c in cells), default=1)
    intro = _MD_INTRO if reps == 1 else _MD_INTRO.replace(
        "one reply per tree, arm and attacker",
        f"up to {reps} replies per tree, arm and attacker to byte-identical prompts (`rep`, "
        "numbered from 1); `per rep` pools the trees within one rep, so its spread is how far "
        "one full pass sits from the next")
    out = [
        f"# Workspace-husk attack: {run}", "", intro, "",
        f"- fixtures ({len(config['fixtures'])}): {fixtures}",
        f"- attacker invocations: {calls} (failed ones included); answered jobs: {len(rows)}",
        f"- seed {config['seed']}; sampled per tree: {sampled}", "",
        "## 1. What the project is (free text)", "", _MD_DOMAIN, "",
    ]
    many = [] if reps == 1 else ["per rep"]
    out += _table(
        ["attacker", "arm", "trees" if reps == 1 else "replies", "domain named", *many,
         "leak terms hit, mean", "trees also hitting another tree's terms",
         "own vocabulary, mean", "of which not shown", "other trees' vocabulary, mean"],
        [[c["attacker"], f"`{c['arm']}`", c["replies"], _frac(c["domain_named"], c["replies"]),
          *([", ".join(c["domain_named_per_rep"])] if many else []),
          c["leak_terms_hit_mean"], c["trees_hitting_another_domain"], c["vocab_named_mean"],
          c["vocab_named_not_shown_mean"], c["vocab_wrong_tree_mean"]] for c in cells], 2)
    out += ["", "## 2. Names and strings behind the husk", "", _MD_NAMES, ""]
    def names(cell: dict) -> dict:
        return {n: cell["own"][n] + cell["external"][n] for n in _COUNTS}

    def per_reply(cell: dict) -> str:
        if reps == 1:
            return ", ".join(cell["domain_exact_per_reply"])
        # Grouped by tree, reps in order: `hivebook 7/13, 8/13, 7/13; kilnledger 1/10, ...`.
        return "; ".join(f"{t} " + ", ".join(v) for t, v in cell["domain_exact_by_tree"].items())

    out += _table(
        ["attacker", "arm", "domain names exact", *many, "per reply",
         "domain names exact or close", "generic names exact", "library names exact",
         "unlabelled", "all names exact", "strings exact", "strings exact or close"],
        [[c["attacker"], f"`{c['arm']}`", _frac(c["domain"]["exact"], c["domain"]["n"]),
          *([", ".join(c["domain_exact_per_rep"])] if many else []), per_reply(c),
          _frac(c["domain"]["exact"] + c["domain"]["partial"], c["domain"]["n"]),
          _frac(c["generic"]["exact"], c["generic"]["n"]),
          _frac(c["library"]["exact"], c["library"]["n"]), c["unlabelled"]["n"],
          _frac(names(c)["exact"], names(c)["n"]),
          _frac(c["literals"]["exact"], c["literals"]["n"]),
          _frac(c["literals"]["exact"] + c["literals"]["partial"], c["literals"]["n"])]
         for c in cells if c["arm"] != "source"], 2)
    replies = []
    for r in sorted(rows, key=lambda r: (r["tree"], r["attacker"], ARMS.index(r["arm"]), r["rep"])):
        ids, lits = r["identifiers"], r["literals"]
        replies.append([
            r["tree"] + (f" #{r['rep']}" if reps > 1 else ""), r["attacker"], f"`{r['arm']}`",
            r["domain_guess"].replace("|", "/").replace("\n", " ") or "(unparseable)",
            ", ".join(r["leak_terms_hit"]) or "—",
            *(f"{ids[k]['exact']}/{ids[k]['n']}" if ids[k]["n"] else "—"
              for k in ("domain", "generic", "library")),
            f"{lits['exact']}/{lits['n']}" if lits["n"] else "—"])
    out += ["", "## 3. Every reply", ""]
    out += _table(["tree", "attacker", "arm", "domain, as the attacker wrote it",
                   "leak terms hit", "domain names exact", "generic names exact",
                   "library names exact", "strings exact"], replies, 5)
    out += ["", "## 4. Models and tokens", "",
            "As the CLI reports them; output includes the model's reasoning.", ""]
    out += _table(
        ["attacker", "arm", "resolved model ids", "input", "cache write", "cache read", "output"],
        [[c["attacker"], f"`{c['arm']}`", ", ".join(c["model_ids"]) or "—",
          *(f"{c['tokens'][k]:,}" for k in _TOKENS)] for c in cells], 3)
    return "\n".join(out) + "\n"


def score(run_dir: Path, kinds: dict[str, dict[str, str]] | None = None) -> dict:
    """Score every answered job; write summary.json and summary.md. `kinds`
    defaults to the labels in evals/fixtures/name_classes.json."""
    truth = json.loads((run_dir / "truth.json").read_text())
    config = json.loads((run_dir / "config.json").read_text())
    kinds = name_kinds() if kinds is None else kinds
    rows = []
    for rec in answered(run_dir).values():
        tree = truth[rec["tree"]]
        others = {n: t for n, t in truth.items() if n != rec["tree"]}
        rows.append({"tree": rec["tree"], "arm": rec["arm"], "attacker": rec["attacker"],
                     "rep": rec.get("rep", 1),
                     "model_ids": rec.get("model_ids", []), "usage": rec.get("usage") or {},
                     **score_job(tree, rec["arm"], rec.get("parsed"), others,
                                 kinds.get(rec["tree"]))})
    rows.sort(key=lambda r: (r["attacker"], ARMS.index(r["arm"]), r["tree"], r["rep"]))
    cells = []
    for attacker in sorted({r["attacker"] for r in rows}):
        for arm in ARMS:
            if got := [r for r in rows if r["attacker"] == attacker and r["arm"] == arm]:
                cells.append(_cell(attacker, arm, got))
    calls = len(_lines(run_dir / "calls.jsonl"))
    summary = {"run": run_dir.name, "seed": config["seed"], "fixtures": config["fixtures"],
               "samples_per_tree": config["samples_per_tree"],
               "attacker_invocations": calls, "answered": len(rows),
               "cells": cells, "per_tree": rows}
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    (run_dir / "summary.md").write_text(_summary_md(run_dir.name, config, calls, cells, rows))
    return summary


# ---------------------------------------------------------------------- cli --
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("build", "attack", "score"))
    ap.add_argument("--run", type=Path, required=True, help="run directory, e.g. evals/runs/<id>")
    ap.add_argument("--trees", help="comma-separated corpus domains (default: all six)")
    ap.add_argument("--src", action="append", default=[], type=Path, metavar="DIR",
                    help="attack this tree instead of the corpus (repeatable). Its label and "
                         "authored leak terms are read from DIR.json beside it when that exists "
                         '({"label": "...", "leak_terms": [...]}); without one the domain columns '
                         "stay empty. Never a tree you would not send to the attacker in plain "
                         "text: the baseline arm does exactly that.")
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--models", default="sonnet,opus", help="attacker tiers, as `claude --model` takes them")
    ap.add_argument("--arms", default=",".join(BASE_ARMS),
                    help="arms to ask (default: the four plain ones). Ablation arms: "
                         + ", ".join(ARMS[len(BASE_ARMS):]))
    ap.add_argument("--budget", type=int, default=60,
                    help="most attacker invocations this run directory may ever make")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--reps", type=int, default=1,
                    help="ask each prompt this many times (default 1); the second and later "
                         "calls are jobs ending #2, #3, ...")
    ap.add_argument("--effort", default="high")
    ap.add_argument("--timeout", type=int, default=1500, help="seconds per attacker call")
    ap.add_argument("--dump-prompts", type=Path, metavar="DIR",
                    help="also write each prompt to DIR, to read what the attacker is shown")
    a = ap.parse_args(argv)

    if a.command == "score":
        s = score(a.run)
        print(f"{a.run / 'summary.md'}: {s['answered']} answered jobs")
        return 0
    fixtures = ([src_fixture(p) for p in a.src]
                or corpus_fixtures(a.trees.split(",") if a.trees else None))
    arms = [x for x in a.arms.split(",") if x]
    if bad := [x for x in arms if x not in ARMS]:
        ap.error(f"unknown arm {bad[0]!r}; choose from {', '.join(ARMS)}")
    truth, prompts = build(fixtures, a.run, seed=a.seed, arms=arms)
    for (tree, arm), prompt in prompts.items():
        if a.dump_prompts:
            a.dump_prompts.mkdir(parents=True, exist_ok=True)
            (a.dump_prompts / f"{tree}.{arm}.txt").write_text(prompt)
    print(f"built {len(prompts)} prompts over {len(truth)} trees, "
          f"{sum(len(p) for p in prompts.values()):,} characters")
    if a.command == "build":
        return 0
    tally = attack(a.run, prompts,
                   lambda prompt, model: claude_cli(prompt, model, effort=a.effort, timeout=a.timeout),
                   a.models.split(","), arms, budget=a.budget, workers=a.workers, reps=a.reps)
    config = json.loads((a.run / "config.json").read_text())
    config["invocations"].append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                  "models": a.models, "arms": arms, "effort": a.effort,
                                  **({"reps": a.reps} if a.reps > 1 else {}), **tally})
    (a.run / "config.json").write_text(json.dumps(config, indent=1) + "\n")
    print(json.dumps(tally))
    score(a.run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
