# Batch 8 — full CI integration acceptance

Control source: upstream-equivalent research repository master at 6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602, using the original native Maven install reactor.
Candidate source: research branch checkout, using the candidate split policy: Standard (install -DskipAT=true) plus a fresh Acceptance build and native AcceptanceTestSuite run.

Matrix: Ubuntu latest, macOS 15 and Windows latest; each on JDK 8, 11 and 21. Unix max parallel 4; Windows max parallel 3. Windows pagefile setup matches the original workflow. Full and split execution order is alternated across the matrix to reduce first-run Maven-cache bias.

Each environment compares module/class/test identity and final state (passed, skipped, failed, error) using original Surefire XML. Coverage-enabled entries compare the JaCoCo counter inventory and report every counter-value delta; exact counter equality is not a gate because time- and state-dependent paths can vary between executions. Core bytecode identity remains an exact gate. The split Acceptance lane starts after a Maven clean to emulate its independent native CI job; clean time is reported separately from candidate lane time.

No production Java source or upstream branch is modified. This is research-only integration acceptance. The result determines whether the split CI policy can replace the original full reactor; no selective test skipping is enabled.
