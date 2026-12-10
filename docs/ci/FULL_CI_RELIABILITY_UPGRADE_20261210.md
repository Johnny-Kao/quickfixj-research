# Full CI reliability upgrade — fixed scope

Baseline: 1f699f9d21ff6bb0b2b5e46af188aaca4fb5cdef.
Comparison evidence: GitHub Actions run 48525306763.

- onLogon: assert callback delivery to both registered listeners and removal behavior.
- decimal_format: preserve the existing unpadded BigDecimal representation, including scale. This is a serialization compatibility contract, not a change to numerical precision.
- queue_drain_count: assert transferred count and content.
- schedule_end_minute / encoder_string: existing behavior assertions plus bounded integration waits/cleanup and a native Surefire fork timeout (1800 seconds). Run full standard negative checks separately from focused assertions.
- schedule_seconds: equivalent in the current implementation; the shifted value is private and only used for equality between endpoints, so shifting both operands preserves equality. Do not add an artificial test for internal representation.

No production Java changes. Normal native matrix and merged coverage must pass; focused recorded cases must fail with the expected test assertion; the two previously blocking cases must finish with native test failure or explicit bounded fork timeout. Retain prior 24 detection results as historical evidence, not a new execution. Research-only branch, no upstream PR or main promotion until results are reviewed.
