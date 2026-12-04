# Proposal: Making QuickFIX/J CI faster and easier to maintain

## 1. Why reconsider the current CI?

While contributing to QuickFIX/J, I often found myself waiting tens of minutes for CI, sometimes only to have to rerun a failed job. This made me wonder whether the feedback cycle could be improved without compromising test coverage or adding maintenance overhead.

After reviewing the current workflow and previous efforts, including #1022, #1112, #1268 and #1279, I decided to explore the CI architecture itself rather than optimize individual steps in isolation.

## 2. Four questions behind the redesign

- **What do we actually need to validate?** Identify the distinct responsibilities of the existing tests.
- **Does every change require the entire platform matrix?** Separate validation policy from execution, while preserving the current requirements by default.
- **Can we spend less time preparing builds and more time running tests?** Reduce unnecessary work and explore independent execution paths.
- **Can maintainers easily extend and maintain the architecture?** Avoid introducing another framework that requires its own maintenance.

## 3. Proposed architecture: separate policy from execution

The central idea is to decouple what CI should validate from how that validation is executed.

```mermaid
flowchart TD
    A[PR / Push / Manual] --> B[Validation Policy]
    subgraph Configuration
        B --> C[OS / JDK Matrix]
    end
    C --> D[Reusable Execution]
    subgraph Native Maven Execution
        D --> E[Standard Tests]
        D --> F[Acceptance Tests]
    end
    E --> G[Test Reports]
    F --> G
    E --> H[Coverage]
    F --> H
    G --> I[CI Result]
    H --> I
```

Standard and Acceptance tests run independently, with both remaining required across the existing matrix.

Configuration determines which validations run, while Maven remains responsible for building and executing tests.

## 4. Results: shorter test execution paths without reducing required tests

| Metric | Existing CI | Proposed CI |
|---|---|---|
| OS/JDK combinations | 9 | 9 |
| Total test executions | 17,100 | 17,100 |
| Missing or failed tests | 0 | 0 |
| Maven critical path | 27–31 min | 16–20 min |
| Total Maven execution time | Baseline | +5–11% |
| Core class identity | Baseline | Identical |
| Coverage | Baseline | Within observed native variability |

The Maven critical path was approximately **37–44% shorter** across the existing matrix. Strict coverage equality was not established, but all observed split coverage counters were within the historical full-run range on Ubuntu Java 21. Details are in the validation evidence.

Actual workflow completion time remains dependent on runner availability. The overlapping research runs did not demonstrate an overall wall-clock improvement.

## 5. Designed for everyday maintenance

| Future change | Required CI modification |
|---|---|
| Add a regular test | None |
| Add a JDK version | Matrix configuration |
| Add a platform | Matrix and platform-specific setup if needed |
| Change validation requirements | Policy configuration |
| Add a new test category | Execution lane |
| Restore original validation | Select Full mode |

The intention is to keep ordinary maintenance within configuration, without requiring maintainers to understand the entire execution architecture.

## 6. Reference implementation

I have prepared a clean implementation, a maintenance guide and reproducible validation evidence.

- [Implementation](https://github.com/Johnny-Kao/quickfixj/tree/staging/maintainable-ci-20261204)
- [Maintainer guide](https://github.com/Johnny-Kao/quickfixj/blob/staging/maintainable-ci-20261204/docs/ci/README.md)
- [Detailed validation and benchmarks](https://github.com/Johnny-Kao/quickfixj-research/blob/reference/maintainable-ci-simplified-20261204/research/ci-qualification/FINAL_EVIDENCE.md)

I'd be interested in the maintainers' perspective on whether this direction would be useful for QuickFIX/J.

---

Internal release note (not part of the upstream message): do not submit until final staging validation is complete and the user authorizes submission. The fork's Actions are disabled; exact staging commit 00377ee60516377bf37d39b381b6e44827506ddf is mirrored to the research repository for final runs 47287488734 (split) and 47287492489 (full). Check results and update this draft before use. Required check names, explicit timeout, runner concurrency and upstream Codecov integration need review before adoption.
