# Maintaining Java CI

The workflow separates policy from execution. The normal PR/push policy runs Standard and Acceptance independently on every supported OS/JDK. Both are required. Maven remains responsible for test discovery and code generation; there is no change-aware skipping.

```mermaid
flowchart TD
    T[PR / production push / manual dispatch] --> P[maven.yml: policy and matrix]
    P --> E[maven-execute.yml: native runner and setup]
    E --> S[ci.py: Standard or Acceptance or Full]
    S --> J[Surefire reports and Maven logs]
    S --> C[Ubuntu Java 21 coverage inputs]
    C --> M[Merge matching Core bytecode coverage]
    J --> R[Required CI result]
    M --> R
```

| Change | Where to edit |
| --- | --- |
| Add a JDK or OS | The matrix in `.github/workflows/maven.yml`; platform-specific setup only in the reusable executor if needed. |
| Add a normal unit test | Add the Maven-discovered Java test. No CI change. |
| Add an acceptance scenario | Extend the existing AcceptanceTestSuite/definitions. No CI change for scenarios discovered by that suite. |
| Add another test lane | Add its native Maven stages in `ci.py` and select it in policy. Decide whether it overlaps existing coverage and whether it contributes to required checks. |
| Change PR/push/manual policy | `maven.yml`. Do not change Maven commands to change scheduling. |
| Change common Maven arguments | `COMMON` in `.github/scripts/ci.py`. |
| Change platform setup or timeout | Reusable workflow (setup), caller (timeout). |
| Change diagnostics | `report_results`, `classify`, and `summarize` in `ci.py`; update their unit tests. |

## Failures and local reproduction

Each lane reports the Maven stage, exit code, time, test counts and failed test names; the uploaded artifact contains the Maven log, original Surefire XML and result JSON. `MAVEN_FAILED` is intentionally generic when there is insufficient evidence to classify a reactor failure as a compilation failure. Missing test evidence is an error. A cancellation or setup failure is not a successful test.

From a clean checkout with the appropriate JDK and Python 3.12:

```sh
python .github/scripts/ci.py run standard ci-results
python .github/scripts/ci.py run acceptance ci-results
python .github/scripts/test_ci.py
```

Run each lane in a fresh checkout. Do not restore generated sources or target directories between builds. The adapter prints the exact Maven command and its native exit status. No third-party Python packages are required.

## Policy, rollback and coverage

Select `validation=full` in the manual Java CI dispatch to use the original Maven full-reactor path on every matrix entry. For permanent rollback revert the workflow changes, restoring the original check names. Before adoption, maintainers must migrate branch-protection checks deliberately to the new stable **CI result** check. The original release/nightly workflow is unchanged.

The Ubuntu Java 21 coverage job retains all native non-Core reports and merges Core execution data only after verifying source commit, JDK and class hashes. It reports errors instead of silently accepting mismatched bytecode. Codecov upload remains restricted to the upstream repository; it is not exercised by this research branch.

## Evidence and limitations

The isolated lanes were validated in research runs 47258505135 and 47265600300. Research-only inventory comparisons and benchmarks are not permanent CI dependencies. Exact case-inventory parity was shown for eight complete OS/JDK combinations against the respective original Java 21 reference; the remaining macOS Java 11 acceptance rerun and the new reference implementation still require final verification.

Two unchanged native baselines showed varying coverage on ten source lines. The split run did not fall below both observed baseline counters, but strict no-loss equality did not pass. This is not proof of exact coverage equivalence. Do not disable coverage checks or reduce required tests based on that result.

A separate incremental-build defect is tracked in research; this implementation does not use incremental target caching. The speedup of approximately 42% was measured for Ubuntu Java 21 command critical path only; actual matrix completion depends on runner availability.
