# Final original Native Full vs SNN comparison

Base: validated R5 source 09b2d465735b5e91b8be326519f11e5d37c3b766. Product source, all tests, POMs, and native Maven adapter unchanged. Original scheduling verified against historical workflow at 6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602.

- NNN original policy: native Maven install for all nine OS/JDK pairs, Unix concurrency 4, Windows 3.
- SNN final candidate: Linux split Standard/Acceptance, macOS and Windows native Full; Unix concurrency 12, Windows 3.
- Use the same modern CI adapter, 45-minute job timeout, Surefire timeout, diagnostics, artifact and final gates on both. This is a normalized policy comparison, not replay of original historical source and literal workflow. Original native test completion and total phase completion reported separately.
- Serial execution on fresh independent runners; same source SHA, test multiset, JDK matrix, Maven profiles. Compare 1,905 tests per pair (17,145 per policy), Linux JDK21 source/JDK/Core bytecode, coverage line inventory and exact counter tuples. Report novel differences relative to R5 coverage history; any differences require review, not automatic waiver.
- R5 focused logout control run 49112614751 reproduced one- vs two-branch coverage with no duplicate Logout. This is a mechanism demonstration, not proof of particular prior scheduling.
- Real elapsed per policy includes dispatch/setup/tests/artifacts/coverage/final gate, excludes common ready and research audit. Record runner and Maven minutes. One sample per policy, fixed order; external availability and cache may vary. Compare historical observations separately; no master or upstream promotion.
