# CI architecture research — 2026-12-04

Base: `6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602` (upstream master).
Research only. Do not change required upstream checks or publish a PR without review.

## Evidence
- [PR #1396 Java 21 Ubuntu](https://github.com/quickfix-j/quickfixj/actions/runs/47066944829/job/144116291725): Maven 27m13s, core 25m31s; AcceptanceTestSuite 960 cases/651.7s, SSLCertificateTest 48/479.6s, SessionDisconnectConcurrentlyTest 2/202.5s. Maven cache hit.
- [macOS Java 21](https://github.com/quickfix-j/quickfixj/actions/runs/47066944829/job/144116292069): last reported running DataDictionaryTest; cancelled near six hours later. Cause not established.
- [successful Dependabot matrix](https://github.com/quickfix-j/quickfixj/actions/runs/47029846946): 124m02s wall clock, substantial scheduling delay.
- `quickfixj-core/pom.xml` already defines `-DskipAT=true`; normal acceptance test runs all seven configuration families, each in both threading modes. Slow-test filter exists but CI explicitly sets atest.skipslow=false. Do not weaken assertions or change default test behavior.
- AGENTS.md recommends module-local testing first, broader reactor validation for shared/build changes.
- Overlap: #1112 generated-code rebuilding; #1279 build profiles; historical #1215 SSL test improvements. No claim of exhaustive overlap review.

## Candidate tracks
1. Tier 1 fast signal: compare full reactor versus existing skipAT profile at same source/JDK/OS. Quantify actual executed/skipped test inventory; skipped acceptance is NOT full validation.
2. Tier 2 full native matrix: keep full suite and required pre-merge checks initially. Consider selective scheduling only after dependency/impact mapping and maintainer agreement. Unknown/shared/build/protocol changes default to full. LOC alone is not an indicator of risk.
3. Build reuse: distinguish dependency cache, generated outputs and current-commit project jars. Never test stale changed code; use exact input keys (source, generator, POM, profile, JDK, OS where relevant). Benchmark skip-tests reactor separately before investing in artifacts.
4. Containers: Linux reproducible build environment only, not equivalent to native macOS/Windows. Preserve Surefire XML, logs and exit status. Compare setup time against already warm Maven cache.
5. Timeout diagnostics: investigate stalled test separately. Bound jobs based on observed distributions and retain diagnostics; do not shorten correctness waits arbitrarily.
6. Test partitioning: review native test dependencies/global state and evaluate isolated processes; no blind parallelization of shared JVM state.

## First experiment
Same base, Ubuntu/JDK21, full reactor vs existing skipAT vs compile/package without tests. Record wall times, reactor summary, JUnit totals, reports. Preserve same Maven profile/flags; no upstream code changes. Single run exploratory only; repeat before claiming speedup. No change to official CI acceptance criteria.
