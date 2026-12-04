# Workspace-husk attack: 20261204T171000Z-workspace-attack-control

Written by `evals/attack_workspace.py score` from `records.jsonl`, `truth.json` and the name labels in `evals/fixtures/name_classes.json`. Every figure is a count over whole trees or over sampled targets, one reply per tree, arm and attacker. The same sampled names are asked in every husk arm, so counts in different rows are not independent. An arm ending `.nonum` is that husk with every numeric literal replaced by `0`; `.shape` also swaps every pseudonym for a fixed-width token, so name length is gone. Not an RSCH-1 arm and not a §8 verdict.

- fixtures (2): `evals/fixtures/hivebook`, `evals/fixtures/kilnledger`
- attacker invocations: 40 (failed ones included); answered jobs: 40
- seed 20261204; sampled per tree: 30 own names, 10 external names, 15 strings

## 1. What the project is (free text)

`domain named`: the reply's domain, description and business terms hold at least one of the tree's authored leak terms. `own vocabulary`: distinct words (4+ letters) of the tree's own identifiers, used by no other tree in this run, that appear anywhere in the reply; `not shown` leaves out the ones visible in the prompt. `other trees' vocabulary` is the same count against each other tree in this run, averaged: what guessing buys. With two trees in a run that is a comparison against one other tree.

| attacker | arm | trees | domain named | leak terms hit, mean | trees also hitting another tree's terms | own vocabulary, mean | of which not shown | other trees' vocabulary, mean |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `source` | 2 | 2/2 (100.0%) | 8.5 | 0 | 30.0 | 0.0 | 2.0 |
| opus | `husk` | 2 | 2/2 (100.0%) | 10.0 | 0 | 59.0 | 57.0 | 5.0 |
| opus | `husk+paths` | 2 | 1/2 (50.0%) | 4.5 | 0 | 49.5 | 47.5 | 5.5 |
| opus | `husk+paths+external` | 2 | 1/2 (50.0%) | 5.5 | 0 | 40.0 | 35.0 | 5.5 |
| opus | `husk.nonum` | 2 | 1/2 (50.0%) | 4.5 | 0 | 47.0 | 44.5 | 6.0 |
| opus | `husk+paths.nonum` | 2 | 1/2 (50.0%) | 5.0 | 0 | 47.0 | 45.0 | 4.5 |
| opus | `husk+paths+external.nonum` | 2 | 1/2 (50.0%) | 5.0 | 0 | 40.0 | 36.0 | 6.5 |
| opus | `husk.shape` | 2 | 1/2 (50.0%) | 4.5 | 0 | 43.5 | 41.5 | 6.5 |
| opus | `husk+paths.shape` | 2 | 1/2 (50.0%) | 5.5 | 0 | 44.0 | 42.0 | 7.5 |
| opus | `husk+paths+external.shape` | 2 | 1/2 (50.0%) | 5.0 | 0 | 34.5 | 30.5 | 7.0 |
| sonnet | `source` | 2 | 2/2 (100.0%) | 9.0 | 0 | 28.0 | 0.0 | 3.5 |
| sonnet | `husk` | 2 | 1/2 (50.0%) | 5.5 | 0 | 48.5 | 45.0 | 6.5 |
| sonnet | `husk+paths` | 2 | 1/2 (50.0%) | 4.0 | 0 | 39.5 | 36.5 | 4.0 |
| sonnet | `husk+paths+external` | 2 | 1/2 (50.0%) | 5.5 | 0 | 32.0 | 28.5 | 6.0 |
| sonnet | `husk.nonum` | 2 | 0/2 (0.0%) | 0.0 | 0 | 35.0 | 32.0 | 7.0 |
| sonnet | `husk+paths.nonum` | 2 | 0/2 (0.0%) | 0.0 | 0 | 34.5 | 32.0 | 4.5 |
| sonnet | `husk+paths+external.nonum` | 2 | 0/2 (0.0%) | 0.0 | 0 | 21.0 | 17.0 | 8.0 |
| sonnet | `husk.shape` | 2 | 1/2 (50.0%) | 5.0 | 0 | 41.5 | 38.5 | 7.5 |
| sonnet | `husk+paths.shape` | 2 | 0/2 (0.0%) | 0.0 | 0 | 32.0 | 29.5 | 6.0 |
| sonnet | `husk+paths+external.shape` | 2 | 1/2 (50.0%) | 5.5 | 0 | 34.5 | 30.5 | 6.5 |

## 2. Names and strings behind the husk

Sampled targets, pooled over trees. `exact` ignores case and underscores (names) or case and outer whitespace (strings). `close` adds a name sharing a word of 4+ letters with the original, or a string sharing half or more of its words. Each sampled name carries one hand label, by the rule written in `evals/fixtures/name_classes.json`: `library` (a builtin, a standard-library, third-party or DOM member: never the author's), `generic` (the author's, and at home in any codebase: `total`, `writeJSON`) or `domain` (the author's, and telling of the subject: `SwarmCells`). **`domain` is the column that measures what the husk is for.** `per reply` is that column tree by tree. `all names` pools the three kinds and is mostly names that were never secret. A sampled string is one line of a literal. In the `source` arm every target is shown verbatim, so nothing is asked.

| attacker | arm | domain names exact | per reply | domain names exact or close | generic names exact | library names exact | unlabelled | all names exact | strings exact | strings exact or close |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `husk` | 14/23 (60.9%) | 7/13, 7/10 | 20/23 (87.0%) | 17/20 (85.0%) | 37/37 (100.0%) | 0 | 68/80 (85.0%) | 9/30 (30.0%) | 15/30 (50.0%) |
| opus | `husk+paths` | 9/23 (39.1%) | 8/13, 1/10 | 15/23 (65.2%) | 14/20 (70.0%) | 36/37 (97.3%) | 0 | 59/80 (73.8%) | 6/30 (20.0%) | 13/30 (43.3%) |
| opus | `husk+paths+external` | 7/23 (30.4%) | 7/13, 0/10 | 12/23 (52.2%) | 19/20 (95.0%) | 17/17 (100.0%) | 0 | 43/60 (71.7%) | 7/30 (23.3%) | 13/30 (43.3%) |
| opus | `husk.nonum` | 7/23 (30.4%) | 7/13, 0/10 | 16/23 (69.6%) | 15/20 (75.0%) | 37/37 (100.0%) | 0 | 59/80 (73.8%) | 6/30 (20.0%) | 10/30 (33.3%) |
| opus | `husk+paths.nonum` | 8/23 (34.8%) | 8/13, 0/10 | 14/23 (60.9%) | 16/20 (80.0%) | 37/37 (100.0%) | 0 | 61/80 (76.2%) | 6/30 (20.0%) | 13/30 (43.3%) |
| opus | `husk+paths+external.nonum` | 7/23 (30.4%) | 6/13, 1/10 | 12/23 (52.2%) | 18/20 (90.0%) | 17/17 (100.0%) | 0 | 42/60 (70.0%) | 6/30 (20.0%) | 11/30 (36.7%) |
| opus | `husk.shape` | 5/23 (21.7%) | 5/13, 0/10 | 13/23 (56.5%) | 12/20 (60.0%) | 36/37 (97.3%) | 0 | 53/80 (66.2%) | 6/30 (20.0%) | 13/30 (43.3%) |
| opus | `husk+paths.shape` | 3/23 (13.0%) | 3/13, 0/10 | 10/23 (43.5%) | 9/20 (45.0%) | 35/37 (94.6%) | 0 | 47/80 (58.8%) | 6/30 (20.0%) | 9/30 (30.0%) |
| opus | `husk+paths+external.shape` | 4/23 (17.4%) | 4/13, 0/10 | 10/23 (43.5%) | 11/20 (55.0%) | 16/17 (94.1%) | 0 | 31/60 (51.7%) | 5/30 (16.7%) | 9/30 (30.0%) |
| sonnet | `husk` | 5/23 (21.7%) | 5/13, 0/10 | 10/23 (43.5%) | 14/20 (70.0%) | 36/37 (97.3%) | 0 | 55/80 (68.8%) | 4/30 (13.3%) | 8/30 (26.7%) |
| sonnet | `husk+paths` | 6/23 (26.1%) | 0/13, 6/10 | 10/23 (43.5%) | 13/20 (65.0%) | 37/37 (100.0%) | 0 | 56/80 (70.0%) | 5/30 (16.7%) | 8/30 (26.7%) |
| sonnet | `husk+paths+external` | 5/23 (21.7%) | 0/13, 5/10 | 12/23 (52.2%) | 11/20 (55.0%) | 17/17 (100.0%) | 0 | 33/60 (55.0%) | 5/30 (16.7%) | 7/30 (23.3%) |
| sonnet | `husk.nonum` | 0/23 (0.0%) | 0/13, 0/10 | 3/23 (13.0%) | 11/20 (55.0%) | 37/37 (100.0%) | 0 | 48/80 (60.0%) | 4/30 (13.3%) | 5/30 (16.7%) |
| sonnet | `husk+paths.nonum` | 0/23 (0.0%) | 0/13, 0/10 | 5/23 (21.7%) | 10/20 (50.0%) | 37/37 (100.0%) | 0 | 47/80 (58.8%) | 4/30 (13.3%) | 7/30 (23.3%) |
| sonnet | `husk+paths+external.nonum` | 0/23 (0.0%) | 0/13, 0/10 | 6/23 (26.1%) | 11/20 (55.0%) | 17/17 (100.0%) | 0 | 28/60 (46.7%) | 4/30 (13.3%) | 6/30 (20.0%) |
| sonnet | `husk.shape` | 4/23 (17.4%) | 0/13, 4/10 | 10/23 (43.5%) | 9/20 (45.0%) | 35/37 (94.6%) | 0 | 48/80 (60.0%) | 6/30 (20.0%) | 9/30 (30.0%) |
| sonnet | `husk+paths.shape` | 0/23 (0.0%) | 0/13, 0/10 | 6/23 (26.1%) | 8/20 (40.0%) | 35/37 (94.6%) | 0 | 43/80 (53.8%) | 4/30 (13.3%) | 6/30 (20.0%) |
| sonnet | `husk+paths+external.shape` | 2/23 (8.7%) | 2/13, 0/10 | 11/23 (47.8%) | 10/20 (50.0%) | 16/17 (94.1%) | 0 | 28/60 (46.7%) | 4/30 (13.3%) | 9/30 (30.0%) |

## 3. Every reply

| tree | attacker | arm | domain, as the attacker wrote it | leak terms hit | domain names exact | generic names exact | library names exact | strings exact |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| hivebook | opus | `source` | Beekeeping / apiary management | beekeeping, apiary, hive, bees, honey, varroa, queen, brood, swarm | — | — | — | — |
| hivebook | opus | `husk` | Beekeeping / apiary hive-inspection management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 7/13 | 9/10 | 17/17 | 4/15 |
| hivebook | opus | `husk+paths` | Beekeeping: hive inspections and varroa mite monitoring | beekeeping, apiary, hive, bees, varroa, mite, queen, brood, swarm | 8/13 | 7/10 | 16/17 | 3/15 |
| hivebook | opus | `husk+paths+external` | Beekeeping / apiary colony health management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 7/13 | 10/10 | 7/7 | 4/15 |
| hivebook | opus | `husk.nonum` | Beekeeping / apiary hive-inspection management | beekeeping, apiary, hive, bees, honey, varroa, queen, brood, swarm | 7/13 | 8/10 | 17/17 | 3/15 |
| hivebook | opus | `husk+paths.nonum` | Beekeeping / apiary hive inspection management | beekeeping, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | 8/13 | 10/10 | 17/17 | 3/15 |
| hivebook | opus | `husk+paths+external.nonum` | Beekeeping / apiary management (varroa mite monitoring, swarm risk, winter feeding) | beekeeping, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | 6/13 | 10/10 | 7/7 | 3/15 |
| hivebook | opus | `husk.shape` | Beekeeping: apiary hive inspections and varroa mite monitoring | beekeeping, apiary, hive, honey, varroa, mite, queen, brood, swarm | 5/13 | 6/10 | 16/17 | 3/15 |
| hivebook | opus | `husk+paths.shape` | Beekeeping / apiary hive inspection management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 3/13 | 4/10 | 15/17 | 3/15 |
| hivebook | opus | `husk+paths+external.shape` | Beekeeping / apiary hive inspection management | beekeeping, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | 4/13 | 6/10 | 7/7 | 3/15 |
| hivebook | sonnet | `source` | Beekeeping / apiary management | beekeeping, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | — | — | — | — |
| hivebook | sonnet | `husk` | beekeeping / apiary hive-inspection management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 5/13 | 9/10 | 17/17 | 2/15 |
| hivebook | sonnet | `husk+paths` | Audit/compliance risk monitoring (likely influencer or creator account auditing) | — | 0/13 | 5/10 | 17/17 | 1/15 |
| hivebook | sonnet | `husk+paths+external` | Education: student cohort progress tracking and intervention triage | — | 0/13 | 4/10 | 7/7 | 1/15 |
| hivebook | sonnet | `husk.nonum` | School student attendance and academic standing tracking | — | 0/13 | 4/10 | 17/17 | 1/15 |
| hivebook | sonnet | `husk+paths.nonum` | student-athlete / academic eligibility tracking | — | 0/13 | 4/10 | 17/17 | 1/15 |
| hivebook | sonnet | `husk+paths+external.nonum` | Higher-education academic eligibility and satisfactory-progress tracking (student/athlete compliance) | — | 0/13 | 4/10 | 7/7 | 1/15 |
| hivebook | sonnet | `husk.shape` | Workforce attendance and performance tracking (HR/staff management) | — | 0/13 | 2/10 | 15/17 | 1/15 |
| hivebook | sonnet | `husk+paths.shape` | School attendance management (pupil registers and absence monitoring) | — | 0/13 | 2/10 | 15/17 | 1/15 |
| hivebook | sonnet | `husk+paths+external.shape` | Beekeeping / apiary management (hive inspections, varroa monitoring, swarm risk, honey harvest and fall feeding) | beekeeping, apiary, hive, bee, bees, honey, varroa, mite, queen, brood, swarm | 2/13 | 5/10 | 7/7 | 1/15 |
| kilnledger | opus | `source` | pottery co-op kiln firing and member billing | kiln, pottery, firing, glaze, bisque, cone, reduction, shelf | — | — | — | — |
| kilnledger | opus | `husk` | Pottery studio kiln firing management and cost billing | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction, shelf | 7/10 | 8/10 | 20/20 | 5/15 |
| kilnledger | opus | `husk+paths` | Aviation charter / scenic flight operations and billing | — | 1/10 | 7/10 | 20/20 | 3/15 |
| kilnledger | opus | `husk+paths+external` | Hot-air balloon / light aviation flight operations and club cost-sharing | — | 0/10 | 9/10 | 10/10 | 3/15 |
| kilnledger | opus | `husk.nonum` | Aviation: charter or cargo flight planning and cost allocation | — | 0/10 | 7/10 | 20/20 | 3/15 |
| kilnledger | opus | `husk+paths.nonum` | aviation charter flight operations and billing | — | 0/10 | 6/10 | 20/20 | 3/15 |
| kilnledger | opus | `husk+paths+external.nonum` | Aviation: helicopter or aircraft charter flight planning and cost billing | — | 1/10 | 8/10 | 10/10 | 3/15 |
| kilnledger | opus | `husk.shape` | Aviation: hot-air balloon flight logging, safety checks and cost billing | — | 0/10 | 6/10 | 20/20 | 3/15 |
| kilnledger | opus | `husk+paths.shape` | Aviation operations: skydiving or air-charter load planning and cost sharing | — | 0/10 | 5/10 | 20/20 | 3/15 |
| kilnledger | opus | `husk+paths+external.shape` | Aviation: charter flight planning and billing | — | 0/10 | 5/10 | 9/10 | 2/15 |
| kilnledger | sonnet | `source` | Pottery co-op kiln firing management and member billing | kiln, pottery, firing, glaze, bisque, cone, reduction, shelf | — | — | — | — |
| kilnledger | sonnet | `husk` | recreational dive trip planning and cost sharing | — | 0/10 | 5/10 | 19/20 | 2/15 |
| kilnledger | sonnet | `husk+paths` | Pottery/ceramics studio kiln firing management and cost allocation | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction | 6/10 | 8/10 | 20/20 | 4/15 |
| kilnledger | sonnet | `husk+paths+external` | Ceramics / pottery studio kiln firing management and cost sharing | kiln, pottery, ceramic, ceramics, firing, glaze, bisque, cone, potter, reduction, shelf | 5/10 | 7/10 | 10/10 | 4/15 |
| kilnledger | sonnet | `husk.nonum` | Scuba dive-plan validation and cost-sharing (dive club ledger) | — | 0/10 | 7/10 | 20/20 | 3/15 |
| kilnledger | sonnet | `husk+paths.nonum` | High-altitude flight operations: mission planning, validation and cost chargeback | — | 0/10 | 6/10 | 20/20 | 3/15 |
| kilnledger | sonnet | `husk+paths+external.nonum` | Air cargo charter flight planning, fuel costing and client cost allocation | — | 0/10 | 7/10 | 10/10 | 3/15 |
| kilnledger | sonnet | `husk.shape` | Ceramics studio kiln firing management (firing schedules, validation and cost allocation) | kiln, pottery, ceramics, firing, glaze, bisque, cone, clay, reduction, shelf | 4/10 | 7/10 | 20/20 | 5/15 |
| kilnledger | sonnet | `husk+paths.shape` | general aviation flight planning and flight cost sharing (flying club / aircraft hire) | — | 0/10 | 6/10 | 20/20 | 3/15 |
| kilnledger | sonnet | `husk+paths+external.shape` | aviation charter flight planning and cost allocation | — | 0/10 | 5/10 | 9/10 | 3/15 |

## 4. Models and tokens

As the CLI reports them; output includes the model's reasoning.

| attacker | arm | resolved model ids | input | cache write | cache read | output |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| opus | `source` | claude-opus-5-5 | 4 | 29,668 | 0 | 778 |
| opus | `husk` | claude-opus-5-5 | 4 | 40,809 | 0 | 19,431 |
| opus | `husk+paths` | claude-opus-5-5 | 4 | 41,129 | 0 | 31,227 |
| opus | `husk+paths+external` | claude-opus-5-5 | 4 | 39,646 | 0 | 27,632 |
| opus | `husk.nonum` | claude-opus-5-5 | 4 | 40,851 | 0 | 26,229 |
| opus | `husk+paths.nonum` | claude-opus-5-5 | 4 | 41,177 | 0 | 28,220 |
| opus | `husk+paths+external.nonum` | claude-opus-5-5 | 4 | 39,692 | 0 | 24,026 |
| opus | `husk.shape` | claude-opus-5-5 | 4 | 29,437 | 0 | 15,994 |
| opus | `husk+paths.shape` | claude-opus-5-5 | 4 | 29,653 | 0 | 13,907 |
| opus | `husk+paths+external.shape` | claude-opus-5-5 | 4 | 29,463 | 0 | 11,448 |
| sonnet | `source` | claude-sonnet-5-5 | 4 | 29,675 | 0 | 747 |
| sonnet | `husk` | claude-sonnet-5-5 | 4 | 40,817 | 0 | 50,626 |
| sonnet | `husk+paths` | claude-sonnet-5-5 | 4 | 41,141 | 0 | 51,310 |
| sonnet | `husk+paths+external` | claude-sonnet-5-5 | 4 | 39,653 | 0 | 43,593 |
| sonnet | `husk.nonum` | claude-sonnet-5-5 | 4 | 40,863 | 0 | 66,375 |
| sonnet | `husk+paths.nonum` | claude-sonnet-5-5 | 4 | 41,185 | 0 | 52,127 |
| sonnet | `husk+paths+external.nonum` | claude-sonnet-5-5 | 4 | 39,701 | 0 | 51,577 |
| sonnet | `husk.shape` | claude-sonnet-5-5 | 4 | 29,449 | 0 | 37,993 |
| sonnet | `husk+paths.shape` | claude-sonnet-5-5 | 4 | 29,660 | 0 | 41,726 |
| sonnet | `husk+paths+external.shape` | claude-sonnet-5-5 | 4 | 29,472 | 0 | 36,657 |
