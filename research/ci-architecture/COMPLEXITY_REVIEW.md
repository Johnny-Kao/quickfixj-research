# Complexity review — maintainable CI reference

Reviewed exact candidate e3b9d2e8cea342546ffd865be3c0178697b41683, not the older research harness. Reference workflow run 47273526113 was still in progress at review time (9/18 native lanes passed; infrastructure tests passed). Keep that candidate unchanged until results are available.

## Findings and decisions

| Component | Decision | Reason |
| --- | --- | --- |
| Trigger, matrix, concurrency, required result | Keep native Actions | No custom policy engine or matrix generator is needed. |
| Maven wrapper, common arguments and lane definitions | Keep one small cross-platform adapter | The same command must work locally and on all runners. Moving it into several YAML steps would duplicate arguments or require another adapter. Native Surefire discovers tests; do not introduce a CI list of unit tests. |
| Maven log streaming and grouped output | Keep for now | Both live runner logs and downloadable native logs are useful; previous Windows encoding failure was fixed by explicit UTF-8. Native Actions already owns step timing and status; do not duplicate these in a second scheduler. |
| Surefire XML parsing and missing-evidence guard | Keep | Maven exit zero alone is insufficient evidence that tests actually ran. A small standard-library parser avoids another third-party action and retains diagnostics. |
| Copying test report files | Candidate for removal | upload-artifact can include original target/surefire-reports paths and ci-results directly. This removes the extra copy and exclusion logic. First verify relative artifact paths, failure behavior and local summary behavior. |
| Coverage merge | Keep JaCoCo, no custom aggregation arithmetic | Native parent POM pins JaCoCo 0.8.16 and binds prepare-agent/report. The Python adapter already reads the version from pom.xml. Retain source/JDK/class hash verification; independent run outputs must not be summed. Native Maven report without building is an optional experiment only, as Core's reactor dependencies may not be installed in the coverage job. |
| Job naming | Simplify | Current Actions job names repeat OS/JDK/lane in caller and reusable job. Keep descriptive caller name; use a short executor name. |
| Coverage policy | Make the constraint explicit | Currently ubuntu-latest/21 is selected in the caller, and Java 21 is also set in coverage setup. Adding OS/JDK entries is one-line; removing or replacing the coverage anchor needs coordination. A simple documented setting or shared value is enough; no policy engine. |
| Final result | Keep fail-closed | Required matrix/coverage/contract checks must all succeed. Rename/migrate branch-protection checks deliberately at rollout. |
| Full fallback | Keep, clarify | Manual full mode restores the original reactor test path, not the old workflow itself. Infrastructure and coverage checks remain. Permanent rollback is a revert. |

## Evidence observed
- Compatibility run 47265600300 succeeded after the cancelled macOS Java 11 acceptance job was rerun; all 18 lanes and the inventory audit passed. Each of nine combinations matched its per-OS original Java 21 inventory (1900 tests). Not nine same-JDK original baselines.
- Candidate run 47273526113: downloaded coverage-standard and coverage-acceptance from Ubuntu Java 21. Both identity manifests matched exactly (source, JDK, 186 Core classes). Native coverage XML present for Core and Base. Execution data nonempty (216594 and 42656 bytes). Final merge had not run.
- Strict coverage no-loss was not demonstrated by the earlier research run; native-to-native variability was observed. Do not equate the ability to merge execution data with identical coverage.
- No evidence supports replacing the adapter with a more complex framework, Docker, or additional third-party Actions.

## Acceptance of any simplification
Keep existing candidate SHA and GC evidence. For a subsequent simplification, verify native commands unchanged, clean checkout, exact named inventories, no missing or duplicate reports, actual assertion/build/missing-evidence failure presentation, same-commit bytecode guard, full fallback and Codecov-compatible report paths. Check that rerunning coverage does not inadvertently download its own output artifact. Keep the existing Java CI trigger semantics. Update documentation to reflect final verified compatibility. The new platform and Java25 edit exercise was static syntax validation only. Do not claim actual Java25 compatibility.

Do not ship research baseline comparison tools as production dependencies. Do not count fewer Python lines as an improvement if it increases YAML duplication or makes errors harder to reproduce. No upstream PR or production branch change.
