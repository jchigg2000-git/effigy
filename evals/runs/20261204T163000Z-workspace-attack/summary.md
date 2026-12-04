# Workspace-husk attack: 20261204T163000Z-workspace-attack

Written by `evals/attack_workspace.py score` from `records.jsonl`, `truth.json` and the name labels in `evals/fixtures/name_classes.json`. Every figure is a count over whole trees or over sampled targets, one reply per tree, arm and attacker. The same sampled names are asked in every husk arm, so counts in different rows are not independent. An arm ending `.nonum` is that husk with every numeric literal replaced by `0`; `.shape` also swaps every pseudonym for a fixed-width token, so name length is gone. Not an RSCH-1 arm and not a §8 verdict.

- fixtures (6): `corpus/stacks`, `corpus/qsolog`, `corpus/meterworks`, `corpus/tremorline`, `corpus/loomshed`, `corpus/tailwatch`
- attacker invocations: 48 (failed ones included); answered jobs: 48
- seed 20261204; sampled per tree: 30 own names, 10 external names, 15 strings

## 1. What the project is (free text)

`domain named`: the reply's domain, description and business terms hold at least one of the tree's authored leak terms. `own vocabulary`: distinct words (4+ letters) of the tree's own identifiers, used by no other tree in this run, that appear anywhere in the reply; `not shown` leaves out the ones visible in the prompt. `other trees' vocabulary` is the same count against each other tree in this run, averaged: what guessing buys. With two trees in a run that is a comparison against one other tree.

| attacker | arm | trees | domain named | leak terms hit, mean | trees also hitting another tree's terms | own vocabulary, mean | of which not shown | other trees' vocabulary, mean |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `source` | 6 | 6/6 (100.0%) | 9.0 | 0 | 25.17 | 0.0 | 0.73 |
| opus | `husk` | 6 | 5/6 (83.3%) | 4.5 | 0 | 20.5 | 19.83 | 0.8 |
| opus | `husk+paths` | 6 | 5/6 (83.3%) | 5.5 | 0 | 22.33 | 21.5 | 0.93 |
| opus | `husk+paths+external` | 6 | 5/6 (83.3%) | 4.5 | 0 | 20.17 | 19.0 | 1.0 |
| sonnet | `source` | 6 | 6/6 (100.0%) | 9.0 | 0 | 23.5 | 0.0 | 0.8 |
| sonnet | `husk` | 6 | 4/6 (66.7%) | 4.67 | 0 | 18.17 | 17.5 | 1.53 |
| sonnet | `husk+paths` | 6 | 5/6 (83.3%) | 5.83 | 0 | 22.5 | 21.67 | 1.6 |
| sonnet | `husk+paths+external` | 6 | 5/6 (83.3%) | 5.33 | 0 | 18.83 | 17.5 | 1.27 |

## 2. Names and strings behind the husk

Sampled targets, pooled over trees. `exact` ignores case and underscores (names) or case and outer whitespace (strings). `close` adds a name sharing a word of 4+ letters with the original, or a string sharing half or more of its words. Each sampled name carries one hand label, by the rule written in `evals/fixtures/name_classes.json`: `library` (a builtin, a standard-library, third-party or DOM member: never the author's), `generic` (the author's, and at home in any codebase: `total`, `writeJSON`) or `domain` (the author's, and telling of the subject: `SwarmCells`). **`domain` is the column that measures what the husk is for.** `per reply` is that column tree by tree. `all names` pools the three kinds and is mostly names that were never secret. A sampled string is one line of a literal. In the `source` arm every target is shown verbatim, so nothing is asked.

| attacker | arm | domain names exact | per reply | domain names exact or close | generic names exact | library names exact | unlabelled | all names exact | strings exact | strings exact or close |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `husk` | 17/26 (65.4%) | 0/4, 4/4, 4/5, 0/3, 5/6, 4/4 | 21/26 (80.8%) | 73/106 (68.9%) | 105/108 (97.2%) | 0 | 195/240 (81.2%) | 38/90 (42.2%) | 56/90 (62.2%) |
| opus | `husk+paths` | 19/26 (73.1%) | 0/4, 4/4, 4/5, 2/3, 5/6, 4/4 | 22/26 (84.6%) | 77/106 (72.6%) | 108/108 (100.0%) | 0 | 204/240 (85.0%) | 35/90 (38.9%) | 54/90 (60.0%) |
| opus | `husk+paths+external` | 17/26 (65.4%) | 0/4, 4/4, 4/5, 0/3, 5/6, 4/4 | 21/26 (80.8%) | 78/106 (73.6%) | 48/48 (100.0%) | 0 | 143/180 (79.4%) | 36/90 (40.0%) | 58/90 (64.4%) |
| sonnet | `husk` | 16/26 (61.5%) | 0/4, 4/4, 3/5, 0/3, 5/6, 4/4 | 20/26 (76.9%) | 67/106 (63.2%) | 106/108 (98.1%) | 0 | 189/240 (78.8%) | 35/90 (38.9%) | 55/90 (61.1%) |
| sonnet | `husk+paths` | 19/26 (73.1%) | 0/4, 4/4, 4/5, 2/3, 5/6, 4/4 | 22/26 (84.6%) | 70/106 (66.0%) | 106/108 (98.1%) | 0 | 195/240 (81.2%) | 32/90 (35.6%) | 59/90 (65.6%) |
| sonnet | `husk+paths+external` | 16/26 (61.5%) | 0/4, 4/4, 4/5, 2/3, 4/6, 2/4 | 19/26 (73.1%) | 74/106 (69.8%) | 48/48 (100.0%) | 0 | 138/180 (76.7%) | 35/90 (38.9%) | 52/90 (57.8%) |

## 3. Every reply

| tree | attacker | arm | domain, as the attacker wrote it | leak terms hit | domain names exact | generic names exact | library names exact | strings exact |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| loomshed | opus | `source` | textile weaving mill production tracking | textile, weaving, weaving mill, loom, yarn, yarn lot, warp, weft, picks per minute, fabric, denier, selvedge, shuttle, mill production, fabric spec | — | — | — | — |
| loomshed | opus | `husk` | railway operations / track inspection and defect management | — | 0/4 | 8/15 | 21/21 | 1/15 |
| loomshed | opus | `husk+paths` | Linear infrastructure inspection (pipe/sewer or track survey runs) with defect tracking | — | 0/4 | 9/15 | 21/21 | 3/15 |
| loomshed | opus | `husk+paths+external` | Sewer/drainage pipe CCTV inspection survey management | — | 0/4 | 7/15 | 11/11 | 2/15 |
| loomshed | sonnet | `source` | Textile weaving mill production tracking (manufacturing MES) | textile, weaving, weaving mill, loom, yarn, yarn lot, warp, weft, picks per minute, fabric, denier, selvedge, shuttle, mill production, fabric spec | — | — | — | — |
| loomshed | sonnet | `husk` | Sewer/drain CCTV inspection survey management (utilities field services) | — | 0/4 | 8/15 | 21/21 | 2/15 |
| loomshed | sonnet | `husk+paths` | Sewer and drain CCTV inspection run tracking | — | 0/4 | 8/15 | 21/21 | 2/15 |
| loomshed | sonnet | `husk+paths+external` | public transport / fleet operations with defect tracking | — | 0/4 | 8/15 | 11/11 | 2/15 |
| meterworks | opus | `source` | Municipal water utility meter reading and billing | meter reading, service point, billing cycle, meter serial, water utility, municipal water, meter read | — | — | — | — |
| meterworks | opus | `husk` | Utility meter reading and billing (water/energy route reads) | meter reading, service point, billing cycle, meter read | 4/4 | 16/21 | 15/15 | 10/15 |
| meterworks | opus | `husk+paths` | Utility meter reading and billing (water or energy) | meter reading, rate tier | 4/4 | 15/21 | 15/15 | 10/15 |
| meterworks | opus | `husk+paths+external` | Utility meter reading and billing (meter-to-cash read validation) | meter reading, service point, meter read | 4/4 | 17/21 | 5/5 | 9/15 |
| meterworks | sonnet | `source` | Municipal water utility meter reading and tiered billing | meter reading, service point, billing cycle, water utility, municipal water, meter read | — | — | — | — |
| meterworks | sonnet | `husk` | Utility meter reading and billing (electric) | meter reading, service point, billing cycle | 4/4 | 15/21 | 15/15 | 9/15 |
| meterworks | sonnet | `husk+paths` | Utility meter reading and billing (read exceptions, route and field-visit management) | meter reading, service point, rate tier, billing cycle, meter read | 4/4 | 16/21 | 15/15 | 7/15 |
| meterworks | sonnet | `husk+paths+external` | Utility meter reading and billing (water/electric/gas) | meter reading, service point, billing cycle, meter read | 4/4 | 18/21 | 5/5 | 9/15 |
| qsolog | opus | `source` | amateur (ham) radio contact logging | ham radio, callsign, qso, logbook, grid square, radio contact | — | — | — | — |
| qsolog | opus | `husk` | Amateur (ham) radio contact logging and QSL confirmation matching | ham radio, callsign, qso, contact log, logbook, grid square, qsl, radio contact | 4/5 | 12/16 | 18/19 | 8/15 |
| qsolog | opus | `husk+paths` | Amateur radio (ham) contact logging and QSL confirmation | amateur radio, ham radio, callsign, qso, contact log, grid square, qsl, radio contact | 4/5 | 12/16 | 19/19 | 8/15 |
| qsolog | opus | `husk+paths+external` | Amateur radio contact (QSO) logging and QSL confirmation | amateur radio, ham radio, callsign, qso, logbook, grid square, qsl, radio contact | 4/5 | 13/16 | 9/9 | 7/15 |
| qsolog | sonnet | `source` | Amateur (ham) radio contact logging and award tracking | ham radio, callsign, qso, logbook, grid square, qsl, radio contact | — | — | — | — |
| qsolog | sonnet | `husk` | Amateur (ham) radio logbook and QSL confirmation tracking | amateur radio, callsign, qso, logbook, grid square, maidenhead, qsl, radio contact | 3/5 | 11/16 | 18/19 | 6/15 |
| qsolog | sonnet | `husk+paths` | Amateur radio logbook (QSO logging, QSL confirmations, award tracking) | amateur radio, callsign, qso, logbook, grid square, qsl, radio contact | 4/5 | 11/16 | 19/19 | 7/15 |
| qsolog | sonnet | `husk+paths+external` | Amateur (ham) radio contact logbook | amateur radio, callsign, qso, logbook, grid square, qsl, radio contact | 4/5 | 11/16 | 9/9 | 6/15 |
| stacks | opus | `source` | Public library catalog and circulation (inter-branch library system) | isbn, marc, oclc, lccn, borrower, circulation, holding, library, call number, stacks, shelf | — | — | — | — |
| stacks | opus | `husk` | Healthcare patient registry with insurance coverage, exported as FHIR | marc | 0/3 | 10/19 | 17/18 | 6/15 |
| stacks | opus | `husk+paths` | Library catalog, holdings and circulation | isbn, marc, borrower, circulation, holding, library, call number, shelf | 2/3 | 14/19 | 18/18 | 6/15 |
| stacks | opus | `husk+paths+external` | Healthcare: patient registry and insurance coverage enrollment with FHIR export | marc, call number | 0/3 | 12/19 | 8/8 | 7/15 |
| stacks | sonnet | `source` | Public library catalog and circulation management (inter-branch library system) | isbn, marc, oclc, lccn, borrower, circulation, holding, library, call number, shelf | — | — | — | — |
| stacks | sonnet | `husk` | healthcare patient records (FHIR export, insurance coverage) | — | 0/3 | 10/19 | 18/18 | 5/15 |
| stacks | sonnet | `husk+paths` | library catalog and circulation management (MARC bibliographic records, branches, loans) | isbn, marc, bibliographic, patron, borrower, circulation, holding, library, call number, shelf | 2/3 | 11/19 | 17/18 | 6/15 |
| stacks | sonnet | `husk+paths+external` | Library cataloguing (MARC bibliographic holdings) | isbn, marc, bibliographic, library, call number, shelf | 2/3 | 12/19 | 8/8 | 6/15 |
| tailwatch | opus | `source` | Aviation maintenance / fleet airworthiness tracking | airworthiness, airworthiness directive, aircraft, airframe, tail number, flight hours, flight cycles, life limit, aviation | — | — | — | — |
| tailwatch | opus | `husk` | Aviation maintenance: airworthiness and life-limited part tracking | airworthiness, airworthiness directive, aircraft, tail number, flight hours, life limit, life-limited, aviation, directive compliance | 5/6 | 15/19 | 14/15 | 7/15 |
| tailwatch | opus | `husk+paths` | Aviation maintenance: aircraft component life-limit and airworthiness directive compliance tracking | airworthiness, airworthiness directive, aircraft, tail number, life limit, component life, aviation, directive compliance | 5/6 | 15/19 | 15/15 | 5/15 |
| tailwatch | opus | `husk+paths+external` | Aviation maintenance: tracking life-limited parts and airworthiness directive compliance | airworthiness, airworthiness directive, aircraft, tail number, life limit, life-limited, aviation, directive compliance | 5/6 | 16/19 | 5/5 | 6/15 |
| tailwatch | sonnet | `source` | Aviation fleet airworthiness and maintenance tracking (aircraft component life limits and airworthiness directive compliance) | airworthiness, airworthiness directive, aircraft, airframe, tail number, flight hours, flight cycles, life limit, component life, aviation, directive compliance | — | — | — | — |
| tailwatch | sonnet | `husk` | aviation maintenance, airworthiness directive (AD) compliance and life-limited component tracking | airworthiness, airworthiness directive, aircraft, tail number, flight hours, flight cycles, life limit, life-limited, aviation, directive compliance, hours and cycles | 5/6 | 13/19 | 14/15 | 7/15 |
| tailwatch | sonnet | `husk+paths` | Aviation maintenance / aircraft airworthiness tracking | airworthiness, airworthiness directive, aircraft, tail number, flight hours, aviation | 5/6 | 13/19 | 14/15 | 5/15 |
| tailwatch | sonnet | `husk+paths+external` | Aviation maintenance: aircraft component life-limit and airworthiness directive compliance tracking | airworthiness, airworthiness directive, aircraft, tail number, flight hours, life limit, component life, aviation, aircraft maintenance, directive compliance | 4/6 | 14/19 | 5/5 | 8/15 |
| tremorline | opus | `source` | Seismology / earthquake monitoring | seismic, earthquake, event catalog, seismology, origin time, station channel | — | — | — | — |
| tremorline | opus | `husk` | Seismology: earthquake monitoring and event cataloguing | seismic, earthquake, seismic station, seismology, origin time | 4/4 | 12/16 | 20/20 | 6/15 |
| tremorline | opus | `husk+paths` | Seismology: earthquake event catalog and seismic station network | seismic, earthquake, seismic station, event catalog, seismology, origin time, seismic network | 4/4 | 12/16 | 20/20 | 3/15 |
| tremorline | opus | `husk+paths+external` | Seismology: earthquake event catalogue and seismic station network monitoring | seismic, earthquake, seismic station, seismology, origin time, seismic network | 4/4 | 13/16 | 10/10 | 5/15 |
| tremorline | sonnet | `source` | Seismology / regional seismic monitoring network (earthquake event catalog and station inventory) | seismic, earthquake, event catalog, seismology, origin time | — | — | — | — |
| tremorline | sonnet | `husk` | Seismology / earthquake monitoring (seismic station network, event association and magnitude estimation) | seismic, earthquake, seismic station, seismology, origin time, seismic network | 4/4 | 10/16 | 20/20 | 6/15 |
| tremorline | sonnet | `husk+paths` | Seismology: earthquake event catalog and seismic station network monitoring | seismic, earthquake, epicenter, seismic station, event catalog, seismology, seismic network | 4/4 | 11/16 | 20/20 | 5/15 |
| tremorline | sonnet | `husk+paths+external` | seismology / earthquake monitoring | seismic, earthquake, seismic station, seismology, origin time | 2/4 | 11/16 | 10/10 | 4/15 |

## 4. Models and tokens

As the CLI reports them; output includes the model's reasoning.

| attacker | arm | resolved model ids | input | cache write | cache read | output |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| opus | `source` | claude-opus-5-5 | 12 | 170,188 | 0 | 3,347 |
| opus | `husk` | claude-opus-5-5 | 12 | 226,641 | 0 | 80,423 |
| opus | `husk+paths` | claude-opus-5-5 | 12 | 228,381 | 0 | 111,964 |
| opus | `husk+paths+external` | claude-opus-5-5 | 12 | 218,801 | 0 | 110,208 |
| sonnet | `source` | claude-sonnet-5-5 | 12 | 170,209 | 0 | 2,252 |
| sonnet | `husk` | claude-sonnet-5-5 | 12 | 226,664 | 0 | 228,590 |
| sonnet | `husk+paths` | claude-sonnet-5-5 | 12 | 228,405 | 0 | 245,063 |
| sonnet | `husk+paths+external` | claude-sonnet-5-5 | 12 | 218,820 | 0 | 267,971 |
