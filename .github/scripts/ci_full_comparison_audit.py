"""Summarize a fixed matrix. Do not count setup failures as detection."""
import json
import os
from pathlib import Path

EXPECTED = {
    "linux-1": {
        "environment": "ubuntu-latest-21",
        "cases": [
            "onConnect",
            "onDisconnect",
            "onReset",
            "onLogon",
            "remove_noop"
        ]
    },
    "linux-2": {
        "environment": "ubuntu-latest-21",
        "cases": [
            "add_duplicate",
            "first_only",
            "boolean_format",
            "decimal_format",
            "char_array_separator"
        ]
    },
    "linux-3": {
        "environment": "ubuntu-latest-21",
        "cases": [
            "date_format",
            "time_format",
            "group_count",
            "group_index",
            "group_order"
        ]
    },
    "linux-4": {
        "environment": "ubuntu-latest-21",
        "cases": [
            "optional_string",
            "message_xml_default",
            "memory_range",
            "memory_value",
            "memory_creation_time"
        ]
    },
    "linux-5": {
        "environment": "ubuntu-latest-21",
        "cases": [
            "file_value",
            "file_creation_time",
            "schedule_start_minute",
            "schedule_end_minute",
            "schedule_start_boundary"
        ]
    },
    "linux-6": {
        "environment": "ubuntu-latest-21",
        "cases": [
            "schedule_seconds",
            "heartbeat_unit",
            "encoder_string",
            "encoder_object",
            "queue_drain_count"
        ]
    },
    "windows-1": {
        "environment": "windows-latest-8",
        "cases": [
            "onConnect",
            "onLogon",
            "file_value",
            "queue_drain_count"
        ]
    },
    "macos-1": {
        "environment": "macOS-15-11",
        "cases": [
            "onConnect",
            "onLogon",
            "time_format",
            "schedule_start_boundary"
        ]
    }
}
LANES = ["old-historical", "old-shared", "standard", "acceptance"]


def combine(std, at):
    if "DETECTED" in (std, at):
        return "DETECTED"
    if std == at == "PASS":
        return "PASS"
    if "TEST_ERROR" in (std, at):
        return "TEST_ERROR"
    return "INCONCLUSIVE"


def main():
    data = {}
    issues = []
    for p in Path("evidence").rglob("batch.json"):
        for r in json.loads(p.read_text()):
            key = (r["shard"], r["case"], r["lane"])
            if key in data:
                issues.append(["DUPLICATE", *key])
            data[key] = r
    matrix = []
    totals = {}
    for shard, spec in EXPECTED.items():
        env = spec["environment"]
        controls = [data.get((shard, "control", lane)) for lane in LANES]
        control_ok = all(r and r["status"] == "PASS" and
                         r["source_sha"] == os.environ["GITHUB_SHA"] and
                         r["environment"] == env for r in controls)
        if not control_ok:
            issues.append(["INVALID_CONTROL", shard])
        for case in spec["cases"]:
            group = [data.get((shard, case, lane)) for lane in LANES]
            valid = (control_ok and all(r and r.get("mutation_sha256") and
                     r["environment"] == env and r["source_sha"] == os.environ["GITHUB_SHA"]
                     for r in group) and len({r["mutation_sha256"] for r in group}) == 1)
            if not valid:
                matrix.append({"environment": env, "case": case,
                               "old_historical": "INCONCLUSIVE", "old_shared": "INCONCLUSIVE",
                               "optimized_full": "INCONCLUSIVE", "standard": "INCONCLUSIVE",
                               "acceptance": "INCONCLUSIVE"})
                issues.append(["MISSING_OR_INVALID_EVIDENCE", shard, case])
                continue
            hist, shared, std, at = [r["status"] for r in group]
            new = combine(std, at)
            row = {"environment": env, "case": case, "old_historical": hist,
                   "old_shared": shared, "optimized_full": new, "standard": std, "acceptance": at,
                   "test_failures": {r["lane"]: r.get("failures", []) for r in group},
                   "maven_seconds": {r["lane"]: sum(s["seconds"] for s in r.get("stages", [])) for r in group}}
            matrix.append(row)
            if any(s in ("INCONCLUSIVE", "TEST_ERROR") for s in [hist, shared, std, at]):
                issues.append(["REVIEW_EVIDENCE", shard, case])
            if shared == "DETECTED" and new == "PASS":
                issues.append(["EXECUTION_REGRESSION", shard, case])
            if hist == "DETECTED" and new == "PASS":
                issues.append(["PRODUCT_REGRESSION", shard, case])
    for env in sorted({r["environment"] for r in matrix}):
        rows = [r for r in matrix if r["environment"] == env]
        totals[env] = {lane: {status: sum(r[lane] == status for r in rows)
                             for status in ["DETECTED", "PASS", "TEST_ERROR", "INCONCLUSIVE"]}
                       for lane in ["old_historical", "old_shared", "optimized_full"]}
    report = {"matrix": matrix, "totals": totals, "review_flags": issues,
              "controls": [r for k, r in sorted(data.items()) if k[1] == "control"]}
    Path("comparison-summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = ["# Old vs Optimized Full: regression screening",
             "DETECTED = assertion failure; TEST_ERROR = manual review; PASS = survived.",
             "", "| Environment | Case | Old original tests | Old shared tests | Optimized Full |",
             "|---|---|---|---|---|"]
    for r in matrix:
        lines.append("| " + " | ".join(str(r[k]) for k in
                     ["environment", "case", "old_historical", "old_shared", "optimized_full"]) + " |")
    lines += ["", "Review flags: " + str(issues),
              "This screen uses representative environments; it is not a nine-environment proof."]
    text = "\n".join(lines) + "\n"
    print(text)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write(text)
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
