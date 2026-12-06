# Final CI Performance Benchmark — Artifact QC (2026-12-07)

## Scope and immutable run references

- Baseline: [Run 47642894647](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47642894647), SHA `6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602`, success.
- Candidate: [Run 47645825741](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47645825741), SHA `730945451ddc02ae84020205082b359587c2df61`, success.
- Superseded Candidate: [Run 47642897281](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/47642897281), failed due to missing local SNAPSHOT dependencies in independently scheduled acceptance runners; excluded from performance comparison.
- All 9 OS/JDK pairs: Ubuntu, Windows, macOS × JDK 8, 11, 21.
- This report was written on a separate Research branch to preserve the benchmarked Candidate SHA.

## Artifact and test audit

- Candidate 18 test lane artifacts retrieved and inspected: 9 Standard + 9 Acceptance.
- Every Standard `result.json`: PASS, 940 passed, 0 failed, 0 errors, 0 skipped.
- Every Acceptance `result.json`: PASS, 960 passed, 0 failed, 0 errors, 0 skipped.
- Each OS/JDK pair: 1,900 passing tests. Total across matrix: 17,100.
- The 18 Maven lane logs and JSON stage manifests report successful stages; final Coverage and CI result jobs passed.
- Baseline produced no test artifact. Independently inspected original nine native job logs: each contains module-level test summaries 170 + 3 + 1,727 = 1,900, with BUILD SUCCESS. This validates per-environment totals, **not exact test identities**.
- Coverage input artifacts: Standard/Acceptance identity JSON identical (source SHA, Corretto JDK21 identity, and 186 Core class SHA-256 entries); both jacoco.exec files nonempty. The combined report exists and contains Core and Base JaCoCo XML. Coverage assembly job passed.
- Core report totals: BRANCH covered 1,792 / missed 591; LINE covered 5,185 / missed 1,410. Base report: BRANCH covered 724 / missed 331; LINE covered 1,831 / missed 954.
- **Limit**: baseline did not retain matching XML/exec/class artifacts in this benchmark. Therefore cross-run exact Bytecode and Coverage counter equality are not proven by this paired run. Candidate's own Standard/Acceptance class identity is proven.
- **Limit**: compared to Baseline, Candidate also changes four Java test source files. Although both have 1,900 passing cases per environment, the exact test logic/inventory is not guaranteed identical. Separate equivalence validation evidence should be used for stricter release sign-off.

## End-to-end performance

| Metric | Original | Candidate | Delta |
| --- | ---: | ---: | ---: |
| Workflow wall clock, run start to end | 60:01 | 47:31 | -12:30 (-20.8%) |
| Sum of Job execution seconds | 15,963 (266.05 min) | 16,384 (273.07 min) | +421 sec (+2.64%) |
| Completed jobs | 9 | 21 | +12 |
| Success | 9/9 | 21/21 | Both pass |

Runner execution seconds exclude queued gaps. The numbers are one paired run, not a repeat-run distribution, and separate run start times can change hosted runner contention.

## Estimated pricing and value

Using the GitHub-hosted **standard** runner list rates as of 2026-12-07, rounding every job's duration *up* to a whole minute:
- Linux `$0.006/min`, Windows `$0.010/min`, macOS `$0.062/min`.
- Baseline: Linux 85 rounded min ($0.510), Windows 91 ($0.910), macOS 95 ($5.890), **$7.310** equivalent list-price usage.
- Candidate: Linux 89 ($0.534), Windows 94 ($0.940), macOS 101 ($6.262), **$7.736**.
- Difference: **+$0.426 per full run (+5.83%)** for **12m30s less wall-clock time (-20.8%)**.
- Pricing reference: https://docs.github.com/en/billing/reference/actions-runner-pricing
- Repository is **public**: regular GitHub-hosted standard runner execution is free for public repositories under GitHub's published policy, so these are cost-equivalent estimates, **not an actual invoice**.

## Decision / guardrails

**Retain Candidate as the Research performance candidate**, because it reduced end-to-end wait substantially while completing the 9 × 1,900 test counts and passing final coverage assembly. The modest increase in job-runtime/list-price-equivalent is justified for interactive developer CI; this is a tradeoff, not an across-the-board efficiency win.

Do **not** assert (1) exact baseline-to-candidate test identities, (2) exact baseline-to-candidate coverage equality, (3) bytecode equality across these two final benchmark runs, or (4) stable statistical 20.8% improvement on the basis of one pair. Preserve original failure run and upstream unchanged. Production/Staging promotion still requires its own SOP gates.
