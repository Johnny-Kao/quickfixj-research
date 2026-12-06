# Selective CI V2 — impact-based research prototype

This branch is an experimental, deterministic **execution-selecting CI**. No AI inference.

## Decision order

1. Missing/empty Git diff or failed dependency graph -> **full**.
2. Only allowlisted docs -> **docs-only** (CI contracts; no Maven).
3. Only `quickfixj-base/src/test/**` -> **base-tests** (Ubuntu JDK21 base module tests; prerequisite Orchestra resource generation).
4. Changes consisting only of Java production source under a **single isolated Maven module** -> compute reverse dependencies from current Maven POMs. Currently only `quickfixj-dictgenerator` can qualify. If affected modules include `quickfixj-base` or `quickfixj-core`, return **full**. Otherwise -> **module** (Ubuntu JDK21 selected module `package` and assert compiled Java class outputs).
5. Everything else including Core, Base production, messages, mixed source, POM, CI and build scripts -> **full** (existing 9 OS/JDK / 2-lane suite, with coverage).

The resolver emits `changed_modules`, `impacted_modules`, `selected_module`, decision reasons, source SHA and policy version. The Java CI workflow consumes the plan to run only the required jobs and treats unexpected/skipped required checks as failure.

## Verification

- [Docs-only active selection PASS](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47697830936): full Java matrix skipped and CI result succeeded.
- [Production Java impact selection PASS](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47699948693): `quickfixj-dictgenerator/Generator.java` comment-only smoke change; reverse Maven dependency closure computed; single module compiled and packaged, full matrix skipped, required result succeeded. The smoke comment was subsequently reverted.
- [Base-test-only selection PASS](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47700086521): exactly 170 Base tests passed, zero failed/errors/skipped; full 9-environment matrix was skipped. Temporary smoke comment was subsequently reverted.
- Existing 9-environment full baseline: [Run 47645825741](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47645825741).

## Limits / Next gates

- This V2 does **not** implement class-level call graphs or select individual Java tests based on production changes. Only one isolated production module is opted into impact-based reduction, and it does not currently contain Java unit tests. Its selected validation is compile/package, not a test suite.
- The base-tests mode is verified on Ubuntu JDK21, but not on the complete OS/JDK matrix. The selected scope is explicitly narrower and should not be treated as full test equivalence.
- To expand to modules with tests, map real test coverage/dependencies, compare against Full on multiple representative code changes, and preserve a hard fallback for shared modules.
- Research branch only; `master` and upstream remain untouched. Do not promote before independent tests of each enabled mode and review of its safety boundary.
