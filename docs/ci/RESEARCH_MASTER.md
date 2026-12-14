# Maintaining Java CI — research master (historical all-platform split)

This guide describes the existing research-master implementation, not the proposed upstream Linux-only split. For the final candidate's configuration, validation and rollback instructions, see [current CI architecture guide](README.md) and [submission evidence](SNN_SUBMISSION.md). The historical research implementation is retained unchanged.

## Everyday use

Pull requests and pushes to master or 2.3.x start Java CI automatically. The existing OS/JDK matrix is retained. Each combination runs Standard (native reactor with `-DskipAT=true`) and Acceptance (one build without tests, followed by the native Core acceptance suite). Both lanes are required. There is no change-based test skipping.

Review **CI result** first. If it fails, expand the failed matrix job and its Summary. The Summary lists the Maven stages, exit codes, duration, test counts and failed test names. Download the `tests-<os>-<jdk>-<lane>` artifact for Maven logs, original Surefire reports and result JSON. Use GitHub's re-run failed jobs option to retry a failed job. The workflow does not reuse built target directories between jobs.

## Common changes

| Task | Location |
| --- | --- |
| Add an OS or JDK | Matrix in `.github/workflows/maven.yml`; only add executor setup if the platform requires it. |
| Add a normal test or an acceptance scenario discovered by the existing suite | Java tests / acceptance definitions; no CI changes. |
| Add a new test lane | Define its native Maven commands in `.github/scripts/ci.py` and select it in the workflow policy. Decide whether it contributes to coverage. |
| Change triggers, required lanes or concurrency | `.github/workflows/maven.yml`. |
| Change shared Maven arguments | `COMMON` in `.github/scripts/ci.py`. |
| Change runner setup | `.github/workflows/maven-execute.yml`. |
| Change timeout | Caller input in `maven.yml`. |
| Change diagnostics | `ci.py` and `test_ci.py`. |

The default policy requires both lanes on every matrix entry. Adding an OS or JDK does not require copying a job. Keep Ubuntu Java 21 in the matrix for coverage, or explicitly change the coverage collection anchor.

## Diagnosing failures

| Status | Meaning |
| --- | --- |
| PASS | Maven succeeded and nonempty passing test evidence exists. |
| TEST_FAILED | Surefire reports a failed test or error. |
| BUILD_FAILED | The acceptance lane's preparatory build failed. |
| MAVEN_FAILED | Native Maven returned an error; inspect its log for details. |
| SETUP_OR_START_FAILED | Maven could not start or no stage completed. |
| EVIDENCE_FAILED | Execution evidence is incomplete or contradictory. |
| CANCELLED | Execution was cancelled, if the runner could emit its summary. |

A runner that never starts, is terminated, or times out might not produce a Summary. GitHub's native job state remains authoritative. A failed, cancelled or skipped required job cannot satisfy the final result.

To reproduce locally, use a clean checkout with the appropriate JDK and Python 3.12:

```sh
python .github/scripts/ci.py run standard ci-results
python .github/scripts/ci.py summary standard ci-results success
python .github/scripts/test_ci.py
```

Use the reported Maven exit status when invoking summary (use `failure` for a failed Maven invocation). To reproduce Acceptance, use a separate fresh checkout and replace `standard` with `acceptance`. The adapter prints the exact native command. Do not reuse generated sources or target directories across separate builds. Python uses only its standard library.

## Coverage and rollback

The Ubuntu Java 21 standard lane retains native non-Core coverage XML; Core execution data from both lanes is merged by JaCoCo, using the version in the parent POM. Source commit, JDK and Core class hashes must match. Coverage input artifacts have explicit download destinations. Codecov upload remains restricted to the upstream repository.

To run the original full-reactor test command, open Actions → Java CI → Run workflow → select `validation=full`. This restores the original Maven testing path for all nine combinations while retaining the CI diagnostics and coverage checks. To permanently revert the workflow, revert the CI change itself. Existing release/nightly workflows are unchanged.

Before rollout, check existing branch protection and migrate required check names deliberately to **CI result**. The split design uses more runner minutes and more concurrent jobs; evaluate actual end-to-end time under the upstream repository's runner quota. A 45-minute native-job timeout is explicit and can be adjusted in the caller. No selective test skipping, production Java changes or incremental build caching are introduced.

## Changing CI safely

Run `python .github/scripts/test_ci.py` and actionlint on the two CI workflows. Validate both split and full modes after changing execution or coverage handling. Research-only benchmark and comparison scripts are not required for daily operation.
