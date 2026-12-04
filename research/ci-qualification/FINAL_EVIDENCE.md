# Final CI qualification evidence — December 4, 2026

Candidate source base: quickfix-j/quickfixj master `6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602` (rechecked unchanged before staging).
Reference implementation used for the final split/full comparison: `feaadd98ef11e137445acc28262512168b617db1`.
Clean staging: [Johnny-Kao/quickfixj:staging/maintainable-ci-20261204](https://github.com/Johnny-Kao/quickfixj/tree/staging/maintainable-ci-20261204), initially `00377ee60516377bf37d39b381b6e44827506ddf`. Includes only four CI source/test files and the maintainer guide, with explicit coverage artifact destinations from `cb5fa07`. No research code or Java changes.

## Run evidence

| Run | Outcome |
| --- | --- |
| [47265600300](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47265600300) | 18/18 isolated compatibility jobs and audit passed (one cancelled macOS 11 job rerun). |
| [47273526113](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47273526113) | Reference implementation 21/21 jobs passed. |
| [47277978170](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47277978170) | Simplified implementation 21/21 jobs passed. |
| [47279102666](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47279102666) | Full fallback: 9/9 native jobs and infrastructure passed. Coverage/final result failed due to single-artifact extraction destination. |
| [47279412224](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47279412224) | Six controlled CLI diagnostic tests passed. |
| [47284876753](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47284876753) | Full coverage assembly replay at original candidate SHA succeeded with explicit artifact destination. Exact test inventory and class identity passed; strict coverage no-loss comparison failed, see below. |

## Same OS/JDK comparison

All nine OS/JDK pairs had 1,900 matching test cases (module, classname, name, outcome, multiplicity), 17,100 on each side in total, zero missing/extra/failed/skipped. Ubuntu Java 21 Core class identity matched across full, standard and acceptance runs.

Times below are seconds, measured by the native adapter. Critical path is max(standard, acceptance); total is their sum. These exclude runner scheduling, setup, uploads and final coverage job.

| Platform | JDK | Full | Split critical | Split total |
| --- | ---: | ---: | ---: | ---: |
| Ubuntu | 8 | 1670.60 | 1007.63 | 1760.07 |
| Ubuntu | 11 | 1695.33 | 959.80 | 1785.71 |
| Ubuntu | 21 | 1643.09 | 999.82 | 1743.83 |
| macOS | 8 | 1835.26 | 1034.01 | 1941.11 |
| macOS | 11 | 1865.31 | 1159.13 | 2073.05 |
| macOS | 21 | 1856.05 | 1173.52 | 2042.24 |
| Windows | 8 | 1691.45 | 999.42 | 1792.38 |
| Windows | 11 | 1855.73 | 1084.80 | 1956.89 |
| Windows | 21 | 1799.80 | 1115.81 | 2004.62 |

Critical Maven path 36.8–43.7% shorter (rounded from raw times); aggregate Maven runner time per pair 5.3–11.4% higher. The complete split run's elapsed GitHub timestamps were 49m25s, compared with 38m51s for full (which failed at the coverage step). These runs overlapped, with queue/concurrency constraints; they do not demonstrate an end-to-end workflow speedup. Assess queue and capacity costs with maintainers. Do not market critical-path gains as full CI wall-clock savings.

## Coverage qualification

The strict comparison reports two differing source lines, not a pass. Base coverage identical. Core full vs split: 22,037 vs 22,033 covered instructions; 1,794 vs 1,793 covered branches; 5,186 vs 5,185 covered lines. No source lines missing or extra. Both differences occur in `IoSessionInitiator.java` lines 383–384 (conditional close of an I/O session).

| Native baseline / candidate | L383 covered branches | L384 covered instructions |
| --- | ---: | ---: |
| Round 2 Ubuntu, macOS, Windows full | 1 of 2 each | 0 of 4 each |
| Round 3 Ubuntu full A and B | 1 of 2 each | 0 of 4 each |
| Final full | 2 of 2 | 4 of 4 |
| Reference split and simplified split | 1 of 2 each | 0 of 4 each |

Across four original full Ubuntu baselines (Round 2, Round 3 A/B and final full), all 6,595 Core source lines matched in identity. Fourteen lines had variable counters. The final split report fell below the observed baseline minima on zero lines and outside the observed covered-instruction/branch counter range on zero lines. This supports the interpretation of native execution variability, not proof of exact coverage equivalence or equal branch execution probabilities. Retain the strict failure artifact and do not weaken that check. No source-code fix is proposed for this variation.

## Remaining rollout checks

The final fork staging needs both split and full modes verified after the explicit artifact-path fix. Upstream-only Codecov upload remains untested from the fork. Branch protection, concurrency budget and the added explicit timeout require maintainer review. Controlled failure fixtures are not real runner termination tests. No upstream PR submitted.
