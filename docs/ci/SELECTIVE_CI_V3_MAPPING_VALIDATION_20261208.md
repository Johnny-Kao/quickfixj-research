# Selective CI V3 — Mapping validation (2026-12-08)

Branch: `research/selective-ci-v3-mapping-validation-20261208`.

## Changes
- Expand `ListenerSupport.java` mapping from 3 to 6 classes: `ListenerSupportTest`, `SessionDisconnectConcurrentlyTest`, `SessionResetTest`, `SessionStateTest`, `SessionTest`, and `SocketInitiatorTest`.
- Keep a strict Workflow assertion for the selected class list.
- Add a Python policy contract that enumerates test sources with direct `ListenerSupport` or `addStateListener(` references and fails if any are missing from the mapping. This inventory is a limited static safety check, **not** transitive dependency proof.
- Restrict explicit comparison-base input to the research validation branch and the earlier V3 research branch.
- Keep master/upstream unchanged.

## Validation evidence
- 17/17 Python policy tests PASS, both locally and within the GitHub workflow.
- Deliberate in-memory policy mutation removing `SocketInitiatorTest` causes the mapping-completeness test to fail as expected; no mutation was committed.
- [Selective CI run 48000620931](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48000620931): **success**; exactly **100 mapped Java tests in 6 classes**, 0 failures, no Full matrix run.
- [Paired Full CI run 48000624824](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48000624824): launched for the **same source SHA** `d4e5b56050ccbf8f6ae4914c446b9dde03b8993f` (status in progress at documentation time); nine OS/JDK full lanes and coverage required.
- Both runs compared against baseline `653d530f9f9d1260b94323df3682fdee5bb1f344`, with a deliberately comment-only source difference to exercise the selector.
- The first attempt [48000451821](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/48000451821) failed before Maven due to an introduced Bash conditional syntax error; corrected and re-run. It was **not** a Java or policy-selection regression.

## Interpretation and remaining gates
- Demonstrates correct execution of expanded mapping and that obvious direct listener consumers no longer get omitted by policy.
- Does **not** prove no functional false negatives; comment-only changes cannot challenge behavioral mapping adequacy.
- Further reliability evidence should use behavior-changing mutations and same-SHA targeted vs Full comparison.
- This branch has not merged the separate optimized Full-CI scheduling experiment (Unix max-parallel 12). The observed 46% Full-CI wall-time reduction is from a separate one-run experiment, not a guaranteed Selective fallback floor.
- No promotion to master or upstream.
