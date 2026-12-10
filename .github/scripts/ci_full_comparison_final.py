"""Join original and recovery artifacts without mixing source or failed controls."""
import json
import os
from pathlib import Path

import ci_full_comparison_audit as original

SOURCE = "8ac36b3d4e17fe2e54cb6572d486db2aea260976"
LANES = original.LANES
EXPECTED_ERRORS = {
    "group_count": ("quickfix.DataDictionaryTest", "testValidateFieldsOutOfOrderForGroups",
                    "Incorrect NumInGroup count for repeating group"),
    "group_index": ("quickfix.MessageTest", "testRepeatingGroupCountWithUnknownFields",
                    "Index 1 out of bounds for length 1"),
}


def normalized(row):
    if row["status"] != "TEST_ERROR":
        return row["status"]
    expected = EXPECTED_ERRORS.get(row["case"])
    if expected and any(f[0] == expected[0] and f[1] == expected[1] and
                        expected[2] in f[2] for f in row.get("failures", [])):
        return "DETECTED"
    return "TEST_ERROR"


def main():
    rows = {}
    controls = []
    issues = []
    for folder in ("previous", "recovery"):
        for p in sorted(Path(folder).rglob("batch.json")):
            batch = json.loads(p.read_text(encoding="utf-8"))
            if not batch:
                continue
            control = batch[0]
            shard, lane = control["shard"], control["lane"]
            spec = original.EXPECTED.get(shard)
            if (not spec or lane not in LANES or control["case"] != "control" or
                    control["status"] != "PASS" or control["source_sha"] != SOURCE or
                    control["environment"] != spec["environment"]):
                issues.append(["INVALID_CONTROL", str(p)])
                continue
            controls.append({"artifact": str(p), **control})
            for r in batch[1:]:
                key = (shard, r["case"], lane)
                if (r["case"] not in spec["cases"] or r["shard"] != shard or
                    r["lane"] != lane or r["source_sha"] != SOURCE or
                    r["environment"] != spec["environment"] or not r.get("mutation_sha256")):
                    issues.append(["INVALID_ROW", str(p), *key])
                    continue
                if key in rows:
                    issues.append(["DUPLICATE", *key])
                    continue
                rows[key] = {"artifact": str(p), **r}
    # The previous recovery jobs reached their 330-minute job limit after
    # a passing control. Retain those observations separately from assertions.
    timeout_cases = {
        ("linux-5", "schedule_end_minute"): [148637402385, 148637402297, 148637402220],
        ("linux-6", "encoder_string"): [148637402006, 148637402077, 148637402189],
    }
    def timeout_evidence(shard, case):
        observed = []
        for lane, job_id in zip(LANES[:3], timeout_cases[(shard, case)]):
            folders = list(Path("recovery").rglob(f"recovery-{shard}-{lane}-1"))
            if len(folders) != 1:
                return None
            folder = folders[0]
            batch_path = folder / "batch.json"
            log_path = folder / case / "reactor.log"
            if not batch_path.is_file() or not log_path.is_file():
                return None
            batch = json.loads(batch_path.read_text(encoding="utf-8"))
            if (len(batch) != 1 or batch[0]["case"] != "control" or
                    batch[0]["status"] != "PASS" or batch[0]["source_sha"] != SOURCE or
                    batch[0]["shard"] != shard or batch[0]["lane"] != lane):
                return None
            log = log_path.read_text(encoding="utf-8", errors="replace")
            if not ("Client: waiting for logon response..." in log or
                    "Logging out all sessions" in log):
                return None
            observed.append({"lane": lane, "job_id": job_id,
                             "observed_job_timeout_minutes": 330,
                             "artifact": str(log_path),
                             "control": batch[0]})
        return observed

    matrix = []
    for shard, spec in original.EXPECTED.items():
        for case in spec["cases"]:
            group = [rows.get((shard, case, lane)) for lane in LANES]
            if (shard, case) in timeout_cases and not any(group[:3]) and group[3] and group[3]["status"] == "PASS":
                observed = timeout_evidence(shard, case)
                if observed:
                    matrix.append({"environment": spec["environment"], "case": case,
                                   "old_historical": "TIMEOUT", "old_shared": "TIMEOUT",
                                   "optimized_full": "TIMEOUT",
                                   "raw_evidence": group,
                                   "timeout_evidence": observed})
                    continue
            valid = all(group) and len({r["mutation_sha256"] for r in group}) == 1
            if not valid:
                issues.append(["MISSING_OR_MISMATCHED", shard, case,
                               [lane for lane, r in zip(LANES, group) if not r]])
                hist = shared = new = "INCONCLUSIVE"
            else:
                hist, shared, std, at = map(normalized, group)
                new = original.combine(std, at)
                if any(s in ("TEST_ERROR", "INCONCLUSIVE") for s in (hist, shared, std, at)):
                    issues.append(["REVIEW", shard, case])
                if shared == "DETECTED" and new == "PASS":
                    issues.append(["EXECUTION_REGRESSION", shard, case])
                if hist == "DETECTED" and new == "PASS":
                    issues.append(["PRODUCT_REGRESSION", shard, case])
            matrix.append({"environment": spec["environment"], "case": case,
                           "old_historical": hist, "old_shared": shared,
                           "optimized_full": new, "raw_evidence": group})
    totals = {}
    for env in sorted({r["environment"] for r in matrix}):
        items = [r for r in matrix if r["environment"] == env]
        totals[env] = {lane: {status: sum(r[lane] == status for r in items)
                             for status in ("DETECTED", "PASS", "TIMEOUT", "TEST_ERROR", "INCONCLUSIVE")}
                       for lane in ("old_historical", "old_shared", "optimized_full")}
    report = {"source_sha": SOURCE, "matrix": matrix, "totals": totals,
              "controls": controls, "review_flags": issues}
    Path("recovery-summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = ["# Combined Old vs Optimized Full results",
             "DETECTED includes explicitly verified mutation-caused test errors.",
             "", "| Environment | Case | Old original tests | Old shared tests | Optimized Full |",
             "|---|---|---|---|---|"]
    lines.extend("| " + " | ".join(r[k] for k in
                 ("environment", "case", "old_historical", "old_shared", "optimized_full")) + " |"
                 for r in matrix)
    lines.extend(["", "Totals: " + json.dumps(totals), "Review flags: " + json.dumps(issues),
                  "TIMEOUT is a recorded cancelled job, not a successful assertion or a measured production-workflow deadline.",
                  "Representative OS/JDK screen, not exhaustive coverage."])
    text = "\n".join(lines) + "\n"
    print(text)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write(text)
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
