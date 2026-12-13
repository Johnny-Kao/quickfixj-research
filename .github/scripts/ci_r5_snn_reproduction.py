"""Independent SNN reproduction; distinguish coverage variability from missing tests."""
import argparse
from datetime import datetime
from itertools import product, combinations
import json
from pathlib import Path
import subprocess

import ci
from ci_hybrid_capacity_audit import read_lane
from ci_binary_policy_audit import coverage_lines
from ci_r4_serial_audit import get_jobs, lanes, OS, JDK

R4_SHA = "b2b56856e2603621a28562d9104e127fd5bf6525"
R3_SHA = "505ed0c32da69bebf10975b5528d40cfa196c9e9"


def dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    p = argparse.ArgumentParser()
    for name in ("historical", "current", "r3", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--attempt", type=int, required=True)
    a = p.parse_args()
    errors, comparisons = [], []
    sha = subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip()
    baseline = read_json(a.historical/"serial-policy-audit/audit.json")
    assert baseline["run"] == "48967586541" and baseline["attempt"] == 1 and not baseline["errors"]
    for os_name, jdk in product(OS,JDK):
        try:
            std, _ = read_lane(a.historical/f"SSS-tests-{os_name}-{jdk}-standard","standard")
            acc, _ = read_lane(a.historical/f"SSS-tests-{os_name}-{jdk}-acceptance","acceptance")
            expected = std + acc
            observed = None
            times = []
            for lane in lanes("SNN",os_name):
                rows, seconds = read_lane(a.current/f"SNN-tests-{os_name}-{jdk}-{lane}",lane)
                observed = rows if observed is None else observed+rows
                times.append(seconds)
            assert sum(expected.values()) == 1905
            assert expected == observed, f"Test multiset differs: {os_name}/{jdk}"
            comparisons.append(dict(os=os_name,jdk=jdk,tests=1905,match=True,maven_seconds=sum(times)))
        except Exception as exc:
            errors.append(dict(os=os_name,jdk=jdk,error=repr(exc)))
    coverage = {}
    try:
        samples = {}
        identities = {}
        for name, folder, expected_sha in [
            ("R4-SSS",a.historical,R4_SHA),("R4-SSN",a.historical,R4_SHA),
            ("R4-SNN",a.historical,R4_SHA),("R5-SNN",a.current,sha),
            ("R3-split",a.r3,R3_SHA)
        ]:
            if name == "R3-split":
                prefix = ""
                report = folder/"binary-policy-audit/reports/split"
            else:
                prefix = name.split("-")[1]+"-"
                report = folder/(prefix+"coverage-reports")
            std = read_json(folder/(prefix+"coverage-input-standard")/"identity.json")
            acc = read_json(folder/(prefix+"coverage-input-acceptance")/"identity.json")
            assert std == acc and std["source"] == expected_sha and std["classes"], name
            identities[name] = std
            samples[name] = coverage_lines(report)
        ref = samples["R4-SSS"]
        ref_id = identities["R4-SSS"]
        assert all(x["classes"] == ref_id["classes"] for x in identities.values()), "Core bytecode differs"
        for name, report in samples.items():
            assert report.keys() == ref.keys(), f"Module inventory mismatch: {name}"
            for module in ref:
                assert report[module].keys() == ref[module].keys(), f"Line inventory mismatch: {name}/{module}"
        variants, novel = [], []
        current_differences = 0
        same_policy_differences = 0
        r4_variation = 0
        for module in sorted(ref):
            for key in sorted(ref[module]):
                values = {name: report[module][key] for name,report in samples.items()}
                if len(set(values.values())) == 1:
                    continue
                row = dict(report=module, package=key[0],source=key[1],line=key[2],values=values)
                variants.append(row)
                old = [v for name,v in values.items() if name != "R5-SNN"]
                if values["R5-SNN"] not in old:
                    novel.append(row)
                current_differences += values["R5-SNN"] != values["R4-SSS"]
                same_policy_differences += values["R5-SNN"] != values["R4-SNN"]
                r4_variation += len({values["R4-SSS"],values["R4-SSN"],values["R4-SNN"]}) > 1
        pair_counts = {f"{x} vs {y}":sum(row["values"][x]!=row["values"][y] for row in variants)
                       for x,y in combinations(samples,2)}
        java_equal = all(x["java"] == ref_id["java"] for x in identities.values())
        coverage = dict(bytecode_identity=True,source_lines=sum(map(len,ref.values())),
                        exact_counter_match_R4_SSS=current_differences==0,
                        exact_counter_match_R4_SNN=same_policy_differences==0,
                        current_differences=current_differences,same_policy_differences=same_policy_differences,
                        r4_same_linux_path_variation=r4_variation,novel_counter_patterns=novel,
                        all_variable_lines=variants,pairwise_difference_counts=pair_counts,
                        java_identity_equal=java_equal,java_versions={k:v["java"] for k,v in identities.items()},
                        gate="EXACT_MATCH" if current_differences==0 and java_equal else
                             "KNOWN_VARIATION_REVIEW" if not novel and java_equal else "REVIEW_REQUIRED")
    except Exception as exc:
        errors.append(dict(coverage=repr(exc)))
    timing = {}
    try:
        jobs = get_jobs(a.repo,a.run)
        ready = jobs["Benchmark ready"]
        selected = [j for n,j in jobs.items() if n.startswith("SNN / ")]
        assert len(selected)==15 and all(j["conclusion"]=="success" for j in selected)
        assert ready["conclusion"]=="success"
        finish = max(dt(j["completed_at"]) for j in selected)
        start = dt(ready["completed_at"])
        run = json.loads(subprocess.check_output(["gh","api",f"repos/{a.repo}/actions/runs/{a.run}"],text=True))
        wall = (finish-start).total_seconds()
        runner = sum((dt(j["completed_at"])-dt(j["started_at"])).total_seconds() for j in selected)/60
        prev = {p["policy"]:p["timing"] for p in baseline["policies"]}
        timing = dict(wall_seconds=wall,trigger_to_ci_result_seconds=(finish-dt(run["created_at"])).total_seconds(),
                      runner_minutes=round(runner,2),maven_minutes=round(sum(r["maven_seconds"] for r in comparisons)/60,2),
                      prior_SSS=prev["SSS"],prior_SNN=prev["SNN"],
                      wall_reduction_vs_R4_SSS_pct=round(100*(1-wall/prev["SSS"]["wall_seconds"]),2),
                      runner_reduction_vs_R4_SSS_pct=round(100*(1-runner/prev["SSS"]["runner_minutes"]),2),
                      wall_change_vs_R4_SNN_pct=round(100*(wall/prev["SNN"]["wall_seconds"]-1),2),
                      first_attempt=a.attempt==1)
    except Exception as exc:
        errors.append(dict(timing=repr(exc)))
    report = dict(run=a.run,attempt=a.attempt,source=sha,comparisons=comparisons,coverage=coverage,timing=timing,errors=errors,
                  note="All five samples use Linux JDK21 split coverage and identical production/test source. Observed variability supports, but does not prove, specific asynchronous causation. Exact coverage equality is reported separately and known differences still require review. Standalone timing includes the CI phase and separate trigger-to-gate measure; external runner availability and cache vary. No promotion.")
    ci.write_json(a.output,report)
    print(json.dumps(report,indent=2))
    return int(bool(errors))


if __name__=="__main__":
    raise SystemExit(main())
