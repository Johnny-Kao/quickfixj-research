#!/usr/bin/env python3
"""Compare native CI lanes; preserve strict coverage gate and quantify baseline variability."""
import argparse
from collections import Counter
import json
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

from native_experiment import coverage

NAMES = ("baseline-a", "baseline-b", "standard", "acceptance", "focused")


def inventory(directory):
    result = Counter()
    for f in sorted((directory / "reports").rglob("TEST-*.xml")):
        relative = f.relative_to(directory / "reports")
        module = "/".join(relative.parts[:relative.parts.index("target")]) or "."
        suite = ET.parse(f).getroot()
        entries = suite.findall("testcase")
        if len(entries) != int(suite.attrib["tests"]):
            raise ValueError(f"Incomplete report: {f}")
        for case in entries:
            outcome = next((s for s in ("failure", "error", "skipped")
                            if case.find(s) is not None), "pass")
            result[(module, case.get("classname", suite.get("name")),
                    case.attrib["name"], outcome)] += 1
    if not result:
        raise ValueError(f"No test reports: {directory}")
    return result


def preflight(root):
    paths = {k: root / ("round3-" + k) for k in NAMES}
    src = {(p / "source-sha").read_text().strip() for p in paths.values()}
    versions = {(p / "java-version").read_text() for p in paths.values()}
    manifests = {k: json.loads((p / "classes.json").read_text()) for k, p in paths.items()}
    if len(src) != 1 or len(versions) != 1:
        raise ValueError("Source commit or Java version mismatch")
    if not manifests["standard"] or any(m != manifests["standard"] for m in manifests.values()):
        raise ValueError("Core compiled class identities differ; coverage merge not permitted")
    print("Source, JDK and Core class digests match across all lanes", file=sys.stderr, flush=True)
    for p in paths.values():
        if not (p / "elapsed-seconds").is_file() or not (p / "jacoco.exec").stat().st_size:
            raise ValueError(f"Incomplete lane: {p}")
    return paths


def compare(root, paths):
    tests = {k: inventory(p) for k, p in paths.items()}
    observed = tests["standard"] + tests["acceptance"]
    a, b = tests["baseline-a"], tests["baseline-b"]
    ref_a = coverage(paths["baseline-a"] / "jacoco.xml")
    ref_b = coverage(paths["baseline-b"] / "jacoco.xml")
    merged = coverage(root / "merged/jacoco.xml")
    keys = ref_a.keys()
    if not keys or keys != ref_b.keys() or keys != merged.keys():
        raise ValueError("Coverage source-line inventories differ")
    variable = sorted(k for k in keys if ref_a[k] != ref_b[k])
    def loses(ref, current):
        return sorted(k for k in keys if any(current[k][i] < ref[k][i] for i in (0, 1)))
    losses_a = loses(ref_a, merged)
    losses_b = loses(ref_b, merged)
    stable_floor_losses = sorted(k for k in keys
                                if any(merged[k][i] < min(ref_a[k][i], ref_b[k][i])
                                       for i in (0, 1)))
    timing = {k: int((p / "elapsed-seconds").read_text()) for k, p in paths.items()}
    result = {
        "counts": {k: sum(v.values()) for k, v in tests.items()},
        "baseline_inventory_match": a == b,
        "candidate_inventory_match": observed == a == b,
        "focused_subset": not (tests["focused"] - a),
        "nonpass_cases": {k: sum(n for key,n in v.items() if key[3] != "pass") for k,v in tests.items()},
        "missing_from_candidate": sum((a-observed).values()),
        "extra_in_candidate": sum((observed-a).values()),
        "class_manifest_match": True,
        "baseline_coverage_variable_lines": variable,
        "coverage_loss_vs_baseline_a": losses_a,
        "coverage_loss_vs_baseline_b": losses_b,
        "coverage_loss_below_both_baseline_counters": stable_floor_losses,
        "strict_coverage_no_loss": not losses_a and not losses_b,
        "lane_command_seconds": timing,
        "parallel_standard_acceptance_critical_path_seconds": max(timing["standard"],timing["acceptance"]),
        "standard_acceptance_total_command_seconds": timing["standard"]+timing["acceptance"],
        "note": "Critical path excludes queue/setup/upload/merge overhead. Coverage floor compares counters, not branch identities; it is diagnostic, not a replacement for the strict gate."
    }
    print(json.dumps(result, indent=2))
    return (result["baseline_inventory_match"] and result["candidate_inventory_match"]
            and result["focused_subset"] and not any(result["nonpass_cases"].values())
            and result["strict_coverage_no_loss"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preflight", action="store_true")
    p.add_argument("root", type=Path)
    args = p.parse_args()
    paths = preflight(args.root)
    if not args.preflight:
        raise SystemExit(0 if compare(args.root, paths) else 1)
