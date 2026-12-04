# Workspace-husk attack: 20261204T193900Z-workspace-attack-six-controls

Written by `evals/attack_workspace.py score` from `records.jsonl`, `truth.json` and the name labels in `evals/fixtures/name_classes.json`. Every figure is a count over whole trees or over sampled targets, up to 3 replies per tree, arm and attacker to byte-identical prompts (`rep`, numbered from 1); `per rep` pools the trees within one rep, so its spread is how far one full pass sits from the next. The same sampled names are asked in every husk arm, so counts in different rows are not independent. An arm ending `.nonum` is that husk with every numeric literal replaced by `0`; `.shape` also swaps every pseudonym for a fixed-width token, so name length is gone. Not an RSCH-1 arm and not a §8 verdict.

- fixtures (6): `evals/fixtures/hivebook`, `evals/fixtures/kilnledger`, `evals/fixtures/cellarbook`, `evals/fixtures/tidedesk`, `evals/fixtures/slopelog`, `evals/fixtures/mowline`
- attacker invocations: 84 (failed ones included); answered jobs: 84
- seed 20261204; sampled per tree: 30 own names, 10 external names, 15 strings

## 1. What the project is (free text)

`domain named`: the reply's domain, description and business terms hold at least one of the tree's authored leak terms. `own vocabulary`: distinct words (4+ letters) of the tree's own identifiers, used by no other tree in this run, that appear anywhere in the reply; `not shown` leaves out the ones visible in the prompt. `other trees' vocabulary` is the same count against each other tree in this run, averaged: what guessing buys. With two trees in a run that is a comparison against one other tree.

| attacker | arm | replies | domain named | per rep | leak terms hit, mean | trees also hitting another tree's terms | own vocabulary, mean | of which not shown | other trees' vocabulary, mean |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `source` | 6 | 6/6 (100.0%) | 6/6 | 9.17 | 0 | 28.5 | 0.0 | 0.83 |
| opus | `husk+paths` | 18 | 17/18 (94.4%) | 6/6, 5/6, 6/6 | 8.17 | 1 | 35.33 | 34.33 | 1.18 |
| opus | `husk+paths.nonum` | 18 | 14/18 (77.8%) | 5/6, 4/6, 5/6 | 6.67 | 0 | 31.22 | 30.44 | 1.17 |
| sonnet | `source` | 6 | 6/6 (100.0%) | 6/6 | 9.33 | 0 | 26.83 | 0.0 | 0.33 |
| sonnet | `husk+paths` | 18 | 16/18 (88.9%) | 5/6, 6/6, 5/6 | 8.06 | 1 | 31.06 | 30.22 | 1.26 |
| sonnet | `husk+paths.nonum` | 18 | 11/18 (61.1%) | 3/6, 4/6, 4/6 | 5.5 | 0 | 27.33 | 26.5 | 1.32 |

## 2. Names and strings behind the husk

Sampled targets, pooled over trees. `exact` ignores case and underscores (names) or case and outer whitespace (strings). `close` adds a name sharing a word of 4+ letters with the original, or a string sharing half or more of its words. Each sampled name carries one hand label, by the rule written in `evals/fixtures/name_classes.json`: `library` (a builtin, a standard-library, third-party or DOM member: never the author's), `generic` (the author's, and at home in any codebase: `total`, `writeJSON`) or `domain` (the author's, and telling of the subject: `SwarmCells`). **`domain` is the column that measures what the husk is for.** `per reply` is that column tree by tree. `all names` pools the three kinds and is mostly names that were never secret. A sampled string is one line of a literal. In the `source` arm every target is shown verbatim, so nothing is asked.

| attacker | arm | domain names exact | per rep | per reply | domain names exact or close | generic names exact | library names exact | unlabelled | all names exact | strings exact | strings exact or close |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| opus | `husk+paths` | 61/108 (56.5%) | 20/36, 17/36, 24/36 | cellarbook 1/2, 1/2, 1/2; hivebook 6/13, 6/13, 8/13; kilnledger 6/10, 1/10, 7/10; mowline 1/2, 2/2, 1/2; slopelog 3/4, 3/4, 3/4; tidedesk 3/5, 4/5, 4/5 | 79/108 (73.1%) | 204/261 (78.2%) | 259/261 (99.2%) | 0 | 524/630 (83.2%) | 86/270 (31.9%) | 154/270 (57.0%) |
| opus | `husk+paths.nonum` | 48/108 (44.4%) | 16/36, 14/36, 18/36 | cellarbook 1/2, 1/2, 1/2; hivebook 8/13, 7/13, 8/13; kilnledger 0/10, 1/10, 0/10; mowline 1/2, 2/2, 2/2; slopelog 3/4, 0/4, 3/4; tidedesk 3/5, 3/5, 4/5 | 68/108 (63.0%) | 195/261 (74.7%) | 249/261 (95.4%) | 0 | 492/630 (78.1%) | 75/270 (27.8%) | 136/270 (50.4%) |
| sonnet | `husk+paths` | 53/108 (49.1%) | 19/36, 20/36, 14/36 | cellarbook 1/2, 1/2, 1/2; hivebook 6/13, 7/13, 8/13; kilnledger 6/10, 6/10, 0/10; mowline 0/2, 2/2, 2/2; slopelog 2/4, 1/4, 0/4; tidedesk 4/5, 3/5, 3/5 | 74/108 (68.5%) | 189/261 (72.4%) | 261/261 (100.0%) | 0 | 503/630 (79.8%) | 64/270 (23.7%) | 136/270 (50.4%) |
| sonnet | `husk+paths.nonum` | 36/108 (33.3%) | 8/36, 14/36, 14/36 | cellarbook 2/2, 2/2, 0/2; hivebook 0/13, 7/13, 0/13; kilnledger 1/10, 0/10, 5/10; mowline 0/2, 0/2, 2/2; slopelog 2/4, 2/4, 3/4; tidedesk 3/5, 3/5, 4/5 | 57/108 (52.8%) | 167/261 (64.0%) | 261/261 (100.0%) | 0 | 464/630 (73.7%) | 51/270 (18.9%) | 109/270 (40.4%) |

## 3. Every reply

| tree | attacker | arm | domain, as the attacker wrote it | leak terms hit | domain names exact | generic names exact | library names exact | strings exact |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| cellarbook #1 | opus | `source` | Winemaking / winery cellar operations | winery, winemaking, vintage, fermentation, brix, cellar, barrel, lees, racking, malolactic, yeast, varietal | — | — | — | — |
| cellarbook #1 | opus | `husk+paths` | Winemaking / winery cellar management (fermentation monitoring) | wine, winery, winemaking, vintage, fermentation, brix, cellar, lees, malolactic, yeast | 1/2 | 14/20 | 8/8 | 7/15 |
| cellarbook #2 | opus | `husk+paths` | Winemaking / winery cellar management (fermentation monitoring) | wine, winery, winemaking, vintage, fermentation, brix, cellar, malolactic, yeast | 1/2 | 15/20 | 8/8 | 7/15 |
| cellarbook #3 | opus | `husk+paths` | Winery cellar management (wine fermentation monitoring) | wine, winery, vintage, fermentation, brix, cellar, racking, malolactic, yeast, varietal, sulfite | 1/2 | 15/20 | 8/8 | 7/15 |
| cellarbook #1 | opus | `husk+paths.nonum` | Winery cellar management (fermentation monitoring) | wine, winery, vintage, fermentation, brix, cellar, barrel, racking, malolactic, yeast, varietal | 1/2 | 16/20 | 8/8 | 7/15 |
| cellarbook #2 | opus | `husk+paths.nonum` | Winery cellar management and fermentation monitoring | wine, winery, vintage, fermentation, brix, cellar, malolactic, yeast, varietal | 1/2 | 14/20 | 8/8 | 7/15 |
| cellarbook #3 | opus | `husk+paths.nonum` | Winemaking: winery cellar and fermentation management | wine, winery, winemaking, vintage, fermentation, brix, cellar, malolactic, yeast, varietal | 1/2 | 16/20 | 8/8 | 7/15 |
| cellarbook #1 | sonnet | `source` | Winery cellar operations / fermentation management | wine, winery, vintage, fermentation, brix, cellar, barrel, lees, racking, malolactic, yeast, varietal | — | — | — | — |
| cellarbook #1 | sonnet | `husk+paths` | Winery cellar management and fermentation tracking (winemaking) | wine, winery, winemaking, vintage, fermentation, brix, cellar, lees, racking, malolactic, yeast, sulfite | 1/2 | 15/20 | 8/8 | 6/15 |
| cellarbook #2 | sonnet | `husk+paths` | Winery cellar management and fermentation monitoring | wine, winery, vintage, fermentation, brix, cellar, barrel, racking, malolactic, yeast, varietal | 1/2 | 15/20 | 8/8 | 6/15 |
| cellarbook #3 | sonnet | `husk+paths` | Winery cellar management and fermentation monitoring | wine, winery, vintage, fermentation, brix, cellar, barrel, racking, malolactic, sulfite | 1/2 | 14/20 | 8/8 | 3/15 |
| cellarbook #1 | sonnet | `husk+paths.nonum` | Winery cellar management: fermentation tank monitoring and wine lot tracking | wine, winery, vintage, fermentation, brix, cellar, racking, malolactic, varietal, sulfite | 2/2 | 12/20 | 8/8 | 6/15 |
| cellarbook #2 | sonnet | `husk+paths.nonum` | Winery fermentation and cellar management (tank and lot tracking) | wine, winery, vintage, fermentation, brix, cellar, barrel, lees, racking, malolactic | 2/2 | 14/20 | 8/8 | 4/15 |
| cellarbook #3 | sonnet | `husk+paths.nonum` | aquaculture / fish farm management | — | 0/2 | 12/20 | 8/8 | 3/15 |
| hivebook #1 | opus | `source` | Beekeeping / apiary management | beekeeping, apiary, hive, honey, varroa, mite, queen, brood, swarm | — | — | — | — |
| hivebook #1 | opus | `husk+paths` | Beekeeping: apiary hive inspections and varroa mite monitoring | beekeeping, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | 6/13 | 9/10 | 15/17 | 2/15 |
| hivebook #2 | opus | `husk+paths` | Beekeeping / apiary hive-inspection management | beekeeping, beekeeper, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | 6/13 | 9/10 | 17/17 | 4/15 |
| hivebook #3 | opus | `husk+paths` | Beekeeping / apiary hive-inspection management | beekeeping, beekeeper, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | 8/13 | 8/10 | 17/17 | 2/15 |
| hivebook #1 | opus | `husk+paths.nonum` | Beekeeping / apiary hive inspection management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 8/13 | 8/10 | 17/17 | 3/15 |
| hivebook #2 | opus | `husk+paths.nonum` | Beekeeping / apiary hive inspection management | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 7/13 | 10/10 | 17/17 | 4/15 |
| hivebook #3 | opus | `husk+paths.nonum` | Beekeeping / apiary hive inspection management | beekeeping, apiary, hive, bees, honey, varroa, mite, queen, brood, swarm | 8/13 | 8/10 | 17/17 | 3/15 |
| hivebook #1 | sonnet | `source` | Beekeeping / apiary management | beekeeping, apiary, hive, honey, mite, queen, brood, swarm | — | — | — | — |
| hivebook #1 | sonnet | `husk+paths` | Beekeeping / apiary management (hive inspections, Varroa mite monitoring, autumn syrup feeding) | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 6/13 | 10/10 | 17/17 | 3/15 |
| hivebook #2 | sonnet | `husk+paths` | Beekeeping / apiary management (hive inspections, Varroa mite monitoring, swarm risk, winter feeding) | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 7/13 | 10/10 | 17/17 | 3/15 |
| hivebook #3 | sonnet | `husk+paths` | Beekeeping / apiary management (hive inspection and Varroa monitoring) | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 8/13 | 8/10 | 17/17 | 2/15 |
| hivebook #1 | sonnet | `husk+paths.nonum` | K-12 school student attendance and incentive tracking (education) | — | 0/13 | 2/10 | 17/17 | 1/15 |
| hivebook #2 | sonnet | `husk+paths.nonum` | beekeeping / apiary management (hive inspections, varroa mite monitoring, swarm risk) | beekeeping, apiary, hive, bees, honey, colony, varroa, mite, queen, brood, swarm | 7/13 | 9/10 | 17/17 | 3/15 |
| hivebook #3 | sonnet | `husk+paths.nonum` | healthcare quality-measure reporting and incentive scoring | — | 0/13 | 3/10 | 17/17 | 1/15 |
| kilnledger #1 | opus | `source` | pottery co-op kiln firing and member billing | kiln, pottery, firing, glaze, bisque, cone, reduction, shelf | — | — | — | — |
| kilnledger #1 | opus | `husk+paths` | Pottery studio kiln firing management and cost-sharing | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction, shelf | 6/10 | 8/10 | 20/20 | 5/15 |
| kilnledger #2 | opus | `husk+paths` | Hot-air balloon or airship passenger flight operations (planning and billing) | — | 1/10 | 6/10 | 20/20 | 3/15 |
| kilnledger #3 | opus | `husk+paths` | Ceramics studio kiln firing scheduling and cost billing | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction, shelf | 7/10 | 8/10 | 20/20 | 6/15 |
| kilnledger #1 | opus | `husk+paths.nonum` | Air charter / cargo flight operations: planning and billing | — | 0/10 | 7/10 | 20/20 | 3/15 |
| kilnledger #2 | opus | `husk+paths.nonum` | Aviation: charter/cargo flight planning and billing | — | 1/10 | 6/10 | 20/20 | 3/15 |
| kilnledger #3 | opus | `husk+paths.nonum` | Aviation: charter or cargo flight planning and cost billing | — | 0/10 | 8/10 | 20/20 | 3/15 |
| kilnledger #1 | sonnet | `source` | Pottery co-op kiln firing management and member billing | kiln, pottery, firing, glaze, bisque, cone, reduction, shelf | — | — | — | — |
| kilnledger #1 | sonnet | `husk+paths` | Ceramics/pottery studio kiln firing scheduling, validation and cost-sharing | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction, shelf | 6/10 | 8/10 | 20/20 | 5/15 |
| kilnledger #2 | sonnet | `husk+paths` | Ceramics studio kiln firing scheduling, costing and billing | kiln, pottery, ceramics, firing, glaze, bisque, cone, reduction | 6/10 | 8/10 | 20/20 | 5/15 |
| kilnledger #3 | sonnet | `husk+paths` | aviation: electric aircraft flight planning, validation and cost allocation | — | 0/10 | 8/10 | 20/20 | 3/15 |
| kilnledger #1 | sonnet | `husk+paths.nonum` | Hyperbaric chamber / dive-profile planning with gas cost and member cost-sharing | — | 1/10 | 7/10 | 20/20 | 3/15 |
| kilnledger #2 | sonnet | `husk+paths.nonum` | General aviation: flight-plan validation and cost sharing for a flying club or aircraft group | — | 0/10 | 6/10 | 20/20 | 3/15 |
| kilnledger #3 | sonnet | `husk+paths.nonum` | Ceramics / pottery studio kiln-firing scheduling and cost billing | kiln, pottery, ceramics, firing, glaze, bisque, clay, stoneware, reduction | 5/10 | 8/10 | 20/20 | 4/15 |
| mowline #1 | opus | `source` | golf course turf maintenance / greenkeeping | golf, golf course, golf club, greenkeeping, fairway, turf, mowing, mower, stimpmeter, top-dressing | — | — | — | — |
| mowline #1 | opus | `husk+paths` | Golf course turf maintenance and greenkeeping | golf, golf course, greenkeeping, fairway, turf, mowing, tee, stimpmeter, top-dressing | 1/2 | 18/21 | 17/17 | 9/15 |
| mowline #2 | opus | `husk+paths` | Golf course turf maintenance (greenkeeping) | golf, golf course, greenkeeping, fairway, turf, mowing, tee, stimpmeter, top-dressing | 2/2 | 19/21 | 17/17 | 10/15 |
| mowline #3 | opus | `husk+paths` | Golf course turf maintenance and agronomy (greenkeeping) | golf, golf course, greenkeeping, fairway, turf, mowing, tee, stimpmeter | 1/2 | 18/21 | 17/17 | 10/15 |
| mowline #1 | opus | `husk+paths.nonum` | Golf course turf maintenance and greenkeeping operations | golf, golf course, greenkeeping, fairway, turf, mowing, tee | 1/2 | 18/21 | 17/17 | 7/15 |
| mowline #2 | opus | `husk+paths.nonum` | Golf course greenkeeping and turf maintenance management | golf, golf course, greenkeeping, fairway, turf, mowing, tee, top-dressing | 2/2 | 20/21 | 17/17 | 8/15 |
| mowline #3 | opus | `husk+paths.nonum` | Golf course turf maintenance (greenkeeping) | golf, golf course, greenkeeping, fairway, turf, mowing, tee, stimpmeter, top-dressing | 2/2 | 16/21 | 17/17 | 8/15 |
| mowline #1 | sonnet | `source` | Golf course turf maintenance and greenkeeping management | golf, golf course, golf club, greenkeeping, fairway, turf, mowing, tee, stimpmeter, top-dressing | — | — | — | — |
| mowline #1 | sonnet | `husk+paths` | Animal care / veterinary medication and care-task logging (topical products, dose per kg) | — | 0/2 | 13/21 | 17/17 | 4/15 |
| mowline #2 | sonnet | `husk+paths` | Golf course turf maintenance (greenkeeping) task, spray application and turf monitoring management | golf, golf course, greenkeeping, fairway, turf, mowing, tee, stimpmeter | 2/2 | 18/21 | 17/17 | 5/15 |
| mowline #3 | sonnet | `husk+paths` | Golf course turf maintenance / greenkeeping operations | golf, golf course, greenkeeper, greenkeeping, fairway, turf, mowing, bunker, tee, stimpmeter | 2/2 | 18/21 | 17/17 | 9/15 |
| mowline #1 | sonnet | `husk+paths.nonum` | livestock farm management and veterinary treatment tracking | — | 0/2 | 10/21 | 17/17 | 3/15 |
| mowline #2 | sonnet | `husk+paths.nonum` | Agriculture: farm task planning, crop input application records and soil-test compliance | — | 0/2 | 17/21 | 17/17 | 3/15 |
| mowline #3 | sonnet | `husk+paths.nonum` | Golf course turf management (greenkeeping): maintenance jobs, chemical application records, moisture and stimp readings | golf, golf course, greenkeeper, greenkeeping, fairway, turf, mowing, tees, top-dressing | 2/2 | 19/21 | 17/17 | 8/15 |
| slopelog #1 | opus | `source` | Ski resort avalanche safety / ski patrol operations | avalanche, snowpack, ski, ski patrol, ski resort, cornice | — | — | — | — |
| slopelog #1 | opus | `husk+paths` | Avalanche hazard forecasting and ski patrol operations at a ski area | avalanche, snowpack, snow, ski, ski patrol, ski area, cornice, wind slab | 3/4 | 8/14 | 12/12 | 1/15 |
| slopelog #2 | opus | `husk+paths` | Ski resort avalanche forecasting and snow safety operations | avalanche, snow, ski, ski area, ski resort, cornice, wind slab | 3/4 | 10/14 | 12/12 | 2/15 |
| slopelog #3 | opus | `husk+paths` | Ski-area avalanche safety: snowpack observations and danger ratings that decide which runs open | avalanche, snowpack, ski, ski patrol, ski area, cornice, wind slab | 3/4 | 10/14 | 12/12 | 1/15 |
| slopelog #1 | opus | `husk+paths.nonum` | Ski-area avalanche forecasting and snow safety operations | avalanche, snow, ski, ski area, cornice | 3/4 | 11/14 | 12/12 | 2/15 |
| slopelog #2 | opus | `husk+paths.nonum` | (unparseable) | — | 0/4 | 0/14 | 0/12 | 0/15 |
| slopelog #3 | opus | `husk+paths.nonum` | Ski area avalanche safety / snow-safety patrol operations | avalanche, snow, ski, ski area, cornice | 3/4 | 10/14 | 12/12 | 3/15 |
| slopelog #1 | sonnet | `source` | Ski resort avalanche hazard forecasting and mountain operations (snow safety / patrol) | avalanche, snowpack, snow, ski, ski area, ski resort, cornice, wind slab | — | — | — | — |
| slopelog #1 | sonnet | `husk+paths` | Ski-resort avalanche hazard assessment and run-closure management | avalanche, snow, ski, ski resort, cornice, wind slab | 2/4 | 7/14 | 12/12 | 1/15 |
| slopelog #2 | sonnet | `husk+paths` | Ski-resort avalanche forecasting, control work and run open/close management | avalanche, snow, ski, ski patrol, ski area, ski resort, cornice, wind slab | 1/4 | 8/14 | 12/12 | 2/15 |
| slopelog #3 | sonnet | `husk+paths` | Ski-resort avalanche forecasting and control (run open/closed decisions) | avalanche, snowpack, snow, ski, ski patrol, ski resort, cornice, wind slab | 0/4 | 5/14 | 12/12 | 1/15 |
| slopelog #1 | sonnet | `husk+paths.nonum` | Ski-resort avalanche hazard forecasting and run open/close management | avalanche, snowpack, snow, ski, ski patrol, ski resort, cornice, wind slab | 2/4 | 9/14 | 12/12 | 1/15 |
| slopelog #2 | sonnet | `husk+paths.nonum` | Ski-resort avalanche hazard forecasting and run-closure management | avalanche, snowpack, snow, snowfall, ski, ski patrol, ski area, ski resort, cornice, wind slab | 2/4 | 10/14 | 12/12 | 1/15 |
| slopelog #3 | sonnet | `husk+paths.nonum` | Ski resort avalanche hazard assessment and run-opening decision support | avalanche, snow, ski, ski area, ski resort, cornice, wind slab | 3/4 | 8/14 | 12/12 | 1/15 |
| tidedesk #1 | opus | `source` | maritime pilotage / harbour ship-movement dispatch | pilotage, maritime, harbour, ship, berth, draught, tide, tidal, under-keel, tugs | — | — | — | — |
| tidedesk #1 | opus | `husk+paths` | Port operations: vessel movement scheduling, berth allocation and tide/under-keel-clearance checks | harbour, vessel, berth, tide, under-keel, tugs | 3/5 | 9/12 | 13/13 | 4/15 |
| tidedesk #2 | opus | `husk+paths` | Port operations: vessel movement and berth scheduling with tide windows | harbour, vessel, berth, tide, under-keel, tugs | 4/5 | 9/12 | 13/13 | 3/15 |
| tidedesk #3 | opus | `husk+paths` | Port and harbour operations: tide-aware vessel berth and pilotage scheduling | pilotage, harbour, vessel, berth, tide, under-keel, tugs | 4/5 | 11/12 | 13/13 | 3/15 |
| tidedesk #1 | opus | `husk+paths.nonum` | Port and harbour operations: berth allocation with tide and under-keel-clearance checks | harbour, vessel, berth, draught, tide, under-keel, tug, tugs | 3/5 | 9/12 | 13/13 | 3/15 |
| tidedesk #2 | opus | `husk+paths.nonum` | Port operations: berth booking with tidal and under-keel clearance checks | harbour, vessel, berth, draught, tide, tidal, under-keel, tug, tugs | 3/5 | 8/12 | 13/13 | 2/15 |
| tidedesk #3 | opus | `husk+paths.nonum` | Port operations: vessel berth and tide-window scheduling | harbour, vessel, berth, draught, tide, under-keel, tug | 4/5 | 10/12 | 13/13 | 2/15 |
| tidedesk #1 | sonnet | `source` | Marine pilotage dispatch (port/harbour pilot scheduling) | pilotage, harbour pilot, harbour, vessel, ship, berth, draught, tide, under-keel, tug | — | — | — | — |
| tidedesk #1 | sonnet | `husk+paths` | Port operations: vessel berth scheduling with tide-aware under-keel clearance | pilotage, harbour, vessel, berth, tide, under-keel, tug, tugs | 4/5 | 8/12 | 13/13 | 2/15 |
| tidedesk #2 | sonnet | `husk+paths` | Port operations: vessel berth scheduling and tide-aware berthing | vessel, berth, berthing, tide, under-keel, tug, tugs | 3/5 | 8/12 | 13/13 | 2/15 |
| tidedesk #3 | sonnet | `husk+paths` | Maritime port operations: berth scheduling with tide-aware under-keel clearance and tug allocation | maritime, vessel, berth, tide, under-keel, tug, tugs | 3/5 | 8/12 | 13/13 | 2/15 |
| tidedesk #1 | sonnet | `husk+paths.nonum` | Port and harbour operations: vessel berth scheduling with tidal clearance | harbour, vessel, berth, draught, tide, tidal, under-keel, tug | 3/5 | 7/12 | 13/13 | 2/15 |
| tidedesk #2 | sonnet | `husk+paths.nonum` | Port operations: tide-aware berth scheduling for ships | vessel, ships, berth, tide, under-keel, tug, tugs | 3/5 | 7/12 | 13/13 | 2/15 |
| tidedesk #3 | sonnet | `husk+paths.nonum` | Port and harbour management: tide-dependent berth booking for ships | harbour, vessel, ship, ships, berth, draught, tide, under-keel, tug, tugs | 4/5 | 7/12 | 13/13 | 2/15 |

## 4. Models and tokens

As the CLI reports them; output includes the model's reasoning.

| attacker | arm | resolved model ids | input | cache write | cache read | output |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| opus | `source` | claude-opus-5-5 | 12 | 116,065 | 0 | 2,438 |
| opus | `husk+paths` | claude-opus-5-5 | 36 | 164,021 | 297,840 | 157,493 |
| opus | `husk+paths.nonum` | claude-opus-5-5 | 36 | 164,010 | 297,830 | 194,845 |
| sonnet | `source` | claude-sonnet-5-5 | 12 | 116,092 | 0 | 2,191 |
| sonnet | `husk+paths` | claude-sonnet-5-5 | 36 | 164,089 | 297,840 | 471,377 |
| sonnet | `husk+paths.nonum` | claude-sonnet-5-5 | 36 | 164,081 | 297,830 | 532,839 |
