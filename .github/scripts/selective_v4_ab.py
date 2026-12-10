"""Research A/B pilot: two CI strategies on identical pinned source trees."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import selective_module_policy as v4

CASES = {c["id"]: c for c in json.loads(
    (v4.ROOT / "docs/ci/selective-v4-ab-cases.json").read_text())}


def load_ci(root):
    spec = importlib.util.spec_from_file_location("source_ci", root / ".github/scripts/ci.py")
    ci = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ci)
    return ci


def report_rows(root):
    rows = []
    for report in sorted(root.glob("**/target/surefire-reports/TEST-*.xml")):
        module = report.relative_to(root).as_posix().split("/target/", 1)[0]
        suite = ET.parse(report).getroot()
        tests = suite.findall("testcase")
        if len(tests) != int(suite.attrib["tests"]):
            raise ValueError("incomplete report: " + str(report))
        for case in tests:
            status = next((state for state in ("failure", "error", "skipped")
                           if case.find(state) is not None), "passed")
            rows.append([module, case.get("classname", ""), case.attrib["name"], status])
    return sorted(rows)


def execute(a):
    c = CASES[a.case]
    root = a.source.resolve()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    result = dict(case=a.case, policy=a.policy, lane=a.lane, source=c["sha"],
                  status="INCONCLUSIVE", rows=[])
    try:
        actual = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                         text=True).strip()
        if actual != c["sha"]:
            raise ValueError("source SHA mismatch")
        inventory, owner = v4.read_inventory(root)
        plan = v4.classify(v4.verify_refs(root, v4.BASELINE, actual), inventory, owner)
        result["plan"] = plan
        if (plan["mode"] != "module-stage-candidate" or
                plan["standard_test_modules"] != [c["module"]] or
                plan["acceptance_required"] != c["acceptance"]):
            raise ValueError("unexpected selective decision")
        selected_path = inventory["modules"][c["module"]]["path"]
        result["selected_path"] = selected_path
        ci = load_ci(root)
        lane = a.lane
        if a.policy == "selective" and lane == "standard":
            # Retain all reactor generation, compilation, packaging and installation.
            # Candidate execution moves selected tests after the full build; parity
            # with lifecycle execution is an explicit gate, not assumed.
            ci.LANES["selected"] = [
                ("build", ["install", "-DskipTests=true", "-DskipAT=true"]),
                ("selected", ["-pl", selected_path, "-DskipTests=false", "-DskipAT=true",
                              "jacoco:prepare-agent", "surefire:test", "jacoco:report"]),
            ]
            lane = "selected"
        code = ci.run_lane(lane, out)
        result["exit"] = code
        rows = report_rows(root)
        result["rows"] = rows
        stages = json.loads((out / "stages.json").read_text())
        result["maven_seconds"] = sum(s["seconds"] for s in stages)
        failures = [row for row in rows if row[3] in ("failure", "error")]
        matched = [row for row in failures if row[1] == c["cls"] and
                   row[2].split("[", 1)[0] == c["method"]]
        build_ok = not any(s["exit"] and s["stage"] == "build" for s in stages)
        if code == 0 and not failures and any(row[3] == "passed" for row in rows):
            result["status"] = "PASS"
        elif code and build_ok and failures:
            result["status"] = "EXPECTED_FAILURE" if matched else "TEST_FAILURE"
        result["expected_match"] = bool(matched)
        print(a.case, a.policy, a.lane, result["status"],
              len(rows), "test cases", result["maven_seconds"], "Maven seconds", flush=True)
    except Exception as exc:
        result["diagnostic"] = repr(exc)
        print(result["diagnostic"], file=sys.stderr)
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - started, 2)
        (out / "result.json").write_text(json.dumps(result, indent=2)+"\n")
    return 0 if result["status"] != "INCONCLUSIVE" else 1


def audit(folder):
    results = {}
    for f in folder.rglob("result.json"):
        r = json.loads(f.read_text())
        key = (r["case"], r["policy"], r["lane"])
        if key in results:
            raise ValueError("duplicate lane evidence")
        results[key] = r
    errors, comparisons = [], []
    for cid, c in CASES.items():
        keys = [(cid, "full", "standard"), (cid, "full", "acceptance"),
                (cid, "selective", "standard")]
        if c["acceptance"]:
            keys.append((cid, "selective", "acceptance"))
        if any(k not in results for k in keys):
            errors.append([cid, "missing lane evidence"])
            continue
        a, b, s = [results[k] for k in keys[:3]]
        lanes = [results[k] for k in keys]
        if any(r["source"] != c["sha"] or r["status"] == "INCONCLUSIVE" for r in lanes):
            errors.append([cid, "invalid evidence"])
            continue
        expected = "EXPECTED_FAILURE" if c["red"] else "PASS"
        if a["status"] != expected or s["status"] != expected:
            errors.append([cid, "standard outcome", a["status"], s["status"], expected])
        if not c["red"]:
            full_selected = [row for row in a["rows"] if row[0] == s["selected_path"]]
            if not full_selected or full_selected != s["rows"]:
                errors.append([cid, "selected test inventory/outcome mismatch"])
        if c["acceptance"]:
            sa = lanes[3]
            if b["status"] != sa["status"]:
                errors.append([cid, "acceptance outcome mismatch"])
            if b["status"] == "PASS" and b["rows"] != sa["rows"]:
                errors.append([cid, "acceptance test inventory mismatch"])
            if not c["red"] and b["status"] != "PASS":
                errors.append([cid, "clean acceptance failed"])
        elif b["status"] != "PASS":
            errors.append([cid, "skipped acceptance was not clean on full"])
        full_seconds = sum(r["maven_seconds"] for r in lanes if r["policy"] == "full")
        selected_seconds = sum(r["maven_seconds"] for r in lanes if r["policy"] == "selective")
        comparisons.append(dict(case=cid, full_standard=a["status"], selective_standard=s["status"],
                                full_acceptance=b["status"],
                                selected_tests=len(s["rows"]), full_tests=len(a["rows"]),
                                full_maven_seconds=round(full_seconds, 2),
                                selective_maven_seconds=round(selected_seconds, 2),
                                reduction_pct=round(100*(1-selected_seconds/full_seconds), 2)))
    summary = dict(pilot="ubuntu-latest / JDK 21 only", comparisons=comparisons,
                   errors=errors, coverage_aggregation="not verified",
                   note="Maven stage seconds summed across lanes; not billed runner minutes or wall time.")
    print(json.dumps(summary, indent=2))
    (folder / "audit.json").write_text(json.dumps(summary, indent=2)+"\n")
    return int(bool(errors))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--case", choices=CASES)
    p.add_argument("--policy", choices=("full", "selective"))
    p.add_argument("--lane", choices=("standard", "acceptance"))
    p.add_argument("--source", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--audit", action="store_true")
    a = p.parse_args()
    sys.exit(audit(a.output) if a.audit else execute(a))
