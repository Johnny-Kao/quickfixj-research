# Full CI — Unix Matrix Scheduling Experiment

## Scope and exact change

Research branch: `research/full-ci-critical-path-20261207` based on verified master `730945451ddc02ae84020205082b359587c2df61`.

One scheduling change in `.github/workflows/maven.yml`:
`test-unix.strategy.max-parallel: 4 -> 12`.
All 18 split-matrix lanes (Ubuntu/macOS/Windows × JDK8/11/21 × Standard/Acceptance), Windows concurrency 3, Maven commands, test inventory, JDK versions, coverage and fail gates remain unchanged.

Added static contract tests verifying Linux/macOS matrix, JDKs, lanes, Windows matrix and scheduling limits.

## Why this is the first experiment

Successful optimized baseline [47645825741](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47645825741): 47m31s wall, 273.07 runner-minutes. Original comparison [47642894647](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47642894647): 60m01s wall, 266.05 runner-minutes.

From exact run log start timestamps (2026-12-06 UTC):
- First Ubuntu+Windows jobs entered at **11:49:21 UTC**.
- macOS JDK 8 Standard started **12:03:16 UTC** (~14m later).
- macOS JDK 11 Standard started **12:16:47 UTC** (~27m later).
- macOS JDK 21 Standard started **12:19:32 UTC** (~30m later).
- macOS JDK 21 Acceptance started **12:20:03 UTC** (~31m later), and finished around **12:36:06 UTC**.
- macOS JDK 21 Standard Reactor ran **968.31s**; Acceptance had **235.22s** build + **699.61s** tests.

These start times show Unix-side serialization, directly consistent with the `max-parallel: 4` cap. Increasing the cap may remove artificial backlog, but actual runner allocation and rate limits are external and must be measured.

## Verification

- Initial cost-gated run [47715311171](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47715311171): Contract failure in **new test code** due to doubled backslashes in an expected newline, so Maven matrix correctly skipped.
- Fixed test-only escaping bug; subsequent run [47715391850](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47715391850): CI infrastructure **PASS** and Full 18-lane matrix started. Early inspection confirmed **both macOS JDK21 lanes were scheduled in the first batch**. Final benchmark outcome and runner-minutes must be collected from the completed run.

## Promotion gate

Require: all 18 lanes PASS; coverage PASS; CI result PASS; unchanged 1900-case inventory per OS/JDK versus successful baseline; and capture wall time, sum of job durations, and **platform-weighted** cost impact where billing rates are known.

Do not treat wall-time improvement as monetary savings. Higher macOS concurrency can change resource contention, queue length, and available runner supply. Do not promote to master if the reliability or cost regression outweighs the measured latency gain.

No production Java changes, no upstream PR.
