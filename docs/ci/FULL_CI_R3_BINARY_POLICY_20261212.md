# Full CI R3 — factorized binary policy screen

Base: promoted master fdc949549b8f08483a3eb3b83155fab99f76dd57. R2 pilot 48873626516 passed all six macOS/Windows test inventories. R3 retains the exact same source, tests, POMs and native Maven adapter. No selection by changed files.

Three independent binary choices: Linux, macOS and Windows each run either Split (Standard + Acceptance) or Native Full. Three JDKs (8/11/21) in every OS. Execute 27 distinct native lanes in a single batch instead of executing eight policies independently (108 test jobs total). Each lane has its own clean checkout and native Maven lifecycle. All eight combinations reuse the evidence for their constituent lanes.

For each OS/JDK, require equality of the complete test-case multiset and successful outcomes, 1905 tests, and no missing reports. Collect GitHub job execution durations and Maven stage times. Linux/JDK21 coverage anchor collects all three lane artifacts. Verify same source/JDK/Core bytecode and source-line inventory, compare merged split vs native JaCoCo counters. Counter differences remain explicit and block approval of Linux-native coverage until reviewed; no weakened coverage gate.

Estimate eight policies under five fixed independent runner-pool capacity scenarios using longest-first scheduling; measure aggregate actual job duration for each policy. These are factorized model estimates, not eight separately measured workflow wall times. Shared hosted-runner availability can confound timing. Select a Pareto candidate only after the audit; a real standalone integrated run with coverage and repeat benchmark remains required. No master/staging/upstream mutation.
