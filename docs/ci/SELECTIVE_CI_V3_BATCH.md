# Selective CI V3 — Classification Tree and Core Test Mapping

## Goal and boundary

A single research batch to demonstrate that a **production Java Core change** can result in a nonempty, explicit Java test selection rather than merely switching CI modules or skipping documentation tests. The existing split Full CI remains the fallback. No AI and no service/database required.

## Classifier

The version-controlled classification tree and reviewed test mapping live at `docs/ci/impact-policy-v3.json`. Resolver reads the current Maven POM reactor (including nested modules) and computes reverse dependency closure for every qualifying production source change.

| Category | Detection | Actual selection |
| --- | --- | --- |
| docs | Narrow docs allowlist | contract checks |
| unit-test-only | only Base test sources | Base tests on Ubuntu JDK21 |
| core-event-listeners | exactly one reviewed Core Java source: `quickfix/ListenerSupport.java` | three mapped Core test classes |
| isolated-module | production Java in dictgenerator only, with no Core/Base reverse impact | dictgenerator Maven package |
| shared-core / high risk | Session, networking, SSL, protocol, other Core/Base production | full nine-platform/JDK split CI |
| build, generation, mixed, unknown | modified POM, CI, unmapped sources, missing diff/graph | full nine-platform/JDK split CI |

For the Core mapping, `ListenerSupportTest` is direct; `SessionStateTest` and `SessionTest` are conservative adjacent tests. These are a **reviewed hypothesis**, not a proof of transitive Java/reflective call-graph completeness.

## Execution contract

The Resolver emits policy version, classification category, changed modules, impacted module closure, specific test class names, and decision reason. Maven builds the reactor with tests disabled, then uses `-Dtest=` on `quickfixj-core`; reports must exist for **every** selected test class with >0 executed and no failures/errors. The CI result gate fails on incomplete or unexpected job states. Unknown or nonmapped changes always run Full.

The repository's full baseline is [47645825741](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47645825741), 9 × 1,900 tests PASS. The earlier proof-of-infrastructure runs are [dictgenerator 47699948693](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47699948693) and [Base tests 47700086521](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47700086521). The V3 Core path passed a controlled GitHub run: [47702125145](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47702125145). At commit `0db6d16`, a comment-only production change to `ListenerSupport.java` was resolved to `core-tests`. **16/16 Python contract tests PASS; 86/86 Java tests PASS** in `ListenerSupportTest` (1), `SessionStateTest` (4), and `SessionTest` (81). The complete nine-platform split matrix was skipped, and the final CI result passed. Workflow wall-clock: 2m55s. The temporary Java comment was reverted in commit `cafa3aa` after verification.

**Important:** this proves execution wiring and nonempty test selection for a harmless source change; it does **not** prove no false negatives for behavior-changing production edits. No paired Full result for that exact smoke commit was collected; a 47-minute baseline comparison would be misleading because inputs differ.

For batch verification only, `workflow_dispatch` accepts `comparison_base` **only on the V3 research branch**, so a historical commit pair containing exactly one Core source file can be tested without repeatedly running all candidate framework commits. Outside that research branch the input cannot override the baseline.

## Promotion and false-negative risk

V3 is **Research**, not production-validated CI: absence of a failure in selected tests does not prove tests omitted from the full matrix would pass. Production enablement requires paired Full-vs-Targeted validation on representative actual code changes, coverage/mapping review, evidence of run-time savings, and any applicable repository SOP. No changes to master/upstream in this batch.
