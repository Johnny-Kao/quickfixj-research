# Full CI R2 — hybrid runner capacity pilot

Baseline: promoted research master fdc949549b8f08483a3eb3b83155fab99f76dd57; successful Java CI run 48552569065. Previous best wall time 32:23 (47715391850); later master run 59:05, with last macOS lane starting 42.38 minutes after creation. External runner availability is a major constraint; increasing workflow parallelism does not guarantee more runners.

JDK21 stage timings from the promoted master:
| OS | Standard | Acceptance build | Acceptance tests | SSL certificate suite (within Standard) |
| --- | ---: | ---: | ---: | ---: |
| Ubuntu | 763.33 s | 131.67 s | 668.59 s | 480.60 s |
| macOS | 925.50 s | 179.00 s | 698.88 s | 488.50 s |
| Windows | 854.48 s | 198.11 s | 686.28 s | 544.40 s |

Prior research already screened artifacts/cache, SSL and acceptance partitions, and event-driven waits. Batch 6 recorded that some heartbeat scenarios require genuine protocol timing. Batch 7 preserved negative SSL observation windows; one event handling lifecycle wait candidate was rejected in Batch 7 retry. Do not repeat these without a new hypothesis or relax assertions/timeouts.

New pilot: for macOS and Windows, run the existing native Full lane once per JDK rather than two split lanes. This is not change-based selection. Every test remains required, using the unchanged native adapter and Maven lifecycle. Linux stays split in the proposed hybrid and keeps the existing Ubuntu JDK21 coverage anchor. Candidate study executes only six macOS/Windows native lanes and compares exact original Surefire test identities/outcomes and Maven stage time with the existing 12 baseline lanes. No new Linux lane, no full end-to-end workflow claim, no promotion. If successful, qualify the integrated hybrid with all nine OS/JDK pairs and Coverage, failure evidence and repeated capacity-aware timing comparisons before considering any upstream submission.

Candidate branch adds research-only workflow, audit script and this document. Baseline sources, tests, POMs and CI adapter are unchanged. The earlier native-vs-split qualification (reference/maintainable-ci-simplified-20261204) already observed 5.3–11.4% extra split Maven work on its older baseline; current pilot specifically measures the promoted reliability revision for these two capacity-constrained platforms. Reduced job count may improve queue behavior but longer native jobs can increase latency when ample runners exist. Historical runner-load differences remain a confounder.
