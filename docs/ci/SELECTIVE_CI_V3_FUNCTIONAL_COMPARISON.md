# V3 Functional-change comparison (2026-12-07)

## Controlled functional regression

**Production defect under test:** `quickfixj-core/src/main/java/quickfix/ListenerSupport.java` invokes `args.length` on the invocation handler's `toString()` path, but JDK dynamic proxy calls for zero-parameter methods can carry `args == null`. This produces `NullPointerException`. Research-only fix: `args == null || args.length == 0`.

**Regression test:** `ListenerSupportTest.testMulticasterToStringWithoutArguments` was added in commit `75ec5d216b3297a727ad94f5200744e442636c01`. Production fix was committed separately as `00065e7576131d176d505f1e16169927bb763957` to permit a source-only impact selection using `comparison_base` at the test-only commit. The behavior-changing test and fix remain on the **research branch only**, not upstream or master.

## Exact same SHA comparison

| Mode | Run | Source SHA | Observation |
| --- | --- | --- | --- |
| Selective / split | [47710730211](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47710730211) | `00065e7` | **PASS**: three Core test classes, 87 tests, failures 0; full OS/JDK matrix skipped; end-to-end 2m50s |
| Full / native | [47710733112](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47710733112) | `00065e7` | **Launched; final outcome pending at report creation** |

The 87 selected tests break down into `ListenerSupportTest` (2, including new regression), `SessionStateTest` (4), and `SessionTest` (81). The selector's classification is `core-event-listeners`; Maven reverse dependency closure and the explicit versioned test mapping are recorded in the JSON decision artifact. Contract and final result jobs passed for the Selective workflow.

## Reliability boundary

This comparison establishes that a **real production behavior fix**, as opposed to a comment-only edit, can select a nonempty subset of Core tests and pass. It does not yet establish that all excluded tests are safe to skip. Even a same-commit Full PASS only establishes that no disagreement was observed for this particular change; counterexamples and shared-state dynamics remain possible.

Do not promote this mapping as universally safe without repeated actual impact-change comparisons and manual review of indirect consumers. A baseline without the regression test has not been run to show independent RED evidence; the NPE follows from inspected source and proxy argument semantics, whereas current GREEN is directly observed.

## Next classification candidates (not active)

- `CompositeLog` — `CompositeLogTest` directly exercises delegation, but `LogUtilTest`, `SessionTest`, and other logging consumers need an independent dependency review before selection may be narrowed.
- `ScreenLog` — `ScreenLogTest` covers factory and heartbeat formatting; `LogUtilTest` uses ScreenLog, plus timestamp/converter and Session interactions. Remains Full.
- `Session`, MINA networking, SSL, FIX codec/dictionary generation — high-coupling Full by default.

No additional mapping is activated solely on test-name similarity.
