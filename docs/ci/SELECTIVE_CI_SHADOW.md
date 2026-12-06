# Selective CI — minimal shadow prototype

The first iteration is deliberately simple and **does not use AI**.

- Allowed `docs-only`: `README.md`, `CONTRIBUTING.md`, `LICENSE`, `NOTICE`, and Markdown files under `docs/`.
- Everything else, mixed changes, empty diff, missing diff or unexpected input: `full`.
- The resolver generates a JSON plan with `mode`, `reason_codes`, `changed_files`, `base`, `head`, and `policy_version`.
- `shadow: true` and `execute_full_ci: true` are hard-coded. **No tests are skipped by this prototype**.
- This prototype does not yet implement module-level dependency resolution or dynamic test matrices.

Run policy tests:
```sh
python .github/scripts/test_selective_ci.py
```

Generate a plan:
```sh
python .github/scripts/selective_ci.py --base origin/master --head HEAD
```

The `Selective CI shadow policy` workflow runs only on the research branch and uploads the decision evidence. The existing production `Java CI` workflow remains unchanged. If and when a narrow allowlist earns sufficient confidence through shadow audit, a separate change can make the plan control execution. Until then, `full` is the only actual CI policy.
