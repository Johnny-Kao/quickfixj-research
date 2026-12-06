# Selective CI V1 — executable policy

This is a deterministic, non-AI **execution selector**, not an advisory-only proposal.

| Changed paths | Effective mode | Actual execution |
| --- | --- | --- |
| Only allowlisted docs (README.md, CONTRIBUTING.md, LICENSE, NOTICE, docs/**/*.md) | docs-only | Policy/contract checks; full Maven matrix skipped |
| Only quickfixj-base/src/test/** | base-tests | Ubuntu JDK21 targeted Maven base tests, requiring nonzero Surefire test results |
| Other code, Maven build, CI, mixed or unknown | full | Existing nine OS/JDK pairs, Standard + Acceptance + Coverage |

## Safety and scope

- Unknown, empty or invalid diff always returns full; manual validation=full explicitly overrides.
- The selector emits its reason and changed paths as a JSON Action artifact.
- Existing `master` remains unchanged; this workflow is being validated on `research/selective-ci-20261207`.
- The CI result job checks that required lanes succeeded for the selected mode; skipped lanes must match the decision.
- Test-only selection is limited to `quickfixj-base/src/test/**`. Production module changes are always full.
- No claim of broad dependency graph inference or test-level selection is made.
- Promote only after a representative docs-only push and base-test-only change have been verified in GitHub Actions. Keep `master` on its proven full policy until that gate is met.
