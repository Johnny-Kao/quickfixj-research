# Selective CI V3 — mapping reliability audit (2026-12-08)

## Scope

Read-only audit and fresh policy tests against branch `research/selective-ci-v3-batch-20261207`. The source was cloned into a temporary isolated audit directory; no source/policy modification, upstream PR, or full paid CI run was initiated.

## Evidence

- Existing Python resolver suite: **16/16 PASS** (`python3 .github/scripts/test_selective_ci.py -v`).
- Six fresh runtime decision checks: **6/6 PASS** for unknown Core source -> full; mixed Core source + tests -> full; two Core production sources -> full; POM -> full; Base test-only -> base-tests; mapped ListenerSupport source -> core-tests.
- Same-SHA prior paired comparison, commit `00065e7576131d176d505f1e16169927bb763957`:
  - Selective [47710730211](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47710730211): PASS, 87 selected Core tests, 2m50s.
  - Full [47710733112](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47710733112): PASS, 9 OS/JDK environments, 52m35s.
  - Both succeeded on this specific fix; this **does not** demonstrate the absence of false negatives.

## Specific mapping completeness finding

The versioned policy maps `quickfixj-core/src/main/java/quickfix/ListenerSupport.java` to:
`ListenerSupportTest`, `SessionStateTest`, and `SessionTest`.

A static search of Java tests for direct `ListenerSupport` references and `addStateListener(` call sites additionally found:
- `quickfixj-core/src/test/java/quickfix/SessionResetTest.java`
- `quickfixj-core/src/test/java/quickfix/SessionDisconnectConcurrentlyTest.java`
- `quickfixj-core/src/test/java/quickfix/SocketInitiatorTest.java`

All three exercise registration or integration through a state-listener API. This is **evidence of an incomplete candidate inventory**, not proof that a change in ListenerSupport would make one of these tests fail. A name/reference scan is not a transitive-call-graph or coverage proof.

## Consequences and next gate

1. Keep the V3 mapping research-only. Do not claim that the selected three tests are complete or equivalent to Full CI.
2. Trace the three omitted consumers; either include them in the mapping with actual executed test reports, or prove by targeted mutation/coverage why they are not needed. Prefer a conservative Full fallback while this gate remains unresolved.
3. Design a behavior-changing mutation that exercises listener registration/dispatch in an omitted test but not a selected test. A **Selective PASS / Full FAIL** same-SHA pairing, if found, establishes a false negative and requires repairing the mapping.
4. Repeat paired same-SHA test executions for representative changes and OS/JDK-sensitive behavior before enabling the policy by default.
5. The recently measured **32m23s Full CI** used a separate scheduling research branch with Unix `max-parallel=12`. **V3's Full fallback still has Unix `max-parallel=4`**, so do not advertise a guaranteed 46% faster worst case for V3. Combine and revalidate separately. The 46% figure is one measured original-vs-scheduling comparison, not a guaranteed lower bound.
6. Runner-minutes do not equal billed costs; no multi-run confidence interval or complete risk coverage has yet been established.

**Result:** classification contract PASS; test-mapping reliability NOT YET QUALIFIED. No CI behavior was changed by this audit.
