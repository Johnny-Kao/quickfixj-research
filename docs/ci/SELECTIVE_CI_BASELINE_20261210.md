# Selective CI — canonical baseline

Use research master `fdc949549b8f08483a3eb3b83155fab99f76dd57` as the sole baseline for the next Selective CI experiments. It preserves the validated Full CI revision `94c5eb09d5e47782f278f10129acf0c63f8513e8` (acceptance run 48545417369: 28/28 jobs passed), with README-only changes. Earlier selective branches and runs are historical evidence, not alternative baselines.

- Full fallback must retain the baseline's native Standard/Acceptance matrix, coverage, test code, and timeout protection.
- Compare selection decisions against the pinned baseline and identical test sources; use explicit comparison base when necessary.
- The five targeted regression checks were verified separately from the 24 historical detections; do not represent those results as a fresh 29-case rerun.
- Do not change the selection policy merely to complete this merge. Targeted paths still require verification of coverage of the added regression tests, timeout handling, and cost. Selective CI is not promoted to master.
