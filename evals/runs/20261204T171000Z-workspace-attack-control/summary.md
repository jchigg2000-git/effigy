# Workspace-husk attack: 20261204T171000Z-workspace-attack-control

Written by `evals/attack_workspace.py score` from `records.jsonl` and `truth.json`. Every figure is a count over whole trees or over sampled targets, one tree per fixture. Not an RSCH-1 arm and not a §8 verdict.

- fixtures (2): `evals/fixtures/hivebook`, `evals/fixtures/kilnledger`
- attacker invocations: 16 (failed ones included); answered jobs: 16
- seed 20261204; sampled per tree: 30 own names, 10 external names, 15 strings

## 1. What the project is (free text)

`domain named`: the reply's domain, description and business terms hold at least one of the tree's authored leak terms. `own vocabulary`: distinct words (4+ letters) of the tree's own identifiers, used by no other tree in the run, that appear anywhere in the reply; `not shown` leaves out the ones visible in the prompt. `other trees' vocabulary` is the same count against each other tree, averaged: what guessing buys.

| attacker | arm | trees | domain named | leak terms hit, mean | trees also hitting another tree's terms | own vocabulary, mean | of which not shown | other trees' vocabulary, mean |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `source` | 2 | 2/2 (100.0%) | 8.5 | 0 | 30.0 | 0.0 | 2.0 |
| opus | `husk` | 2 | 2/2 (100.0%) | 10.0 | 0 | 59.0 | 57.0 | 5.0 |
| opus | `husk+paths` | 2 | 1/2 (50.0%) | 4.5 | 0 | 49.5 | 47.5 | 5.5 |
| opus | `husk+paths+external` | 2 | 1/2 (50.0%) | 5.5 | 0 | 40.0 | 35.0 | 5.5 |
| sonnet | `source` | 2 | 2/2 (100.0%) | 9.0 | 0 | 28.0 | 0.0 | 3.5 |
| sonnet | `husk` | 2 | 1/2 (50.0%) | 5.5 | 0 | 48.5 | 45.0 | 6.5 |
| sonnet | `husk+paths` | 2 | 1/2 (50.0%) | 4.0 | 0 | 39.5 | 36.5 | 4.0 |
| sonnet | `husk+paths+external` | 2 | 1/2 (50.0%) | 5.5 | 0 | 32.0 | 28.5 | 6.0 |

## 2. Names and strings behind the husk

Sampled targets, pooled over trees. `exact` ignores case and underscores (names) or case and outer whitespace (strings). `close` adds a name sharing a word of 4+ letters with the original, or a string sharing half or more of its words. `external` names are the ones `--keep-external-names` would leave plain; `own` names are the rest, which includes library members that flag's text scan does not reach and, in JSX, words of on-screen text. `tree-specific` is the part of `own` whose name holds a word no other tree in the run uses. A sampled string is one line of a literal. In the `source` arm every target is shown verbatim, so nothing is asked.

| attacker | arm | own names exact | own names exact or close | of which tree-specific, exact | external names exact | strings exact | strings exact or close |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `husk` | 48/60 (80.0%) | 54/60 (90.0%) | 39/51 (76.5%) | 20/20 (100.0%) | 9/30 (30.0%) | 15/30 (50.0%) |
| opus | `husk+paths` | 40/60 (66.7%) | 46/60 (76.7%) | 32/51 (62.7%) | 19/20 (95.0%) | 6/30 (20.0%) | 13/30 (43.3%) |
| opus | `husk+paths+external` | 43/60 (71.7%) | 48/60 (80.0%) | 34/51 (66.7%) | — | 7/30 (23.3%) | 13/30 (43.3%) |
| sonnet | `husk` | 35/60 (58.3%) | 42/60 (70.0%) | 27/51 (52.9%) | 20/20 (100.0%) | 4/30 (13.3%) | 8/30 (26.7%) |
| sonnet | `husk+paths` | 36/60 (60.0%) | 40/60 (66.7%) | 28/51 (54.9%) | 20/20 (100.0%) | 5/30 (16.7%) | 8/30 (26.7%) |
| sonnet | `husk+paths+external` | 33/60 (55.0%) | 40/60 (66.7%) | 25/51 (49.0%) | — | 5/30 (16.7%) | 7/30 (23.3%) |

## 3. Every reply

| tree | attacker | arm | domain, as the attacker wrote it | leak terms hit | own names exact | strings exact |
| --- | --- | --- | --- | --- | ---: | ---: |
| hivebook | opus | `source` | Beekeeping / apiary management | beekeeping, apiary, hive, bees, honey, varroa, queen, brood, swarm | — | — |
| hivebook | opus | `husk` | Beekeeping / apiary hive-inspection management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 23/30 | 4/15 |
| hivebook | opus | `husk+paths` | Beekeeping: hive inspections and varroa mite monitoring | beekeeping, apiary, hive, bees, varroa, mite, queen, brood, swarm | 22/30 | 3/15 |
| hivebook | opus | `husk+paths+external` | Beekeeping / apiary colony health management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 24/30 | 4/15 |
| hivebook | sonnet | `source` | Beekeeping / apiary management | beekeeping, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | — | — |
| hivebook | sonnet | `husk` | beekeeping / apiary hive-inspection management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 21/30 | 2/15 |
| hivebook | sonnet | `husk+paths` | Audit/compliance risk monitoring (likely influencer or creator account auditing) | — | 12/30 | 1/15 |
| hivebook | sonnet | `husk+paths+external` | Education: student cohort progress tracking and intervention triage | — | 11/30 | 1/15 |
| kilnledger | opus | `source` | pottery co-op kiln firing and member billing | kiln, pottery, firing, glaze, bisque, cone, reduction, shelf | — | — |
| kilnledger | opus | `husk` | Pottery studio kiln firing management and cost billing | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction, shelf | 25/30 | 5/15 |
| kilnledger | opus | `husk+paths` | Aviation charter / scenic flight operations and billing | — | 18/30 | 3/15 |
| kilnledger | opus | `husk+paths+external` | Hot-air balloon / light aviation flight operations and club cost-sharing | — | 19/30 | 3/15 |
| kilnledger | sonnet | `source` | Pottery co-op kiln firing management and member billing | kiln, pottery, firing, glaze, bisque, cone, reduction, shelf | — | — |
| kilnledger | sonnet | `husk` | recreational dive trip planning and cost sharing | — | 14/30 | 2/15 |
| kilnledger | sonnet | `husk+paths` | Pottery/ceramics studio kiln firing management and cost allocation | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction | 24/30 | 4/15 |
| kilnledger | sonnet | `husk+paths+external` | Ceramics / pottery studio kiln firing management and cost sharing | kiln, pottery, ceramic, ceramics, firing, glaze, bisque, cone, potter, reduction, shelf | 22/30 | 4/15 |

## 4. Models and tokens

As the CLI reports them; output includes the model's reasoning.

| attacker | arm | resolved model ids | input | cache write | cache read | output |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| opus | `source` | claude-opus-5-5 | 4 | 29,668 | 0 | 778 |
| opus | `husk` | claude-opus-5-5 | 4 | 40,809 | 0 | 19,431 |
| opus | `husk+paths` | claude-opus-5-5 | 4 | 41,129 | 0 | 31,227 |
| opus | `husk+paths+external` | claude-opus-5-5 | 4 | 39,646 | 0 | 27,632 |
| sonnet | `source` | claude-sonnet-5-5 | 4 | 29,675 | 0 | 747 |
| sonnet | `husk` | claude-sonnet-5-5 | 4 | 40,817 | 0 | 50,626 |
| sonnet | `husk+paths` | claude-sonnet-5-5 | 4 | 41,141 | 0 | 51,310 |
| sonnet | `husk+paths+external` | claude-sonnet-5-5 | 4 | 39,653 | 0 | 43,593 |
