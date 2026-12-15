<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="img/effigy-logo-dark.png">
    <img alt="effigy — preserve the mess, destroy the meaning." src="img/effigy-logo-light.png" width="520">
  </picture>
</p>

# effigy

**Privacy-preserving code-husking for LLMs.** Transform (redact / re-domain)
private source code so an LLM can review its *architecture* while seeing as
little as possible of the secrets, PII, and domain the code actually belongs to
— then, where the transform is reversible, map the diagnosis back to the
original.

> **That is the goal, not a claim about the shipped code.** No single solution
> here achieves it: `fpe` destroys identifiers but passes every string literal
> and comment through verbatim; `literal-tagging` does the reverse. See
> [what each solution actually destroys](#what-each-solution-actually-destroys)
> and `LIMITATIONS.md` before relying on any of this.

## The idea

For organizations whose code is the product (fintech, healthcare, defense,
proprietary trading), the source cannot leave the tenant, and in-tenant models
lag the frontier. effigy's answer is to **husk** the code: preserve the
diagnostic and architectural *pathology* — god-objects, circular dependencies,
layering violations, duplicated error handling, hidden state machines — while
destroying the *content fingerprint* (identifier text, string literals, domain
prose). Because pathology is structural rather than lexical, a consumer LLM's
diagnosis of the husk stays valid for the source.
(See `docs/working-paper.md` §1.)

## Repo map

| Path | What it is |
|------|------------|
| **`husk-api/`** | **The product.** A Python 3.11+ / FastAPI service that runs the husking transforms. Everything else in this repo is either a test corpus or design/research material. |
| `effigy` | Launcher for the **workspace CLI** (`husk-api/app/cli.py`): husk a whole tree, let a model edit the husk, land its edits on the source. Runs from a checkout without installing the package, but needs `husk-api`'s dependencies (`cd husk-api && python3 -m venv .venv && .venv/bin/pip install -e ".[test]"`; the launcher uses that `.venv` when it exists). See [Blind-edit workspace](#blind-edit-workspace). |
| `corpus/` | **The test corpus** — code the husker runs *against*, not part of effigy's product. `corpus/stacks/` is a synthetic public-library inter-branch catalog and circulation app (Go 1.22 + chi + SQLite, React/Vite/TypeScript SPA) generated from its own `SPEC.md`. |
| `evals/` | The evaluation harness, its offline tests (`evals/tests/`) and its committed runs. Every empirical claim in this repo is sourced from `evals/runs/`. |
| `docs/` + root `*.md` | Design and research docs (working paper, algorithm catalog, handoffs, architecture diagrams). |

`corpus/stacks/` builds and tests (Go + vitest). The other five domains are **husking input, not
runnable services** — `corpus/DOMAINS.md` §5 gates them on parsing, not linking, so `go build` in
those trees is expected to fail. See `LIMITATIONS.md` §9.1.

The corpus exists so the husker has realistic, pathology-bearing code to
transform. Its nine deliberate architectural defects are catalogued in
`corpus/PATHOLOGY.md` by symbol anchor. `evals/run_eval.py --verify` re-hashes
every artifact against `evals/corpus/manifest.json`, so any edit to a corpus file
fails the gate; it separately checks that each PATHOLOGY symbol anchor still
resolves somewhere in the corpus. It is deliberately **not** an answer key: no comment names the
defect it sits beside, because reviewers read the labels instead of the code when
they do.

> **Provenance.** The corpus is synthetic and spec-first. `corpus/stacks/` was
> written from `corpus/stacks/SPEC.md` — a 971-line normative spec that fixes the
> module layout, symbol inventory, literal classes and all nine pathologies by
> anchor before a line of it existed. The spec is the contract and the tree was
> generated to satisfy it; `evals/run_eval.py --verify` re-checks that it still
> does. The other five domains in `corpus/` were built the same way against
> `corpus/DOMAINS.md`. No third-party or proprietary code is part of this
> repository. An earlier fixture pair that this corpus replaced was third-party-
> derived and is not published here; results measured against it are not carried
> forward — see the note at the top of `algorithmTests.md`.

## The three husking approaches (as implemented)

All three are registered plugins in `husk-api/app/solutions/`, addressed by slug:

| Slug | Approach | Design ref |
|------|----------|-----------|
| `fpe` | **Format-Preserving Encryption** — deterministic, length-preserving pseudonym for each identifier token; same token → same pseudonym (referential integrity), distinct tokens → distinct pseudonyms (injectivity). *Identifier tokens* are unrecoverable without the key; string literals and comments are **not** enciphered. | O1 |
| `literal-tagging` | **String-Literal Type-Class Tagging** — replaces each string literal with a typed placeholder (`<URL:n>`, `<PATH:n>`, `<MSG:n>`, …); repeated literals get repeated tags. | I3 |
| `llm-translation` | **LLM Domain Translation** — sends the code to an LLM that rewrites it into a *different* problem domain while preserving every architectural pathology. Backend is a configurable OpenAI-compatible endpoint (default: local Ollama). | I4 |

### What each solution actually destroys

Read this before assuming any of them is a complete husk. The two deterministic
solutions destroy exactly the half the other preserves, and they do **not**
compose in the shipped service — `POST /husk/{slug}` runs exactly one solution
and there is no pipeline. (Since 2026-12-03 the [workspace CLI](#blind-edit-workspace)
composes them over a directory tree, outside the HTTP API.)

| | Identifiers | String literals | Comments | Import paths | Structure |
|---|---|---|---|---|---|
| `fpe` | **destroyed** | preserved verbatim | preserved verbatim | preserved verbatim | preserved |
| `literal-tagging` | preserved verbatim | **destroyed** | preserved verbatim | destroyed (they are literals) | preserved |
| `llm-translation` | rewritten | rewritten | rewritten | rewritten | *intended* to be preserved; prompt-only, unverified |

Concretely: an `fpe` husk of Go source still contains its import paths, so the
organization and problem domain remain in plaintext. A `literal-tagging` husk
still contains every type and function name. Whether `llm-translation` removes
enough is exactly the open question — see `LIMITATIONS.md`.

**`crumb_level` (0–3) is a privacy knob** that drives `fpe` (which tokens are
spared vs. ciphered) and `literal-tagging` (placeholder granularity). The
`llm-translation` solution **ignores `crumb_level`** — it accepts the field for
contract uniformity but selects a *target domain* from a catalog instead
(via `options.target_id`, `options.target_domain`, or a deterministic default).

## Running husk-api

The service is **stateless** — no database, no auth, no persistence.

```sh
cd husk-api
uvicorn app.main:app --reload --port 8000
```

Endpoints:

| Method / path | Purpose |
|---------------|---------|
| `GET /health` | Liveness (`{"status":"ok"}`). |
| `GET /solutions` | List registered solutions (slug, name, description). |
| `POST /husk/{slug}` | Husk `input` with the named solution. Set `options.emit_map` on a reversible solution (`fpe`, `literal-tagging`) to also get back the pseudonym→original `reidentify_map`. |
| `POST /dehusk` | Re-identify an LLM's diagnosis of husked code — rewrite pseudonyms back to real identifiers/literals using a `reidentify_map`. Closes the round-trip. |
| `GET /docs` | FastAPI Swagger UI. |
| `GET /ui/` | Static browser UI (also served at `/`). |

Contract (`app/contract.py`):

- **`HuskRequest`** — `input` (string, ≤ 200,000 chars), `crumb_level`
  (int 0–3, default 1), `options` (dict).
- **`HuskResponse`** — `output`, `solution`, `crumb_level`, `meta` (per-solution
  stats).
- **`ErrorResponse`** — `error`, `detail`: `404 unknown_solution`, `500
  solution_failed` (including a husk the post-condition gate refuses), `502
  backend_unavailable` (model backend unreachable, or an upstream 408/5xx) and
  `503 backend_rate_limited` (upstream 429), the last two after the OpenAI
  client's own two retries.

Solutions are auto-discovered `@register`-decorated plugins in
`app/solutions/`; drop a new file in that directory to add one.

**Setup and config:** see `husk-api/README.md` for full install/run/test steps.
`llm-translation`'s `LLM_*` variables (base URL, model, key, timeout,
temperature, max tokens) are documented in `husk-api/.env.example`. The `fpe`
solution also reads `FPE_KEY` (32 hex chars) directly from the environment.
**Set it for any real use.** Without it the service generates a random key per
process: husks stay valid within one run, but pseudonyms change on restart and
a re-identification map from an earlier process will no longer dehusk. A
set-but-malformed `FPE_KEY` is an error rather than a silent fallback, and
`EFFIGY_ENV=production` makes every `fpe` request fail without one instead of
falling back to an ephemeral key (the process itself still starts).

The shipped default `LLM_MODEL` is `qwen2.5-coder:14b`, the model the service
was first built against. The recorded evidence favours the 7B (item 6 under
*Status* below), so set `LLM_MODEL` deliberately rather than relying on the
default.

## Check that it works

```sh
pip install -e "husk-api[test]" && make check     # or: PYTHON=/path/to/venv/bin/python make check
```

Needs Python 3.11 or newer. It runs the `husk-api` tests, the `evals` tests and
`evals/run_eval.py --verify` (the corpus hash check), makes no model calls and
needs no network or API key. The tests that need Go or Node tooling skip when it is absent or not yet built.

## Blind-edit workspace

The API takes one string and gives a diagnosis back. The workspace CLI is the
write path: it husks a **whole tree**, a model (or you) edits the husk, and the
edits land on the real source as an ordinary diff.

```sh
rsync -a --exclude node_modules corpus/stacks/ /tmp/stacks-src/   # scratch copy; the corpus is hash-pinned
./effigy husk /tmp/stacks-src -o /tmp/stacks-husk
find /tmp/stacks-husk -type f | head        # no source name left in a path

# Stand in for the model: rename one method everywhere, seeing only the husk.
old=$(grep -rhoE '^func \(s \*\w+\) [A-Za-z]\w*[0-9]\w*' /tmp/stacks-husk | head -1 | awk '{print $NF}')
grep -rlw "$old" /tmp/stacks-husk | xargs perl -pi -e "s/\b$old\b/fetchShelvedItem/g"

./effigy land /tmp/stacks-husk              # the diff, in real names, on real paths
./effigy land /tmp/stacks-husk --apply && (cd /tmp/stacks-src/api && go test ./...)
```

`effigy husk` composes the deterministic transforms, which the API does not:
comment prose and string literals become placeholders (`<CMT:4>`, `<SQL:65>`,
`<TODO:0>`; one content, one placeholder, across every file), identifiers
become `fpe` pseudonyms, and directory names, file names and in-tree import
paths are enciphered with the same cipher as the identifiers, so
`"app/internal/store"`, the `store/` directory and `store.Open` all carry one
pseudonym and the husk resolves against itself. Code inside an f-string or a
template literal stays code, so a rename reaches it. `effigy land` restores only the
lines the editor changed and copies every other line from the source. Run on
2026-12-03, the commands above landed the rename on the real method at its
definition and each call site, and the scratch copy's own Go tests passed
afterwards (an observation of one run, not a test in the suite).
`--keep-external-names` leaves standard-library and third-party names readable
(`http.StatusNotFound`), at a cost `LIMITATIONS.md` §4.1 spells out.

Three things are enforced, and each has a test in
`husk-api/tests/test_workspace.py`:

- **Round trip.** A file is written to the husk only after its husk has been
  reversed to its source byte for byte. All 80 Go and TS/TSX corpus files pass;
  a file that does not is left out and reported, never shipped approximately.
- **Protected terms.** `--protect TERM` refuses the whole run if `TERM` survives
  anywhere in the husk, contents or paths.
- **No silent overwrite.** A source file that changed after it was husked is a
  conflict and is left alone.

**What it does not do: hide the problem domain.** It removes the author's
vocabulary from the bytes; a capable reader works out the subject ~~about half
the time~~ *[2026-12-04, six-tree run: in 33 of 36 replies on six unseen trees, three calls each]*, and then
puts back ~~about half~~ *[2026-12-04, six-tree run: more than half, 61% (Opus) and 55% (Sonnet)
in the replies that named the subject]* of the names that carry it. Structure
is kept on purpose, and item 2 under *Status* below is the measurement that
structure alone identifies the domain well above chance.
~~No experiment in this repository has attacked a workspace husk, so treat it as
failing RSCH-1 until one does.~~ *[2026-12-04: one has, with two attacker tiers
(Sonnet and Opus). On two synthetic trees written that day and never published,
so not something a model could remember, the domain was named in 7 of 12
replies across both tiers, about half. Of 23 sampled domain-specific names,
each asked in three arms, Opus recovered 14, 9 and 7 exactly (43% overall) and
Sonnet 5, 6 and 5 (23%); single replies ranged from 0 to 8 of the 10 or 13
names in one tree. Library names came back almost always (180 of 182) and
generic names such as `total` mostly (88 of 120): those were never the secret.
With every number zeroed and every name length flattened, structure alone
still named the domain in 5 of 12 replies and gave back 173 of 182 library
names and 18 of 138 domain-specific ones. Authored prose, invented proper
nouns and, in 47 of 48 replies, the project's own name did not come back. n is
small (2 trees, one call per cell), the trees were written by a model related
to the attacker, and the public corpus scored higher (about two thirds of its
domain-specific names), which may be recall. `LIMITATIONS.md` §4.2. Treat a
husk as readable by the model you hand it to.]* *[Later on 2026-12-04, with four
more never-published trees (Rust, Java, C#, TypeScript; labelled before any
reply) and three calls per cell, the husk as shipped gave back **61 of 108
sampled domain-specific names to Opus (56%; single passes 47% to 67%) and 53 of
108 to Sonnet (49%; 39% to 56%)**, and the domain was named in 33 of 36 replies.
The Opus/Sonnet gap above (43% and 23%) pooled three arms of one call each;
on the one arm repeated (`husk+paths`), the first run's gap on those two trees, Opus 9 and Sonnet 6 of 23, closed to 34 and 33 of 69 over three calls; the arms that held most of the pooled gap (`husk`, 14 against 5; `husk+paths+external`, 7 against 5) were not repeated. Zeroing every number cut 61 and 53 to 48 and 36 of 108,
mostly on the first two trees; on the four new ones it made no consistent
difference (Opus 27 to 24, Sonnet 20 to 23 of 39). All six trees were written
by Claude agents, the new four by Sonnet.]* Numbers, external import paths, tool directives
(`//go:embed schema.sql`) and each language's keyword and builtin lists stay in
plain text; `effigy husk` prints what it left, measured on the husk it wrote.
Files that are not source code in a supported language are left out, so the
husk parses but does not build. The state directory written beside the husk
(`OUT.effigy-state/`) holds every hidden name and string in plain text: it
never goes where the husk goes. **It sits beside `OUT`, so an agent with a
shell inside `OUT` can reach it with `../`: give a model a copy or a mount of
`OUT` alone, or put the state elsewhere with `--state`.** `effigy land` writes
only inside the source tree: a path that leaves it, or goes through a symbolic
link or into `node_modules` and the like, is refused and listed. Full list: `LIMITATIONS.md` §4.1; usage and
options: `husk-api/README.md`.

## Where to read next

- **`husk-algorithms.md`** — the algorithm design catalog (outer/inner layers,
  the O*/I* candidates). Self-labeled *"design work, not implementation
  guidance."*
- **`docs/draft-1.md`** — the complete preprint: threat model, the
  pathology-anchor invariant, and the preliminary empirical results. Start here
  for the research narrative.
- **`docs/working-paper.md`** — a two-section fragment (introduction and §4.2,
  the invariant) that predates the preprint. Superseded on its central claim;
  both carry a status note pointing at `LIMITATIONS.md`.
- **`docs/architecture/diagrams/*.mmd`** — context, components, and sequence
  diagrams (Mermaid), with `.svg` renders beside them. Drawn at the initial
  build; `seq-husk` and `seq-llm` were redrawn on 2026-09-26 for the error
  mapping (429 → 503, 408/5xx → 502) and the post-condition gate with its retry.
  There is still no `POST /dehusk` or `literal-tagging` sequence. Where they
  disagree with the code, the code wins.
- **`docs/handoffs/01`–`06`** — the build history, one handoff per component
  (buildout, fpe, literal-tagging, llm-translation, frontend, target catalog).
  These are *task briefs written to the agents that built each component*, kept
  as the per-component build record. They describe intent at the time of
  writing, not current behaviour — where they disagree with the code, the code
  wins.
- **`algorithmTests.md`** — the empirical record, every number sourced from a
  committed run under `evals/runs/`: husker selection, multi-file pathology
  detection, model scale, the prompt ratchet and its null result, and the
  post-condition gate. It also states what is **not** measured, which is the more
  important half.
- **`evals/preregistration.md`** — the adversarial re-identification experiment
  (RSCH-1), committed **before** it was run, with its pass/fail criteria fixed.

## Status — honest

effigy is a **feasibility study and design proposal, not a deployment-ready
system.** Do not read the running service as a hardened product, and do not
treat any privacy statement here as a result.

A 2026-09-26 audit left every verdict below standing but corrected or
qualified several published figures. Each carries a pointer such as *(E1)* to
the errata at the top of `LIMITATIONS.md`; the figure itself is left as
published. **The largest: RSCH-1's `llm-translation` arm was built with its
post-condition gate switched off (E1).**

The seven things a reader should know before trusting anything in this repo:

1. **The core privacy claim was measured once, completely, and it fails.** The
   pre-registered experiment (RSCH-1) ran on 2026-08-19 against the six-domain
   corpus — 986 of 998 attacker calls *(E2)*, all three held-out domains,
   validity gate passed. **All four solutions fail its §8 criterion**, and all
   four independently trip its hard leak-term veto. `llm-translation` is the
   only transform doing any work — it roughly halves every leakage measure
   *(E1)* — and its husks are still identified **78.3%** of the time (65/83)
   *(E1, E3)* by the strongest attacker, against a blind arm at 33.3%,
   cluster-bootstrap 95% CI on the difference **[+0.243, +0.640]** *(E1)*. Two
   qualifiers travel with that number and are not optional: it is recognition
   on a twelve-option menu, not recall, so
   quoting it alone overstates the leak; and the corpus is synthetic, so RSCH-1
   measures **problem-domain** leakage only and says nothing about whether a husk
   protects a real organization's identity. The 33.3% blind figure is the
   attacker's own answer bias, not a structural floor.
2. **The architecture itself leaks — the most consequential limitation here.**
   Strip every identifier, string literal, ~~comment~~ and JSX text node *[2026-09-26: 8 of 60
   artifacts kept one comment; E10]*,
   leave only control flow, call graph, arity, nesting and coupling, and the same
   attackers still beat their own permuted baseline by **+0.234 / +0.244**
   (p = 0.0014 / 0.0031) *(E5, E10)* — and by **+0.257 / +0.265** (p = 0.0008 /
   0.0023) *(E5, E10)* once every numeric literal is canonicalised too, so this is
   *not* a "format constants" story that better literal-scrubbing would fix. That
   is roughly half the leak a husk carries *(E1, E10)*. effigy's premise is that
   architectural pathology must be preserved; if preserved architecture is itself
   domain-informative, no verifier enforcing that invariant can fix it. Read it
   with its hedges: menu recognition only, ~~the open-ended endpoint was never
   run~~ *[2026-09-26: it was started and stopped after 13 of 120 calls — too few
   to measure; E11]*, and **that run's own §8 validity gate is recorded as
   failed** *(E11)* — it carried no source or blind arm, so its verdicts are NOT
   COMPUTABLE and these are permuted-baseline figures, not §8 verdicts. Coverage
   111 of 120 (forced choice).
3. **~~Nothing husks file paths.~~** *[2026-12-03: the workspace CLI enciphers
   directory names, file names and in-tree import paths; the HTTP API still does
   not, and ~~no experiment here has measured the path channel either way~~.
   2026-12-04: the workspace attack showed its husks with and without their
   enciphered paths and eight trees at two attacker tiers could not tell the
   two apart (`LIMITATIONS.md` §4.2); real paths were shown only with the
   unhusked source.]*
   RSCH-1 shows its attacker the bytes and the
   language and nothing else — no path, no filename, no directory layout —
   deliberately, and flatteringly to the husk. So no result here may be read as
   "the husk does not leak the source domain," only as its *contents*, at this
   corpus scale, with the path channel held out.
4. **No single solution is a complete husk.** `fpe` destroys identifiers and
   preserves every string literal; `literal-tagging` does the reverse; both
   preserve comments verbatim. `POST /husk/{slug}` runs exactly one solution, so
   they do not compose in the shipped service — the `composed` arm in the
   recorded results was chained by the eval harness, not by the API.
   *[2026-12-03: the workspace CLI composes them and also hides comment prose.
   The API is unchanged, and the workspace's output is not what any RSCH-1 arm
   measured. 2026-12-04: it has its own attack, outside RSCH-1. ~~On two
   never-published trees 43% (Opus) and 23% (Sonnet) of the sampled
   domain-specific names came back, with the domain named in 7 of 12 replies;~~
   *[2026-12-04, repeated the same day on six never-published trees, three calls per cell:
   56% (Opus, single passes 47% to 67%) and 49% (Sonnet, 39% to 56%) of 108
   sampled domain-specific names came back from the husk as shipped, with the
   domain named in 33 of 36 replies;]*
   library and generic names, which were never the secret, came back far more
   often. n is ~~2 trees and 23 such names~~ *[2026-12-04: 6 trees, 36 such names per
   pass, 3 passes]*: `LIMITATIONS.md` §4.2.]*
5. **The verifier does not exist.** The design's own method section calls it
   "the load-bearing piece" and calls prompt-only enforcement of the
   pathology-anchor invariant "a category error." Nothing computes CPG
   isomorphism, anti-pattern density, or comment speech acts. What ships is a
   narrower post-condition that fails closed when a husk comes back substantially
   as its own input *(E16)* — a floor, not the invariant.
6. **The evidence base is narrow, and scaling up made it worse.** Three scales of
   one model family (`qwen2.5-coder` at 7B, 14B and 32B) plus a single 8B Llama
   husk, none of them repeated measurements. The 32B returned **42%** of the
   caller's source verbatim where the 7B returned **15%**, so the 7B remains the
   recommendation. The `llm-translation` fidelity results rest on three single
   files; multi-file husking exists only as eval-side harnesses, never in the
   shipped API, which takes one string and returns one string. *[2026-12-03:
   and in the workspace CLI, for the deterministic transforms only.]*
7. **`llm-translation` output is not byte-stable**, so a husk cannot be
   reproduced on demand.

**→ [`LIMITATIONS.md`](LIMITATIONS.md) is the authoritative version**, including
a "what would falsify this" section and one claim that has **already been
falsified and fixed**. This summary is deliberately a strict subset of it; where
the two disagree, that file is correct and this one is stale.

## License

MIT — see [`LICENSE`](LICENSE). The preprint at `docs/draft-1.md` additionally
carries its own CC BY 4.0 notice covering reuse of its text.
