# CI architecture evaluation

Goal: a reviewable reference implementation in our research/staging branches, not a large upstream PR. Invite maintainers after validation and explicit review of the proposed discussion.

## What makes a good CI for QuickFIX/J?
- Fast time to first useful failure, not merely a fast green check.
- Preserve protocol behavior, compatibility, native platform checks and release confidence.
- Reuse only demonstrably current build outputs; do not hide changed inputs or missing tests.
- Minimize total runner time and queue pressure, including artifact upload/download and rebuild cost.
- Keep diagnostics, straightforward local reproduction, and maintainability. Unknown impact must fall back to full validation.
- Compare architecture as a whole; do not optimize a metric at the expense of another.

## Competing designs
A. Existing native 3x3 full reactor: reference, simple and broad, but repeats all work and exposes long tail.
B. Build-once with isolated contract and standard shards: compare exact named case inventories and outcomes, merged coverage, build/transfer overhead, peak runner concurrency and full completion latency. Native validation is still required for each platform/JDK.
C. Change-aware layered feedback: targeted tests plus representative contract set, impacted integration, full pre-merge validation initially; measure historical regression detection before suggesting a change to required checks or moving tests to a scheduled run.
D. Containerized or incrementally reused builds: benchmark only if setup/compilation is a meaningful cost. Linux container cannot replace other native platforms. For incremental generation, consider #1022 and real generator input/output dependencies; do not inherit stale code from #1112.

## Verified checkpoint
Source SHA 6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602; Ubuntu/JDK21, same existing minimal-fix-latest/skipBundlePlugin profiles.
- Historical reference: upstream PR #1396 Maven 27m13s.
- Run 47228693374: build-only job PASS, Maven 1m29s; skip-acceptance PASS, Maven 16m59s, 940 cases (767 Core), no failures/errors/skips. Fresh full reference running at checkpoint.
- Run 47230062500: build job PASS 104s wall; artifact archive 287,599,332 bytes; focused job PASS 23s wall, Maven 3.226s, 27 cases. Focused case identity/outcome subset checked against native skip-acceptance Core inventory: zero unexpected, 740 omitted by design.
- Acceptance shard PASS, Maven 11m07s, 960 cases, no failures/errors/skips; job wall 684s. Standard-core shard running at checkpoint.
- compare_inventory.py self-test passed all seven checks. Strict comparison of full Core inventory to standard-core plus acceptance excludes focused job (overlaps by design). Non-Core tests are not covered by this pilot; do not call the result full reactor equivalence.
- JaCoCo reports retained; branch-level union requires merging execution data against identical classes, not adding XML counters. Still unverified.
- One-run data is exploratory. Repeat under comparable conditions and measure tail latency and total runner cost. No claim of full native matrix equivalence or safe test omission yet.

## Staging gate
1. Reconcile exact cases, outcomes and coverage for completed full/partitioned runs. Verify no missing, extra or silently skipped tests.
2. Test representative changed-source commits and historical ordinary regression fixes, and confirm changed inputs invalidate reusable artifacts. Ensure a mandatory full fallback for unknown changes.
3. Compare time to first signal, full completion, runner minutes, transfer size, repeatability, and failure diagnostics with reference.
4. Validate on native OS/JDK combinations; no reduction of required checks without maintainer agreement.
5. Consolidate into a single reviewable staging branch with architecture diagram, reproducible commands, data and tradeoffs; discuss before any upstream proposal.
