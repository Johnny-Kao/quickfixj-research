# Selective CI V4 — module/stage policy (shadow only)

Canonical Full CI baseline: fdc949549b8f08483a3eb3b83155fab99f76dd57.
The current native Full CI remains authoritative.

## Inventory

25 reactor POMs, including nested examples and FIX message modules. Inspect dependencies inherited from reactor parents, declared profile dependencies, plugins and extensions. Track test Java source inventory (not an executed-test count).
Base imports FIX dictionaries and generated Orchestra resources outside its own module. Message modules reuse generated sources/classes from Messages-All. Distribution packages dependent artifacts. These edges are not all modeled as ordinary Maven dependencies. Therefore keep the entire reactor build in every code candidate, not just Maven -am.

## Decision matrix (advisory)

| Change | Candidate |
| --- | --- |
| Allowlisted documentation only | Docs candidate |
| Java test source | All tests in its owner module, or reverse closure if shared test artifacts/inputs are declared |
| Main Java source | All tests in owner and reverse dependency closure |
| Core impact | Also retain AcceptanceTestSuite |
| Multiple Java changes | Union of required modules and stages |
| POM, CI, XML dictionary, XSL, generated inputs, other resources, unknown paths | Full |
| Unresolved graph, invalid refs, baseline POM drift, empty diff | Full |
| Candidate covers all test modules or no test module | Full |

All code candidates retain the nine existing OS/JDK combinations and complete build/package checks. No individual test-class mapping is used. The graph does not prove runtime/reflection coverage, hidden test consumers, or exact Maven effective-model parity. Static POM inspection cannot guarantee completeness. These are shadow recommendations only; the current V3 policy and master workflow are unchanged.

## Promotion gate

1. Audit the emitted inventory and decision comparison against real change scenarios.
2. Verify actual module-specific Maven execution and reports against identical sources using the pinned Full baseline, including generated resources, package checks, Coverage and acceptance obligations.
3. Compare detected regressions and timing/runner-minutes before enabling any omission. Preserve a conservative Full fallback.
