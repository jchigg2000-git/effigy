# effigy — Decisions

Append-only. One entry per ship or per decision that changes direction. **Supersede, never
silently rewrite** — a decision that is later reversed gets a new entry that names and supersedes
the old one; the old entry stays. Roadmap items cite entries by date + title.

## 2026-04-30 (approx.) — Retire `crumb_level` as `llm-translation`'s target-selection knob

The four-level "crumb" gradient did not produce a meaningful privacy/utility gradient on capable
models — the levels collapsed into "which target the deterministic picker happens to land on,"
and a privacy-leak inversion was found where levels designed for closer translation leaked more
source-domain structure. Replaced with a flat, explicit target-domain catalog
(`options.target_id` / `options.target_domain`). `crumb_level` is still accepted on the
`llm-translation` endpoint for contract uniformity but is unused. Source: `docs/handoffs/
06-llm-translation-target-catalog.md`, `docs/draft-1.md` §6.3, `algorithmTests.md`
"Re-evaluation: qwen2.5-coder:14b".

## 2026-08-07 — Install ROADMAP.md/DECISIONS.md triad; keep build-history handoffs in place

`docs/handoffs/01-06` are actively indexed by `README.md` as "the build history," not orphaned
session-status docs — kept in place rather than folded/staged, unlike the sweep's default
handling of `HANDOFF*`-named files. Only `rerun-llm-test.md` (an orphaned, zero-inbound-ref
completed eval task whose result duplicates into `algorithmTests.md`) was staged.

## 2026-08-19 — `fpe` stops shipping its own decryption key; alphabet gains `_`

`_load_key()` returned a constant baked into `app/solutions/fpe.py` whenever `FPE_KEY` was unset
— the documented default. Because pyffx's Feistel is invertible and the alphabet is fixed, that
made every default-config husk decryptable by anyone holding the source, falsifying `README.md`'s
"unrecoverable without the key" for the path everyone actually ran. Demonstrated by round-tripping
`handleMemberLookup` from the published constant. Now: a malformed `FPE_KEY` raises instead of
falling back; production fails closed; the default is a random per-process key; the old constant
survives only behind `FPE_DEMO_KEY=1` so recorded outputs stay reproducible.

Separately, `_ALPHABET_MIXED` excluded `_` while `_IDENT_RE` admitted it, so the sanitizer folded
`_` onto `H` (`ord("_") % 62 == 33`) and `foo_bar`/`fooHbar` enciphered identically to `k9pHwWF`.
The re-identification map was built by a dict comprehension, so one original was dropped silently
and `/dehusk` rewrote diagnoses with the wrong identifier. The alphabet now includes `_`, and a
reverse index raises on collision when a map is requested. Pseudonyms changed once, in this
commit. Source: `LIMITATIONS.md`, `husk-api/tests/test_fpe.py`.

## 2026-08-19 — Drop the vendored fixtures; the results file dies with its corpus

`membership/` and `testCode/` were third-party-derived fixtures carried as translation test
inputs. They are not this project's code to publish, so they were removed rather than carried
into a public repository, along with every path, identifier and vocabulary that described them.

Two things went with them that were not in the original scope, on the same reasoning.

**The dogfood husk tree** (`evals/runs/20260819-dogfood-sibling/husk/`). It was committed on the
strength of its measurements, and the measurements are what condemned it: every file returned
lines of a *private sibling repo* byte-identical — 118 of 162 in `sources/source_a.py`, which the
service reported as a success and never transformed at all, plus 124, 85, 67 and 47 in the
others. `source_a.py` also carried real regulatory-filing identifiers. Its `RESULT.md` keeps every number; the
husks added no evidence the write-up lacked.

**`algorithmTests.md`'s verdicts.** Every input path in them pointed into the superseded tree, so they
could not be reproduced or located. Rewritten from committed `evals/runs/` records rather than
migrated — rewriting evidence to survive a change in the thing it measured is the failure mode
its own editor's note existed to prevent. The cost is stated in the file: **`fpe` and
`literal-tagging` held `viable-with-caveats` verdicts that have not been re-earned, and are now
unmeasured rather than previously-passing.**

`docs/handoffs/02,03,04` were **annotated, not rewritten** — root `CLAUDE.md` keeps `01-06` as
the per-component build record.

## 2026-08-19 — Build the corpus to six domains rather than weaken RSCH-1's design

**Context.** `evals/preregistration.md` was committed frozen and unrun. Its §2 requires **K ≥ 6
distinct source domains** and calls that "a precondition for this pre-registration being meaningful
at all," because against a single-domain corpus an attacker that ignores its input and always
answers that one domain scores 100%. The corpus was `corpus/stacks/` alone — one domain, 22
artifacts. `evals/domains.json` already named the six intended source domains; five had no
artifacts. Amendment A1's selection/held-out split could not be drawn either.

**Decision.** Build the five missing domains rather than relax §2. `corpus/DOMAINS.md` is the build
contract; `evals/verify_domains.py` is the mechanical gate. Result: **72 artifacts, 64 inside the
40–400-line envelope** against a target of 48, three domains per split.

**Three sub-decisions worth not relitigating.**

1. **Each domain gets its own architecture, not `stacks` with the vocabulary swapped.** The BLIND
   arm hands the attacker a structure-only stub. If all six shared one architecture, BLIND would sit
   at chance *by construction*, every point of husk accuracy above it would be attributed to
   vocabulary, and the husk would get credit for closing a channel the corpus never opened. Measured
   after the fact: relative spread across the six domain means is 0.17–0.53 per counter — similar in
   kind, no giveaway.

2. **The five new domains are syntactically valid but not buildable, and that is a stated limit.**
   No `go.sum`, no lockfiles, no tests, no seed data. Sound *for this experiment specifically*
   because the attacker sees one file's contents and nothing else (amendment A3.2), so buildability
   is invisible at the item level. **Not** sound for the defect-detection evaluation, which stays on
   `stacks`. Recorded in `corpus/README.md` so it is not filed as a gap later.

3. **The five implement invented local interchange formats, never real published standards.**
   `stacks` implements a real one (MARC 21) and that is already the corpus's single known worst case
   for re-identification — `LIMITATIONS.md` §2 records a frontier model recovering "MARC 21 /
   library catalog" from parsing constants alone. Five more real standards would bake the worst case
   into the aggregate and make the headline a statement about public-standard parsers rather than
   about husking.

Superseded by nothing. See `evals/preregistration.md` amendment A3, appended before the first run.

## 2026-08-30 — Drop `docs/Effigy_Technical_Abstract.pdf` rather than annotate it

The abstract was written before the evidence and five of its claims are now contradicted by this
repository's own code and results:

1. *"The output is unrecoverable: no inversion exists, no re-identification path is preserved."*
   `POST /dehusk` (`husk-api/app/main.py:93`) reverses a husk's identifiers from a caller-supplied
   pseudonym map obtained via `options.emit_map` — a re-identification path the product
   deliberately offers. `fpe` is key-invertible besides; `LIMITATIONS.md` F7 records a worked decrypt.
2. *"a two-layer transformation … k-anonymity, differential privacy noise injection."* Neither is
   implemented. `husk-api/` contains no k-anonymity, differential-privacy, Laplace or epsilon
   machinery of any kind.
3. *"The format supports configurable crumb levels."* `llm-translation` ignores the parameter —
   `husk-api/app/solutions/llm_translation.py`'s `husk()` reads `crumb_level is unused` and
   `del crumb_level`. Target selection is from a flat catalog.
4. *"conformance testing verifies [the crumb-level bounds]."* The verifier is specified and unbuilt.
5. *"The husk does not leak organizational identity."* RSCH-1B measured architecture alone
   recovering the source domain at +0.24 over a permuted null (p≈0.002).

**Decision: remove the file, do not ship an erratum.** It is a ReportLab binary with no source in
the tree, so it cannot be corrected in place; an erratum covering five claims would be longer than
the abstract and would leave a document whose headline privacy guarantee is false in the
repository anyway. `docs/working-paper.md` and `LIMITATIONS.md` are the accurate, maintained
statements of the same material, and the abstract was an orphan — nothing linked it but one
incidental line in a historical ROADMAP handoff block.

## 2026-08-31 — Regenerate the one drifted manifest entry, having established it is bookkeeping

`evals/run_eval.py --verify` failed on `corpus/tailwatch/api/internal/ingest/localdirective.go`:
the manifest recorded 11391B/347L, the file on disk is 11635B/349L. Regenerating a digest to make
a failing check pass is normally the exact failure mode this repo names — "rewriting evidence to
survive a change in the thing it measured" — so it was refused once and investigated instead.

It is not that, and the deciding fact is the recorded `git_blob_oid`:

- The manifest's recorded blob `041b4980…` **does not exist in this repository at any commit.**
  The version it describes was never committed. The file and the manifest were written in the
  *same* commit that built the six-domain corpus, and the file was never modified after, so `--refresh-manifest`
  simply ran before the last edit to that one file. A build-order slip, not drift.
- Therefore the committed file is what every consumer has ever read. No measurement was taken
  against the version the manifest describes, because that version was never available to take one.
- Exactly **1 of 72** artifacts was affected — not systemic.
- No run record pins the **per-artifact** digest, and `corpus/PATHOLOGY.md` anchors its nine
  defects in `corpus/stacks/` only, so no anchor could be erased by the refresh.
- **Correction, found in review:** eight run `config.json` files — including both headline runs,
  `20260819T182111Z-rsch1-held-out` (RSCH-1) and `20260820T021753Z-rsch1-held-out` (RSCH-1B) — do
  pin the **whole-manifest** digest, and this refresh moves it:
  `20b5e3d622635f4fd25787c0089dbd2852156ab2d62fe7bc14fe4025ff7c6fa0` →
  `ed6f3ef1bc97bbd021769d08617693b2a3ad413e4200a687939c30cd3b5a5531`. Both are recorded here so an
  old config still maps to the manifest document that was current when it ran. What this costs is
  the ability to confirm "this run's manifest == the manifest in the tree" by hash; it does not
  change what those runs measured, because they read the files on disk and the disk files are
  unchanged — the refreshed entry describes a version that was never in the tree. An older pin,
  `fc7c27d08c79e5b6fe5547b6920e6fee0a79d408c45a3da213e17c366d87ab4e`, shows this digest had already
  drifted across manifest revisions before now.
- The file parses clean and is `gofmt`-clean.

**Decision: regenerate via the documented path** (`evals/run_eval.py --refresh-manifest`, which
`corpus/DOMAINS.md` §7 already prescribes after generation, and which deliberately preserves the
authored `domains` block so a refresh cannot reset the privacy eval's ground truth). The resulting
diff is four derived fields on one entry; artifact count, ordering, paths and `domains` are
byte-identical. `--verify` now reports OK on all 72.

## 2026-09-01 — Publication addendum: references that do not resolve in the published tree

Written for the public flip. Entries above are left exactly as written, per this file's rule; this
entry records what a reader of the published tree cannot follow, and what they can check instead.

- **The 2026-04-30 entry** cites an `algorithmTests.md` section, "Re-evaluation:
  qwen2.5-coder:14b". That section was deleted in the 2026-08-19 rewrite (see "Drop the vendored
  fixtures" above and the banner at the top of `algorithmTests.md`). The 14B verdict now survives
  only as a disclaimed aside at the end of that file's "`llm-translation` — model scale, and a
  reversal" section.
- **The 2026-08-31 entry** reasons from commit and blob history ("does not exist in this repository
  at any commit", "written in the same commit that built the six-domain corpus"). Those claims were
  made against the full development history; the published tree is a single root commit, so they
  cannot be re-derived from it. What a reader can still check: `git cat-file -e 041b4980` fails
  here too, and `python3 evals/run_eval.py --verify` reports OK on all 72 artifacts.
- **Every commit SHA** cited in this file, in `ROADMAP.md`, in `algorithmTests.md` and under
  `evals/runs/` identifies the pre-publication history and will not resolve. `evals/README.md`
  § "Commit references under `evals/runs/` do not resolve" is the standing disclosure.

## 2026-09-26 — Audit fixes ship; affected published figures get errata, not rewrites

**Context.** A four-lane audit of the husking solutions, the service, the statistics and the eval
harness produced 37 findings, all reproduced, with each lane re-checked by a second reviewer. The
largest: `run_rsch1.py` switched the post-condition gate off for its ungated arm by editing
process-wide environment variables from worker threads, so 89 of 90 "gated" `llm-translation`
husks in `20260819T182111Z` were built with the gate off. Others mean committed artifacts no longer
match what the code produces (tokenizer defects in `fpe` and `literal-tagging`; a TS canonicaliser
that let 8 of 60 RSCH-1B artifacts keep an authored comment), or move published figures in the
third or fourth decimal.

**Decision.**

1. **Ship the fixes for 33 findings**, 6 of them in part, each with a regression test that fails on
   the old code. `husk-api` tests went from 69 to 93, and a new `evals/tests` suite has 20.
2. **Do not rewrite a published figure.** Each affected figure keeps its value in `LIMITATIONS.md`,
   `README.md` and `ROADMAP.md`, with a pointer to a numbered erratum (E1–E17) at the top of
   `LIMITATIONS.md` that says what was wrong, gives the corrected value or why it needs a re-run,
   and says whether a verdict changes. None does. A statement that was simply false ("the gate
   refused nothing, 90/90 ok"; "the open-ended endpoint was not run"; a leak channel "now closed")
   is struck through with a dated correction, never deleted.
3. **Leave committed run artifacts as they were run.** Where today's code would produce something
   different (E7, E10), that is recorded, not repaired. The one exception is
   `20260819T182111Z-rsch1-held-out/kappa_worksheet.jsonl`, regenerated in place because it showed
   the wrong attacker's guess on 57 of 98 rows and none of its 98 labels had been filled in (E13).
   No κ had been computed from it.
4. **Re-run nothing.** Each figure that needs a re-run (the gated `llm-translation` arm; a clean
   RSCH-1B re-attack; regenerated `fpe` and `literal-tagging` arms) costs model calls, which is the
   owner's call. `ROADMAP.md` §0 lists them with call counts and rough costs. Committed runs record
   the rewriter's token usage in artifact metas but not the attackers' or the judge's, so the
   attacker share is estimated from RSCH-1's average (~$43 over 1,475 calls); the harness records
   attacker and judge usage from now on.
5. **Some `fpe` pseudonyms change again** (the 2026-08-19 entry above said they changed once). A
   map saved under an existing `FPE_KEY` goes stale for tokens that are now cycle-walked to a
   usable pseudonym, the Go and Python keywords now spared, number tails and non-ASCII tokens
   (`LIMITATIONS.md` §6). The alternative was husks that do not parse: 18 of 18 committed Go `fpe`
   husks fail `gofmt -e`.

**Deferred to the owner, and why.**

- **SVC-2** — the gate cannot see copied comments and never judges an input under 12 code lines.
  Fixing it changes what the gate refuses (about 6 of 93 recorded passing husks), and it can be
  calibrated only on the Go/TS runs because the Python calibration trees were removed.
- **SOL-6** — `fpe` enciphers JSX prose with the code's key, so one guessed word unmasks an
  identifier. No regex-only fix is safe; the owner has to choose between passing JSX text through
  and enciphering it under a separate key.
- **SOL-8** — `literal-tagging` import paths lose their identity across files. A design item: opt-in
  keyed segments would work, but relative imports need a file path the API does not carry.
- **STAT-8** — replicated `llm-translation` cells get Wilson intervals about 30% too narrow.
  Preregistration §9 registers Wilson, so replacing it would be an unregistered deviation; adding a
  descriptive column or a note is the owner's choice.

**Also not done, deliberately.** STAT-2/HAR-8: moving the A4.1 permutation to §6.1's denominator
changes a registered rule, so only a corrected docstring and a §2b note shipped; switching needs a
dated amendment (A5), and the preregistration is append-only and the owner's. Where
`evals/preregistration.md` quotes an affected figure (0.276, 26 of 29, +0.439) it is left as
written, and `evals/structure_probes.json` is not regenerated.

Superseded by nothing.

## 2026-12-03 — Blind-edit workspace: choices made unattended, awaiting ratification

**Status: NOT RATIFIED.** Every choice below was made by a build agent working unattended, with
no owner input. They are recorded so they can be reversed, not as settled policy.

**Context.** The service husks one string and maps a diagnosis back. Three of the README's status
items were about what that leaves out: nothing husked file paths, the deterministic solutions did
not compose outside the eval harness, and multi-file husking existed only in `evals/`. A tree-level
CLI closes those mechanically and adds a write path: edits made to the husk land on the source.

**Decisions.**

1. **A CLI and a module, not an API solution.** `husk-api/app/workspace.py` and `app/cli.py`, with
   a launcher `./effigy`. The HTTP contract, the three solutions' output and the UI are unchanged.
   `fpe` gained `options.spare` and two internal hooks; no pseudonym changes for existing callers.
2. **Paths share the identifier cipher.** A directory, the import path that names it and the
   package identifier in code get one pseudonym, so the husk resolves against itself without a
   model call (`evals/husk_paths.py` needs one). The cost is that a path word and an identifier are
   linkable, which is the point.
3. **Line-preserving placeholders, tree-wide numbering.** A literal or comment of N lines stays N
   lines, so husk line N is source line N and landing can copy untouched lines from the source
   rather than re-derive them. One content gets one placeholder across files, so duplication
   across files stays visible. Where `fpe` can read the code embedded in a literal (f-strings,
   JS templates, C# holes, Kotlin templates) the code stays and only the text around it is hidden,
   so a rename reaches it; the hole's format spec stays plain. Any other literal that embeds code
   is hidden whole.
4. **Fail closed per file on an exact round trip.** A file whose husk does not reverse byte for
   byte is left out and reported. This is a reversibility check, not the verifier of
   `docs/working-paper.md` §4.2 and not a privacy check.
5. **Plain by default: external import paths, numeric literals, tool-directive comments.** Hiding
   external imports would cost the reviewer the technology stack; changing numbers would change
   behaviour. `--protect` is the backstop. This is the choice most worth a second look: §3 of
   `LIMITATIONS.md` calls numeric keys the strongest re-identification handle.
6. **`--keep-external-names` is opt-in and a text scan.** Stricter by default, in the spirit of
   the allowlist's "when in doubt, strip".
7. **A random key per run when `FPE_KEY` is unset**, rather than the service's process key or a
   demo key from `.env`. The state directory reverses the husk, so the key is not needed again.
8. **One spared list per tree.** The union of the lists `fpe` spares for each language present,
   plus the two-letter string-prefix shapes, passed as `options.spare`. Without it a mixed-language
   tree gave one name two treatments, and a two-letter pseudonym glued to a quote could read as a
   string prefix (observed during the build: 2 of 40 keys refused one file of `evals/`).

**What this does not decide.** Whether a workspace husk protects anything. It is unmeasured, and
its nearest measured relatives fail RSCH-1 (`LIMITATIONS.md` §4.1 item 1).

Superseded by nothing.

## 2026-12-03 — Blind-edit workspace keeps numbers and external import paths plain by default

**Ratified by you** (`/ask-me` chip selection). Your words: "Keep plain".
The fork: whether `effigy husk` leaves numeric literals and external import paths in plain text by
default, or hides them unless opted out (item 5 of the 2026-12-03 "choices made unattended" entry above,
set against `LIMITATIONS.md` §3 on numeric keys as a re-identification handle).
Rejected: "Hide by default" (numbers and external imports husked unless opted out); "Never mine —
drop it" (revert the workspace); "Defer".
Scope: this ratifies item 5 only. Items 1–4 and 6 onward of that entry were not put to you and
stay unratified.
