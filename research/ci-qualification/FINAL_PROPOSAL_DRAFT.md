# Proposal: split QuickFIX/J's Java CI without reducing the required tests

I've been looking at whether we can shorten the time spent waiting for the Java test jobs without making CI harder to maintain.

The existing workflow runs the entire Maven reactor on each OS/JDK combination. The acceptance suite accounts for a substantial part of that work. I tried running the normal reactor tests and the acceptance suite as independent jobs, with both still required.

The result is a small reference implementation, rather than a proposal to introduce a new CI framework. Maven still discovers and runs the tests, GitHub Actions owns the matrix and scheduling, and JaCoCo handles coverage. The workflow has a manual full-reactor mode for fallback.

**What the experiments showed**

- All nine existing OS/JDK combinations passed. On each combination, the full and split runs produced the same 1,900 named test cases and outcomes (17,100 in total on each side, none missing, extra, failed or skipped).
- The per-combination Maven command critical path was approximately 37–44% shorter, at the cost of approximately 5–11% more total Maven execution time. This is not a demonstrated reduction in whole-workflow elapsed time: our overlapping research runs encountered scheduling constraints, and the split run took longer overall. Runner availability and concurrency are important to the decision.
- The Core class hashes matched on the coverage collection platform. Base coverage matched exactly. The strict Core comparison reported two lines of difference in `IoSessionInitiator.java`; the same counters occurred in five earlier unsplit native baselines. The final split coverage counters were within the observed range of four full Ubuntu baselines. Exact coverage equality is not claimed.
- The full-reactor test commands all passed. An artifact download-path problem in full mode was isolated and its explicit-destination fix replayed successfully using the retained native results. Final staging validation of both modes is separate.
- The controlled diagnostics tests passed. Actual hosted-runner cancellation and upstream Codecov submission remain unverified.

**What maintenance would look like**

An ordinary new test does not require changing CI. Adding a JDK or a platform is a matrix change (plus runner setup only if necessary). Both test lanes share the same Maven arguments and reusable runner setup. Failed jobs keep the original Surefire reports and Maven logs. The final CI result requires the matrix, infrastructure tests and coverage job to succeed.

The implementation is in a clean fork branch, with only the workflow, small Python adapter and its tests, and a maintenance guide. The research harness is not included in the proposed change.

- [Clean staging branch](https://github.com/Johnny-Kao/quickfixj/tree/staging/maintainable-ci-20261204)
- [Maintainer guide](https://github.com/Johnny-Kao/quickfixj/blob/staging/maintainable-ci-20261204/docs/ci/README.md)
- [Validation evidence](https://github.com/Johnny-Kao/quickfixj-research/blob/reference/maintainable-ci-simplified-20261204/research/ci-qualification/FINAL_EVIDENCE.md)

I'd be interested in whether the shorter per-job critical path is useful given QuickFIX/J's available runner concurrency and the additional runner time. If the trade-off is worthwhile, the staged implementation is intended to be a starting point for review. Required check names, the explicit timeout, and the upstream Codecov integration should be reviewed before adoption.

---

Internal release note (not part of the upstream message): do not submit until final staging validation is complete and the user authorizes submission. The fork's Actions are disabled; exact staging commit 00377ee60516377bf37d39b381b6e44827506ddf is mirrored to the research repository for final runs. Check results and update this draft before use.
