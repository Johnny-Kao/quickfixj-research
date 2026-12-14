# Proposed Full CI improvement — submission notes

Status: staging candidate, validation evidence reviewed; no upstream PR, merge or rollout. Clean timing for the final revision is unavailable. Do not interpret research-master CI as the proposed upstream implementation.

## Candidate

- Upstream base: `d3c4fb41d824aa5d075737d71a00a76cac8560a0` (master, verified 2026-12-15 JST).
- [Final candidate](https://github.com/Johnny-Kao/quickfixj/tree/staging/full-ci-snn-maintainability) at `0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78`.
- Two commits: CI execution and scheduling (`ec19a0539c59f3a7016cc7dfb29fedf499c77695`), CI infrastructure tests (`0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78`).
- [Exact diff](https://github.com/Johnny-Kao/quickfixj/compare/d3c4fb41d824aa5d075737d71a00a76cac8560a0...0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78): four CI files, +614/-44. No Java production source, existing Java tests, POMs, or research-only scripts changed.

## What changes

| Platform | JDKs | Required execution |
| --- | --- | --- |
| Ubuntu | 8, 11, 21 | Standard reactor and independent Acceptance suite |
| macOS | 8, 11, 21 | Native full reactor |
| Windows | 8, 11, 21 | Native full reactor |

The default policy has 12 Maven jobs for nine OS/JDK pairs. Unix max-parallel increases from 4 to 12; Windows stays at 3. No change-based test skipping or sharing of compiled target directories between runners. Each Acceptance job installs the reactor without tests, then runs the existing Core AcceptanceTestSuite. Each Standard job runs the existing reactor with `-DskipAT=true`. Manual `validation=full` runs native full reactor on all nine pairs (with the new scheduling and diagnostics).

## Evidence and limits

| Check | Result | Run |
| --- | --- | --- |
| Earlier staging normalized native/SNN comparison | 60:48 → 31:52; −47.59% wall; 270.42 → 270.92 runner-min (+0.18%); identical 17,100 test instances per policy | [49177233627](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/49177233627) |
| Exact final candidate full/split equivalence | 30/30 jobs passed on attempt 2; all 9 pairs, 1,900 tests per pair, exact test multiset and outcomes; identical Core bytecode and prior staging Core bytecode; artifact overwrite probe PASS | [49244998698](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/49244998698) |
| Coverage mechanism review | 6/6 isolated checks passed; JDBC table presence, connection and socket exception paths, single/duplicate shutdown. Mechanisms reproduced; historical scheduling not individually established | [49315271581](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/49315271581) |
| Final candidate negative controls | 4/4 paired cases, 8/8 expected assertion failures; audit PASS after retry | [49362372291](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/49362372291) |
| Final candidate clean benchmark | Incomplete: macOS jobs cancelled before runner assignment on both attempts; do not use these timings | [49362208037](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/49362208037), [49384305733](https://github.com/Johnny-Kao/quickfixj-research/actions/runs/49384305733) |

The timing comparison uses the same source and diagnostic adapter with the original native test scheduling (Unix 4/Windows 3) versus Linux-only split (Unix 12/Windows 3); it does not replay the literal original workflow or Codecov upload. One clean earlier-staging sample; runner-minutes are not billing costs. Final-candidate timings from a rerun are invalid for elapsed-time comparison. No claim that the final candidate has independently demonstrated a 48% speedup, or that every defect is detected.

The exact-candidate audit found differences in eight of 9,380 coverage lines, all additional SNN coverage in that observation. Earlier staging had other branch variations, including dispatcher shutdown. Isolated controls demonstrate how these paths vary without changing production code. Source, JDK and Core class hashes were identical for the compared coverage inputs. This is not a claim of identical branch counters across all runs.

Negative cases use existing tests on the exact staging source: Boolean conversion, day formatting, MemoryStore sequence increment, and a deliberately mismatched Acceptance fixture. The experimental modifications were restored; no mutation code or extra Java tests enter the candidate. The red Maven jobs are intentional; the independent audit must be green. Linux JDK21 only.

Fork-native workflow dispatch was unavailable (HTTP 422). Research workflows pin the public candidate SHA and mirror execution/policy with isolated artifact names. Upstream Codecov upload and actual upstream required-check settings are not verified.

## Maintaining the proposed CI

Start with **CI result**. Inspect a failed Maven job's Summary and `tests-<os>-<jdk>-<lane>` artifact for exit codes, stage durations, failed tests and original Surefire XML. Re-run failed jobs if appropriate; artifact overwrite is enabled. A cancelled job or incomplete evidence cannot satisfy the aggregate gate.

| Change | Location |
| --- | --- |
| OS/JDK matrix, triggers, concurrency, coverage anchor | `.github/workflows/maven.yml` (Unix and Windows JDK lists separately) |
| Shared runner setup, 45-minute Maven job timeout | `.github/workflows/maven-execute.yml` |
| Native Maven arguments and lane definitions | `COMMON` and `LANES` in `.github/scripts/ci.py` |
| Diagnostic or coverage validation behavior | `.github/scripts/ci.py` and `.github/scripts/test_ci.py` |
| Normal Java or acceptance test | Existing test directories; no CI mapping needed |

Use a clean checkout with the desired JDK and Python 3.12. The adapter uses only Python's standard library.

```sh
python .github/scripts/test_ci.py
python .github/scripts/ci.py run standard ci-results
python .github/scripts/ci.py summary standard ci-results success
```

Use `failure` for a failed run rather than `success`. Use a fresh checkout for Acceptance or full validation. The adapter prints the exact Maven commands. Do not copy built artifacts across independent test runners.

Coverage is collected on Ubuntu JDK21. Native XML for other modules is retained; Core standard/acceptance JaCoCo execution data is merged only after source, JDK and compiled class identities agree. Codecov upload remains upstream-only. Empty or inconsistent coverage inputs fail the gate.

Use Actions → Java CI → Run workflow → `validation=full` to fall back to full-reactor testing, not to restore historical scheduling. Revert the CI commits for a complete rollback. Before merging, the maintainer must check whether old `Test JDK …` check names are required and migrate them to `CI result` if appropriate. No repository protection settings were changed.

## Submission boundary

Keep only the two candidate commits in the upstream PR. Research artifacts and this guide remain here. Earlier research-master measurements, selective-CI experiments and separate Java regression enhancements are not part of this proposal. Recheck upstream master and overlapping PRs before publication. No upstream PR without authorization.
