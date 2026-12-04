# Execution efficiency research — 2026-12-04

## Contract

Preserve the existing policy/execution separation and the ability to select Standard and Acceptance independently. The eventual settings-driven selector (platform, JDK, module/dependents, function, risk, and deterministic sampling) is out of scope. No test selection or timeout reduction in this experiment. Full validation stays available; unknown future policy must default to full. No upstream or staging modifications.

## Control and experiment

* Unmodified upstream source: 6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602.
* Original upstream matched-capacity control: run [47295625804](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47295625804).
* Existing split matched-capacity control: run [47311934677](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47311934677), commit 29729911011992b49d26fac75651a509203f5d7e.
* Unix max-parallel 4; Windows max-parallel 3; same nine OS/JDK pairs; both lanes required; original 17,100 named test executions expected.

First experiment: use Maven -pl quickfixj-orchestration,quickfixj-core -am install -DskipTests for Acceptance preparation, keeping the actual Acceptance invocation unchanged. Core consumes generated orchestration resources through paths, so include that module explicitly rather than assuming Maven's dependency closure discovers it. Standard still builds the full reactor. This removes redundant downstream build work, not all duplicate compilation. A missing generated resource or inventory discrepancy invalidates the candidate; do not bypass the failure.

## Evidence and next steps

Existing logs: Ubuntu JDK 8 Acceptance preparation 75.19 s, tests 682.01 s; macOS JDK 21 preparation 253.41 s, tests 697.57 s (split matched-capacity control). Original Ubuntu JDK 8 suites: AcceptanceTestSuite 671.3 s, SSLCertificateTest 479.9 s, SessionDisconnectConcurrentlyTest 202.5 s. These three account for about 80.6% of Maven time. Do not weaken test assertions, negative checks, repetition counts, or timing contracts to reduce runtime.

Qualification: compare named test inventories (including outcomes and multiplicities) per pair, coverage/class identity, build stage durations, runner minutes and elapsed wall clock, with isolated repeated A/B runs. Coverage variability must be disclosed rather than treated as strict equality. Test-class timings are diagnostic only. Future experiments: independently measure shared build within one compatible execution environment versus artifact transfer, and scheduling under identical capacity. Keep lane selection independent of grouping or reuse. Keep research-only changes separate from staging. No claim of speedup until measured.

