"""Factorized Full CI screen: measure each platform/lane once, enumerate policies."""
import argparse
from collections import Counter
from datetime import datetime
from itertools import product
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import ci
from ci_hybrid_capacity_audit import read_lane

OS = ("ubuntu-latest", "macOS-15", "windows-latest")
LABELS = ("Linux", "macOS", "Windows")
JDK = (8, 11, 21)
LANES = ("standard", "acceptance", "full")
CAPACITIES = {
    "ample": (6, 6, 3),
    "moderate": (6, 3, 3),
    "mac_constrained": (6, 2, 3),
    "mac_scarce": (6, 1, 3),
    "all_constrained": (3, 1, 2),
}


def lpt(durations, capacity):
    """Illustrative longest-first dispatch on independent fixed-size pools."""
    slots = [0.0] * capacity
    for duration in sorted(durations, reverse=True):
        i = min(range(capacity), key=slots.__getitem__)
        slots[i] += duration
    return max(slots)


def seconds(start, finish):
    return (datetime.fromisoformat(finish.replace("Z", "+00:00")) -
            datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds()


def audit_jobs(repo, run_id):
    raw = subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp",
         f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100&filter=latest"],
        text=True, encoding="utf-8")
    by_name = {}
    for page in json.loads(raw):
        for j in page["jobs"]:
            if j["name"] in by_name:
                raise ValueError("Duplicate job name: " + j["name"])
            by_name[j["name"]] = j
    durations = {}
    for os_name, label in zip(OS, LABELS):
        for jdk, lane in product(JDK, LANES):
            name = f"{label} / JDK {jdk} / {lane} / Maven"
            j = by_name[name]
            if j["conclusion"] != "success":
                raise ValueError(f"{name}: {j['conclusion']}")
            duration = seconds(j["started_at"], j["completed_at"])
            if duration <= 0:
                raise ValueError(f"{name}: invalid timing")
            durations[(os_name, jdk, lane)] = dict(seconds=duration, job_id=j["id"],
                                                   started_at=j["started_at"],
                                                   completed_at=j["completed_at"])
    return durations


def coverage_lines(path):
    reports = {}
    for xml in sorted(path.rglob("jacoco.xml")):
        relative = xml.relative_to(path).as_posix()
        root = ET.parse(xml).getroot()
        entries = {}
        for package in root.findall("package"):
            for source in package.findall("sourcefile"):
                for line in source.findall("line"):
                    key = (package.attrib["name"], source.attrib["name"], line.attrib["nr"])
                    if key in entries:
                        raise ValueError(f"Duplicate line: {relative} {key}")
                    entries[key] = tuple(int(line.attrib[k]) for k in ("mi","ci","mb","cb"))
        if not entries:
            raise ValueError(f"No source line evidence: {relative}")
        reports[relative] = entries
    if not reports:
        raise ValueError(f"No coverage reports in {path}")
    return reports


def coverage_check(inputs, output):
    identities = [json.loads((inputs / ("coverage-input-" + lane) / "identity.json").read_text())
                  for lane in LANES]
    if not all(identity == identities[0] for identity in identities):
        raise ValueError("Source / Java / Core bytecode identity differs across policies")
    if not identities[0]["classes"]:
        raise ValueError("Empty Core class identity")
    output.mkdir(parents=True, exist_ok=True)
    ci.coverage_report("split", inputs, output / "split")
    ci.coverage_report("full", inputs, output / "full")
    split = coverage_lines(output / "split")
    full = coverage_lines(output / "full")
    if split.keys() != full.keys():
        raise ValueError("Coverage report inventory differs")
    different = []
    total_lines = 0
    for report in sorted(split):
        if split[report].keys() != full[report].keys():
            raise ValueError(f"Coverage line inventory differs: {report}")
        total_lines += len(split[report])
        for key in sorted(split[report]):
            if split[report][key] != full[report][key]:
                different.append(dict(report=report, package=key[0], source=key[1],
                                      line=key[2], split=split[report][key], full=full[report][key]))
    return dict(bytecode_identity=True, source_lines=total_lines, counter_differences=different,
                exact_counter_match=not different, reports=sorted(split))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tests", type=Path, required=True)
    p.add_argument("--coverage", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--run-id", required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    errors, comparisons, policies = [], [], []
    measured = {}
    for os_name, jdk in product(OS, JDK):
        try:
            rows = {}
            for lane in LANES:
                folder = a.tests / f"tests-{os_name}-{jdk}-{lane}"
                rows[lane], measured[(os_name, jdk, lane)] = read_lane(folder, lane)
            expected = rows["standard"] + rows["acceptance"]
            if sum(expected.values()) != 1905:
                raise ValueError(f"Expected pinned baseline inventory of 1905, got {sum(expected.values())}")
            missing = expected - rows["full"]
            extra = rows["full"] - expected
            if missing or extra:
                errors.append(dict(os=os_name, jdk=jdk, missing=list(missing.items()),
                                   extra=list(extra.items())))
            split_time = measured[(os_name,jdk,"standard")] + measured[(os_name,jdk,"acceptance")]
            full_time = measured[(os_name,jdk,"full")]
            comparisons.append(dict(os=os_name, jdk=jdk, match=not missing and not extra,
                                    tests=sum(expected.values()), split_seconds=split_time,
                                    full_seconds=full_time, reduction_pct=round(100*(1-full_time/split_time),2)))
        except Exception as e:
            errors.append(dict(os=os_name, jdk=jdk, error=repr(e)))
    timings = {}
    try:
        timings = audit_jobs(a.repo, a.run_id)
    except Exception as e:
        errors.append(dict(job_timing=repr(e)))
    coverage = {}
    try:
        coverage = coverage_check(a.coverage, a.output / "reports")
    except Exception as e:
        errors.append(dict(coverage=repr(e)))
    if not errors and len(comparisons) == 9:
        for modes in product(("split", "native"), repeat=3):
            lane_keys = []
            per_os = []
            for os_name, mode in zip(OS, modes):
                keys = [(os_name,jdk,lane) for jdk in JDK
                        for lane in (("standard","acceptance") if mode=="split" else ("full",))]
                lane_keys.extend(keys)
                per_os.append([timings[k]["seconds"] for k in keys])
            policies.append(dict(policy=dict(zip(LABELS,modes)), jobs=len(lane_keys),
                                 maven_minutes=round(sum(measured[k] for k in lane_keys)/60,2),
                                 runner_minutes=round(sum(timings[k]["seconds"] for k in lane_keys)/60,2),
                                 estimated_pool_makespan_minutes={
                                     name:round(max(lpt(ds,cap) for ds,cap in zip(per_os,caps))/60,2)
                                     for name,caps in CAPACITIES.items()},
                                 coverage_gate=("PASS" if modes[0]=="split" or coverage["exact_counter_match"]
                                                else "COUNTER_DIFFERENCE_REVIEW_REQUIRED")))
    report = dict(run_id=a.run_id, comparisons=comparisons, coverage=coverage,
                  pool_capacities=CAPACITIES, policies=policies, errors=errors,
                  job_timings=[dict(os=k[0],jdk=k[1],lane=k[2],**v) for k,v in timings.items()],
                  note="Factorized pilot: all lanes run on the same source revision, concurrently on shared hosted capacity. Per-policy pool makespan is a deterministic LPT model, not observed independent workflow wall time or billed cost. Coverage counter differences are explicitly unresolved for Linux-native policies; no promotion.")
    ci.write_json(a.output / "binary-policy-audit.json", report)
    print(json.dumps({k:v for k,v in report.items() if k!="job_timings"},indent=2))
    return int(bool(errors) or len(policies)!=8)


if __name__ == "__main__":
    raise SystemExit(main())
