# QuickFIX/J Full CI — Critical Path Audit (2026-12-07)

## Decision
Pause expansion of Selective CI V3 and retain `research/selective-ci-v3-batch-20261207` as a separate, unpromoted research prototype. Continue Full CI performance engineering from verified `master` SHA `730945451ddc02ae84020205082b359587c2df61`. Do not reduce test scope or edit upstream.

## Measured evidence
| Metric | Original workflow [47642894647](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47642894647) | Optimized workflow [47645825741](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47645825741) |
|---|---:|---:|
| End-to-end wall time | 60:01 | 47:31 |
| Sum of runner time | 266.05 minutes | 273.07 minutes |
| Status | 9/9 successful | 21/21 successful |

Based on the previously audited run comparison, wall time improved ~20.8%, while aggregate runner time increased ~2.6%. This is **one pair of runs**, not a replicated performance confidence interval.

Selected timestamped Maven stage evidence from the optimized run:

| Environment | Lane | Maven stage | Seconds |
|---|---|---|---:|
| Ubuntu / JDK 8 | acceptance | build | 118.27 |
| Ubuntu / JDK 8 | acceptance | acceptance | 678.00 |
| Windows / JDK 8 | acceptance | build | 152.25 |
| Windows / JDK 8 | acceptance | acceptance | 671.72 |
| macOS / JDK 21 | acceptance | build | 235.22 |
| macOS / JDK 21 | acceptance | acceptance | 699.61 |
| Ubuntu / JDK 8 | standard | reactor | 807.87 |
| Ubuntu / JDK 11 | standard | reactor | 837.27 |
| Windows / JDK 8 | standard | reactor | 860.52 |
| macOS / JDK 21 | standard | reactor | 968.31 |

These are stage durations, not a complete critical-path attribution. The `max-parallel: 4` Unix matrix and `max-parallel: 3` Windows matrix introduce queuing; end-to-end latency cannot be inferred by simply summing stage values. Coverage and job scheduling also matter.

## Proposed single-batch research (no additional Full CI until implementation review)

1. **Critical path/queue decomposition:** calculate per-lane starting time, waiting time, build time, test time, artifact time and coverage tail from existing run logs and jobs; distinguish runner minutes from wall-clock.
2. **Acceptance waiting time:** isolate fixed waits, polling, and synchronization. Replace only where tests can wait on actual observable completion events and preserve assertions/timeouts. Verify tests can detect failures (negative/RED control) before judging speed.
3. **Repeated reactor build overhead:** inspect `standard` vs `acceptance` build stages for reuse opportunities and safe artifact provenance. Do not share a Java-version-specific compiled artifact across JDKs without bytecode/coverage equivalence evidence.
4. **Matrix scheduling:** identify whether acceptance or standard jobs dominate the last wave on Unix/macOS and Windows. Consider ordering/packing or grouping only after measuring the actual queue and build bottleneck.
5. **Full regression gate:** maintain the entire original 9 OS/JDK combination coverage, 1,900 tests per environment, bytecode and coverage checks where available. One consolidated final benchmark, not incremental Full CI runs.

## Priorities
P0 = analyze waiting and repeated reactor build time, then critical-path queue. P1 = implement a minimal, reversible change supported by stage evidence. P2 = single full matrix validation with both **wall** and **runner-minutes** compared to an identical or well-controlled baseline. Avoid expensive speculative parallel CI runs.

## Known limitations
- Time values above are extracted from successful existing jobs; no new Full run was triggered for this audit.
- Raw runner billing can differ by OS and billing tier; runner-minutes is not a monetary estimate.
- Selective CI's functional validation does not establish universal equivalence or justify dropping a full test lane.
