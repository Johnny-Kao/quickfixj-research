# Contract-based test architecture — research notes

Source baseline: upstream master 6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602.

## Existing boundaries
- Application: seven callbacks (creation, logon/logout, inbound/outbound admin/application).
- Connector: connection lifecycle.
- MessageStore: persisted message and sequence-number contract.
- AcceptanceTestSuite: scripted FIX wire behavior, seven configuration families each exercised in single-threaded and multithreaded modes; FIX versions discovered from definitions. TestConnection uses loopback transport and the engine codec; the suite is not an independent external FIX implementation.
- Repository tree has 444 server .def files, 14 resendRequestChunkSize, 12 nextExpectedMsgSeqNum, 5 lastMsgSeqNumProcessed, 2 timestamps, 2 rejectGarbledMessages, 2 validateChecksum, and 1 client file. These are raw file counts, not executable cases; future definitions can be excluded by discovery. Baseline observed 960 acceptance cases.

## Proposed design (not a coverage reduction decision)
1. Keep an always-run fast representative contract set (session lifecycle, bidirectional exchange, sequence/recovery, message encoding/validation, application callbacks) selected by existing semantic fixtures; retain both threading strategies where applicable.
2. Map changed modules to affected behavioral contracts and transitive dependencies. Shared state-machine, parser/serializer, build/generator, transport, unclear changes escalate. Public API signature stability is insufficient to infer semantic stability.
3. Full native matrix before merge remains the experimental reference. Only consider moving some cases to scheduled/release validation after inventory parity and historical defect-detection studies, plus maintainer agreement. Do not replace protocol variants with superficial smoke tests. Compare named test IDs and outcomes; count alone is insufficient.
4. Isolate shards by process (acceptance suite manipulates static state and root logger); preserve JUnit/log/coverage evidence. Do not blindly parallelize tests in a shared JVM.
5. Verify platform-sensitive filesystem, networking, TLS and threading tests natively. Linux is not a substitute for Windows/macOS.

## Incremental codegen
Issue #1022 remains open; maintainer requested skip when output JAR is current relative to FIX XML. Prior #1112 is stale draft/conflicting with changes requested and no verified test results. Use it as reference, not copy. Fresh implementation should consider all real generator inputs, deleted outputs, changed/deleted specs, profile changes, and generator version. Verify clean/unchanged/modified/deleted input builds, generated output equivalence, and both profiles. #1279 full-profile proposal has failed Java CI, including missing ExecType.FILL in examples (Java 21 on three OSes); park separate compatibility issue. Do not assume full profile becomes default.

## Pilot checkpoint
Build-once run 47230062500: build and focused-feedback jobs succeeded; standard-core and acceptance still running at observation. Baseline run 47228693374: build-only succeeded; full and skip-acceptance still running. No equivalence claim yet.
