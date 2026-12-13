"""Final same-source original-native versus SNN benchmark."""
import argparse
from datetime import datetime
from itertools import product
import json
from pathlib import Path
import subprocess

import ci
from ci_hybrid_capacity_audit import read_lane
from ci_binary_policy_audit import coverage_lines

POLICIES = ("NNN", "SNN")
OS = ("ubuntu-latest", "macOS-15", "windows-latest")
JDK = (8, 11, 21)


def dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def elapsed(start, end):
    return (end-start).total_seconds()


def lanes(policy, os_name):
    return ("standard", "acceptance") if policy[OS.index(os_name)] == "S" else ("full",)


def get_jobs(repo, run):
    raw = subprocess.check_output(
        ["gh","api","--paginate","--slurp",
         f"repos/{repo}/actions/runs/{run}/jobs?per_page=100&filter=latest"],
        text=True, encoding="utf-8")
    jobs = {}
    for page in json.loads(raw):
        for job in page["jobs"]:
            if job["name"] in jobs:
                raise ValueError("Duplicate job: "+job["name"])
            jobs[job["name"]] = job
    return jobs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--attempt", type=int, required=True)
    p.add_argument("--review-history", type=Path, required=True)
    a = p.parse_args()
    errors, summaries, coverage = [], [], {}
    baseline_rows = {}
    baseline_coverage = baseline_identity = None
    try:
        jobs = get_jobs(a.repo, a.run)
        ready = jobs["Benchmark ready"]
        assert ready["conclusion"] == "success"
        boundary = dt(ready["completed_at"])
    except Exception as e:
        errors.append(dict(timing=repr(e)))
        jobs, boundary = {}, None
    for policy in POLICIES:
        summary = dict(policy=policy, tests=[], coverage={}, timing={})
        stage_seconds = 0.0
        names = set(f"{policy} / {n}" for n in ("CI infrastructure tests","Coverage","CI result"))
        for os_name,jdk in product(OS,JDK):
            rows = None
            try:
                for lane in lanes(policy,os_name):
                    name = f"{policy}-tests-{os_name}-{jdk}-{lane}"
                    names.add(f"{policy} / Java {jdk} / {os_name} / {lane} / Maven")
                    lane_rows, duration = read_lane(a.inputs/name, lane)
                    stage_seconds += duration
                    rows = lane_rows if rows is None else rows+lane_rows
                assert sum(rows.values()) == 1905
                key = (os_name,jdk)
                if policy == "NNN":
                    baseline_rows[key] = rows
                assert rows == baseline_rows[key], f"Inventory mismatch: {key}"
                summary["tests"].append(dict(os=os_name,jdk=jdk,count=sum(rows.values()),match=True))
            except Exception as e:
                errors.append(dict(policy=policy,os=os_name,jdk=jdk,error=repr(e)))
        try:
            identities = [json.loads((a.inputs/f"{policy}-coverage-input-{lane}"/"identity.json").read_text())
                          for lane in lanes(policy,"ubuntu-latest")]
            assert all(i == identities[0] for i in identities) and identities[0]["classes"]
            report = coverage_lines(a.inputs/f"{policy}-coverage-reports")
            if policy == "NNN":
                baseline_coverage, baseline_identity = report, identities[0]
            assert identities[0] == baseline_identity, "Source/JDK/Core bytecode differs"
            assert report.keys() == baseline_coverage.keys(), "Coverage report inventory differs"
            different = []
            total = 0
            for module in sorted(report):
                assert report[module].keys() == baseline_coverage[module].keys(), "Coverage line inventory differs"
                total += len(report[module])
                for key in sorted(report[module]):
                    old,new = baseline_coverage[module][key],report[module][key]
                    if old != new:
                        different.append(dict(report=module,package=key[0],source=key[1],line=key[2],NNN=old,SNN=new))
            summary["coverage"] = dict(bytecode_identity=True,source_lines=total,exact_counter_match=not different,
                                       counter_differences=different,
                                       gate="PASS" if not different else "COUNTER_DIFFERENCE_REVIEW_REQUIRED")
        except Exception as e:
            errors.append(dict(policy=policy,coverage=repr(e)))
        try:
            selected = [job for name,job in jobs.items() if name.startswith(policy+" / ")]
            assert {j["name"] for j in selected} == names, "Unexpected or missing job names"
            assert all(j["conclusion"]=="success" for j in selected), "Nonpassing policy jobs"
            first = min(dt(j["started_at"]) for j in selected)
            finish = max(dt(j["completed_at"]) for j in selected)
            assert boundary is not None and first >= boundary
            runtime = sum(elapsed(dt(j["started_at"]),dt(j["completed_at"])) for j in selected)
            tests = [j for j in selected if j["name"].endswith(" / Maven")]
            summary["timing"] = dict(wall_seconds=elapsed(boundary,finish),
                                      test_completion_seconds=elapsed(boundary,max(dt(j["completed_at"]) for j in tests)),
                                      phase_start=boundary.isoformat(),phase_end=finish.isoformat(),
                                      first_runner_delay_seconds=elapsed(boundary,first),
                                      runner_minutes=round(runtime/60,2),
                                      test_runner_minutes=round(sum(elapsed(dt(j["started_at"]),dt(j["completed_at"])) for j in tests)/60,2),
                                      maven_minutes=round(stage_seconds/60,2),jobs=len(selected),test_jobs=len(tests),
                                      timing_qualified=a.attempt==1)
            boundary = finish
        except Exception as e:
            errors.append(dict(policy=policy,timing=repr(e)))
        summaries.append(summary)
    comparison = {}
    if not errors and len(summaries) == 2:
        try:
            history = json.loads(a.review_history.read_text(encoding="utf-8"))
            assert history["run"] == "49092931698" and not history["errors"]
            known = {}
            for row in history["coverage"]["all_variable_lines"]:
                key = (row["report"],row["package"],row["source"],row["line"])
                known[key] = {tuple(v) for v in row["values"].values()}
            candidate = summaries[1]
            original = summaries[0]
            novel = []
            for row in candidate["coverage"]["counter_differences"]:
                key = (row["report"],row["package"],row["source"],row["line"])
                if not {tuple(row["NNN"]),tuple(row["SNN"])} <= known.get(key,set()):
                    novel.append(row)
            candidate["coverage"]["novel_differences"] = novel
            candidate["coverage"]["gate"] = (
                "EXACT_MATCH" if candidate["coverage"]["exact_counter_match"] else
                "KNOWN_VARIATION_REVIEW" if not novel else "REVIEW_REQUIRED")
            comparison["reduction_pct"] = {
                key: round(100*(1-candidate["timing"][key]/original["timing"][key]),2)
                for key in ("wall_seconds","test_completion_seconds","runner_minutes",
                            "test_runner_minutes","maven_minutes")}
            comparison["coverage_history"] = history["run"]
            comparison["tests_per_policy"] = sum(r["count"] for r in candidate["tests"])
            comparison["qualified_timing"] = a.attempt == 1
        except Exception as e:
            errors.append(dict(comparison=repr(e)))
    report = dict(run=a.run,attempt=a.attempt,policies=summaries,comparison=comparison,errors=errors,
                  note="Original native scheduling (Unix 4/Windows 3) vs SNN (Unix 12/Windows 3), identical source, tests and evidence adapter. Native baseline is normalized with the same modern timeout, diagnostics, artifact and required gates; not the byte-for-byte historical workflow. Real serial phase elapsed includes dispatch/setup/coverage; no overlap, excludes common ready and final audit. One sample each; runner capacity and cache warming may vary. Historical counter patterns are evidence for review, not an automatic coverage-equivalence waiver. No promotion.")
    ci.write_json(a.output,report)
    print(json.dumps(report,indent=2))
    return int(bool(errors))


if __name__=="__main__":
    raise SystemExit(main())
