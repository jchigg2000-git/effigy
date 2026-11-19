# Fable loop ledger — fail-closed gate (husk-api)

Started 2026-11-19 12:51 CST. Stops: 4h wall clock (16:51); Fable meter F0 = 46%, no new Fable work past 52%;
3 non-improving iterations; never keep a result below the champion.

Metric: acceptance cases refused, out of 18 (RATCHET identifier survival) + content module-name leaks
(LIMITATIONS §2.0.1 says 8; replaying committed RSCH-1 artifacts finds 9 — all 9 used). Guards: oracle green
(pytest husk-api/tests + evals/tests, release gate PASS), and false refusals on the 96 recorded
llm-translation husks not raised beyond what's documented.

| # | time | change | identifier 18 | content names 9 | FP on 96 recorded | oracle | kept |
|---|---|---|---|---|---|---|---|
| 0 | 12:53 | baseline (shipped gate, acceptance tests written first) | 0/18 | 0/9 | — | 128 pass, gate PASS | champion |
| 1 | 12:59 | `_husk_check`: opaque-ID trigger (digit runs ≥5 w/ info filter, UUID, hex≥16; dates/timestamps/2^k/well-known excluded) + caller `options.protected_terms` trigger; both before size guard; GATE_OFF in run_rsch1/run_replicates gains HUSK_CHECK_OPAQUE_IDS=0 | 18/18 | 9/9 | 0/93 | 175 pass, gate PASS | champion |
| 2 | 13:10 | Fable review (5 findings, nothing fails open) fixed: input-side keys conservative (5-digit only in strings, ports/entities/versions/hash fragments/ISO times/round/×1024/×3600/sequences/empty digests excluded); husk-side match anywhere no digit touches (doc_48213.pdf, %2F48213, 48213L); one refusal names all leak classes; leak-specific retry nudge; calibrate fails() counts only similarity verdicts; casefold; blank terms refused; .env.example | 18/18 | 9/9 | 0/93 (+ review's 25 honest constants: 0 keys; 12 bypasses: 12 caught) | 193 pass, gate PASS | champion |
| 3 | 13:12 | ship: docs (husk-api README, ROADMAP RSCH-2 note, LIMITATIONS §2.0.1 dated update); test fixture scrubbed of a release-gate term before staging. Fable meter 54% > cap 52%: no further Fable work, loop stopped (metric at ceiling) | 18/18 | 9/9 | 0/93 | 193 pass, gate PASS | shipped |
