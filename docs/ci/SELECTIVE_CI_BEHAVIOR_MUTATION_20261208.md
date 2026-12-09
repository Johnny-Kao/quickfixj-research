# Selective CI V3 — Behavioral Mutation Counterexample (2026-12-08)

## Purpose

Challenge whether the original 3-class `ListenerSupport.java` selective test mapping can miss a regression that is detected by the revised 6-class mapping.

This experiment is strictly on isolated research branches. The injected behavior is **deliberately incorrect**, and these branches must not be promoted or merged to master/upstream.

## Experiment A — reset callback loss (rejected as a false-negative candidate)

The first injected mutation suppressed the `onReset` callback in `ListenerSupport.ListenerInvocationHandler.invoke`.

- Original three-class Selective run: [48002127543](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48002127543) **FAILED**: 13 failures in `SessionTest`.
- Therefore the original mapping already catches this regression. It is not evidence of false negatives.
- A superseded, costly Full run [48002132570](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48002132570) was cancelled after this finding, along with the superseded expanded Selective [48002204127](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48002204127).

## Experiment B — connect callback loss (confirmed selective mapping counterexample)

The production-only mutation suppresses `onConnect` notifications while leaving other callbacks unchanged. This models a behavioral regression in event dispatch rather than a test-specific branch or artificial failure flag.

**Original V3 mapping (3 test classes):**
- Research branch: `research/selective-ci-mutation-onreset-20261208`.
- Fault commit: `430dc832b7d53b918f6412a181f3654735bdf7ad`.
- [Selective workflow #48002606911](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48002606911): **SUCCESS**, 87 tests executed, 0 failures/errors; Full OS/JDK matrix skipped.
- Tests: `ListenerSupportTest`, `SessionStateTest`, `SessionTest`.

**Expanded V3 mapping (6 test classes):**
- Research branch: `research/selective-ci-mutation-expanded-20261208`.
- Fault commit: `04df8dd3a3ca2a5aa91d70cd6f55904f31186e54`.
- [Selective workflow #48002615000](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48002615000): **FAILURE**, 100 tests, 5 failures, 0 errors, all five in `SocketInitiatorTest`. At least one assertion reports callback count expected 1, observed 0; others reflect follow-on state/cleanup effects.
- Added consumers: `SessionResetTest`, `SessionDisconnectConcurrentlyTest`, `SocketInitiatorTest`.

**Same-code caveat:** the two experiment branches have different commit SHAs and slightly different workflow/policy and preexisting comment text. The behavioral mutation itself is equivalent; therefore this is a controlled *mapping comparison*, not a same-SHA paired Full-vs-Selective comparison.

**Native Full run for original fault SHA:** [48002611079](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48002611079). It was triggered against the **same SHA** as the successful original V3 selective run, and was still running at the time this report was written. The paired Full outcome must be checked independently.

## Interpretation

1. The original 3-test mapping has a **demonstrated missed regression relative to the expanded mapped suite**: the exact behavioral defect passes 87 selected tests but fails in a relevant omitted integration test.
2. The expanded 6-test mapping detects this specific defect.
3. This evidence **does not establish complete mapping reliability** for other listener events, transitive dependencies, concurrency, or other OS/JDK environments.
4. Keep an explicit Full fallback for unknown/high-risk changes and do not promote experimental mappings on this one counterexample alone.
5. Full CI's 46% wall-clock improvement remains a separate scheduling-branch measurement; it is not guaranteed for this V3 branch.
