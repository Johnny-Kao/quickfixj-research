# Java CI — architecture and maintenance

This guide describes the proposed Linux-only split CI at [the exact staging revision](https://github.com/Johnny-Kao/quickfixj/tree/0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78). It is not yet upstream. The research repository's own master branch still runs the earlier all-platform split; its [historical guide](RESEARCH_MASTER.md) is separate. Benchmark evidence and submission limitations are in [SNN_SUBMISSION.md](SNN_SUBMISSION.md).

## 1. Design and execution flow

Keep Maven and the existing test suite as the source of truth. Parallelize independent work, not selected files or presumed dependencies. Linux runs Standard and Acceptance on separate runners; macOS and Windows retain their native full-reactor build. Every OS/JDK pair remains required.

```mermaid
flowchart TD
    A[Push / pull request / manual run] --> B[CI infrastructure tests]
    B --> C[Unix matrix]
    B --> D[Windows matrix]
    C --> E[Ubuntu: Standard + Acceptance]
    C --> F[macOS: Full]
    D --> G[Windows: Full]
    E --> H[Coverage]
    F --> H
    G --> H
    H --> I[CI result]
    B --> I
    E --> I
    F --> I
    G --> I
```

The diagram shows the default split policy. Coverage runs after both test matrices succeed; the final result runs even when required jobs fail or are skipped. Only the Ubuntu JDK 21 lanes supply coverage data.

| Platform | Runner | JDK | Default lanes | Maven jobs |
| --- | --- | --- | --- | ---: |
| Linux | ubuntu-latest | 8, 11, 21 | standard, acceptance | 6 |
| macOS | macOS-15 | 8, 11, 21 | full | 3 |
| Windows | windows-latest | 8, 11, 21 | full | 3 |
| Total | | | | 12 |

The infrastructure test, coverage and aggregate result bring the default to 15 jobs. Manual full mode uses nine Maven jobs, plus the same three supporting jobs. Unix concurrency is 12 (nine test jobs in default mode), Windows concurrency is 3. GitHub's actual runner availability may limit concurrency further.

## 2. Responsibilities and configuration

| File | Responsibility |
| --- | --- |
| [maven.yml](https://github.com/Johnny-Kao/quickfixj/blob/0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78/.github/workflows/maven.yml) | Triggers, policy, OS/JDK matrix, concurrency, coverage anchor, final gate |
| [maven-execute.yml](https://github.com/Johnny-Kao/quickfixj/blob/0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78/.github/workflows/maven-execute.yml) | Reusable runner setup, Maven execution, logs, artifacts, job timeout |
| [ci.py](https://github.com/Johnny-Kao/quickfixj/blob/0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78/.github/scripts/ci.py) | Native Maven command adapter, test evidence, coverage identity and assembly |
| [test_ci.py](https://github.com/Johnny-Kao/quickfixj/blob/0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78/.github/scripts/test_ci.py) | Standard-library unit tests for CI contracts |

No new Java dependency, test selector based on changed files, or custom scheduler is introduced. Python 3.12 and its standard library are used for diagnostics and coverage orchestration.

| Setting | Default | Where to change |
| --- | --- | --- |
| Push branches | master, 2.3.x | maven.yml: on.push |
| PR events | opened, reopened, synchronize | maven.yml: on.pull_request |
| Manual policy | split; full available | maven.yml: workflow_dispatch.inputs.validation |
| Superseded PR runs | Cancel; production pushes are not coalesced | maven.yml: concurrency |
| Unix / Windows parallel limit | 12 / 3 | maven.yml: job strategies |
| JDK distribution | Amazon Corretto | maven-execute.yml |
| JDK versions | 8, 11, 21 in both matrix definitions | maven.yml |
| Windows pagefile | 8–16 GB, C: | maven-execute.yml |
| Maven job timeout | 45 minutes | maven-execute.yml: timeout-minutes |
| Surefire timeout | 1,800 seconds | ci.py: COMMON |
| Infrastructure / coverage timeout | 5 / 10 minutes | maven.yml |
| Coverage anchor | Ubuntu, JDK 21 | maven.yml |
| Dependency cache | setup-java Maven cache | maven-execute.yml and coverage job |
| Artifact collision handling | overwrite: true | both workflows |

Job timeouts do not ensure runner allocation. GitHub may cancel jobs before any steps start. Maven dependency cache is not a cache of compiled target directories; each test runner performs its own build.

## 3. Native Maven commands

All lanes use the existing Maven wrapper and shared arguments in `COMMON`. The Unix wrapper is `./mvnw`; Windows uses `cmd.exe /d /c mvnw.cmd`. The adapter prints the exact command with the actual checkout path.

| Lane | Goals and lane-specific arguments |
| --- | --- |
| full | `install` |
| standard | `install -DskipAT=true` |
| acceptance (build) | `install -DskipTests -DskipAT=true` |
| acceptance (tests) | `-pl quickfixj-core -Dtest=AcceptanceTestSuite jacoco:prepare-agent surefire:test jacoco:report` |

The Acceptance build stage installs the complete reactor so its local SNAPSHOT dependencies and generated FIX sources exist on that runner. The test stage then uses the existing Core suite. Do not replace this with a partial reactor without revalidating dependencies and generated sources.

Shared arguments are `-B -V`, `-Dmaven.javadoc.skip=true`, `-PskipBundlePlugin,minimal-fix-latest`, the checkout-relative absolute logging.properties path, `-Dhttp.keepAlive=false`, `-Dmaven.wagon.http.pool=false`, `-Dmaven.wagon.httpconnectionManager.ttlSeconds=120` and `-Dsurefire.timeout=1800`.

## 4. Coverage

Ubuntu JDK 21 is the only coverage source. Full mode retains the native reactor reports. Split mode retains the Standard reactor's non-Core XML and combines Core execution data from Standard and Acceptance:

1. Each lane records its Git SHA, Java version and SHA-256 hashes of compiled Core classes in `identity.json`, plus nonempty JaCoCo execution data.
2. The Standard lane retains compiled Core classes and native XML. The Acceptance lane supplies its identity and execution data.
3. The coverage job checks the current checkout and matching identities, including the actual retained class files.
4. JaCoCo CLI is resolved using the parent POM's JaCoCo version. It merges execution data and regenerates Core XML from matching class files.
5. The job retains the assembled reports and uploads them to Codecov only in the official upstream repository.

Missing or inconsistent inputs fail coverage. Matching test inventories do not imply identical branch counters in nondeterministic network or database paths; see the [coverage review evidence](SNN_SUBMISSION.md). No coverage percentage is hard-coded.

## 5. Diagnostics and recovery

Start with **CI result**, then open the failed matrix job's Summary and download its `tests-<os>-<jdk>-<lane>` artifact. Each Maven stage records its command, exit code, duration and log. Original Surefire XML and a normalized `result.json` accompany the logs.

| Status | Meaning / next step |
| --- | --- |
| PASS | All required Maven stages completed successfully; nonempty passing test evidence |
| TEST_FAILED | Inspect the failed assertion/error and original Surefire XML |
| BUILD_FAILED | Acceptance preparatory build failed; inspect build log |
| MAVEN_FAILED | Maven failed without a reported test failure; inspect dependency, compile or wrapper errors |
| SETUP_OR_START_FAILED | No completed stage; inspect runner or setup steps |
| EVIDENCE_FAILED | Incomplete or inconsistent execution evidence; do not treat as PASS |
| CANCELLED / SKIPPED | Required execution did not finish; check GitHub job state |

A runner that never starts may not upload artifacts or emit a summary. Native GitHub job status remains authoritative. The aggregate gate requires infrastructure tests, both matrices and coverage to succeed. Use **Re-run failed jobs** for transient failures; artifact overwrite supports replacing old evidence. Do not use mixed-attempt elapsed times as benchmark results.

## 6. Local reproduction and maintenance

From a clean checkout of the candidate, with the desired JDK and Python 3.12:

```sh
python .github/scripts/test_ci.py
python .github/scripts/ci.py run standard ci-results
python .github/scripts/ci.py summary standard ci-results success
```

Pass `failure` to the last command if the Maven invocation failed. Use a separate fresh checkout and change the lane to `acceptance` or `full` to reproduce those paths. CI itself supplies the actual preceding Maven step outcome. The adapter does not provision JDKs or runner settings locally.

For common changes:

- New normal test or Acceptance scenario: use the existing Java test or suite definition; no CI file mapping.
- New JDK: update both matrix definitions and validate all platforms. Keep or explicitly change the Ubuntu coverage anchor.
- New runner or changed scheduling: edit the relevant matrix; change the executor only if platform setup differs.
- Changed Maven flags or lane behavior: edit `COMMON` or `LANES`, then update the CI contract tests.
- Changed coverage logic: validate provenance, native and split reports, and failing inputs.

Run the CI infrastructure tests and workflow linting after infrastructure changes. Validate both policy modes; compare actual test identities and outcomes rather than only aggregate counts.

## 7. Rollout and rollback

Use Actions → Java CI → Run workflow → `validation=full` for native full-reactor testing on all nine OS/JDK pairs. This keeps the new diagnostics, coverage handling and Unix concurrency; it is not a complete rollback. Revert the CI commits to restore the original workflow.

Before upstream merge, check whether the existing `Test JDK ...` names are required by branch protection. Migrate required checks to the aggregate **CI result** where appropriate. Upstream protection settings and actual Codecov upload were not accessible in the research validation; no changes to those settings were made.

## 8. Research repository policy

The research repository maintains fixed dependency baselines during experiments. Maven and GitHub Actions Dependabot version-update PR limits are both zero in its default-branch configuration; vulnerability alerts are enabled separately, and automatic security-fix PRs remain disabled. Review dependency changes deliberately and revalidate affected experiments. These settings are research-only, not part of the upstream proposal.

## 9. Validation reference

See [submission evidence](SNN_SUBMISSION.md) for the exact revision, test equivalence, negative controls, timing data and limitations. The earlier staging benchmark is historical; a clean final-candidate timing comparison was not completed due to runner allocation cancellations. No research scripts are needed to operate the proposed CI.
