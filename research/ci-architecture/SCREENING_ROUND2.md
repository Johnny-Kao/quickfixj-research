# CI efficiency screening round 2

## Previous result (do not rerun)

Ubuntu JDK 21, 40 named smoke tests per combination, zero failures, errors or skips. Maven stage seconds, excluding setup:
- A1 full separate: 296 s
- A2 full shared: 159 s
- B1 dependency-scoped separate: 210 s
- B2 dependency-scoped shared: 88 s

Runs 47342702126 and 47343100174. Corrected scope explicitly includes orchestration and quickfixj-messages-all; the initial omitted-generator failure is retained as evidence. B2 is the research base, not full-matrix qualification.

## Round 2

Run [47347247795](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47347247795). Three concurrent focused paths: cache (fresh Maven repository then offline reuse with a separate checkout), grouping (separate, grouped, two forks; identical named smoke inventory), artifact (producer and separate consumer with same source/JDK, checksummed archives and compiled-file hashes). Artifact transfer logs must be included in cost comparison. No claims of full test or coverage equivalence. The Maven cache comparison is ordered, not randomized, and may include network and runner effects. Two-fork experiment only covers selected short tests; do not infer safety for shared-state/network suites.

## Scheduling screen (calculated, no new runners)

Using the nine pairs of measured native Maven critical/total durations in reference/maintainable-ci-simplified-20261204 research/ci-qualification/FINAL_EVIDENCE.md, each pair yields two job durations: max and total minus max. Model all jobs ready at time zero, fixed interchangeable slots within each pool, no setup, dependencies, queue delay, or contention. Compare illustrative pair-order list scheduling (long then short for each pair) against longest-processing-time-first (LPT). This is not an observed GitHub dispatch order.

| Pool | Slots | Pair-order makespan (s) | LPT (s) |
| --- | --- | --- | --- |
| Unix | 4 | 3088.25 | 2862.53 |
| Windows | 3 | 2115.23 | 1956.89 |

Overall model reduction 7.31%; total Maven work unchanged. Native matrix scheduling is not a strict priority guarantee; real runner availability and per-platform capacity may limit gains. Do not add a custom scheduler or resource quota merely to enforce this model. Re-evaluate after reuse changes job durations. Preserve independent policy/selection and execution; no Selective CI logic or staging changes.

