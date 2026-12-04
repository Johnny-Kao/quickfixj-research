#!/usr/bin/env python3
"""One-time release qualification; not part of normal Java CI or the staging patch."""
import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

PLATFORMS = ("ubuntu-latest", "macOS-15", "windows-latest")
JDKS = (8, 11, 21)
SOURCE = "feaadd98ef11e137445acc28262512168b617db1"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def unique(root, pattern):
    matches = list(root.rglob(pattern))
    if len(matches) != 1:
        raise ValueError(f"Expected one {pattern} in {root}, found {len(matches)}")
    return matches[0]


def inventory(directory, lane):
    result = load_json(unique(directory, "result.json"))
    if result["status"] != "PASS" or result["lane"] != lane:
        raise ValueError(f"Nonpassing or wrong lane: {directory}")
    if not result["stages"] or any(s["exit"] != 0 for s in result["stages"]):
        raise ValueError(f"Missing or failed Maven stage: {directory}")
    cases = Counter()
    for path in sorted(directory.rglob("TEST-*.xml")):
        rel = path.relative_to(directory)
        if rel.parts[-3:-1] != ("target", "surefire-reports"):
            raise ValueError(f"Unexpected report path: {rel}")
        module = "/".join(rel.parts[:-3]) or "."
        suite = ET.parse(path).getroot()
        entries = suite.findall("testcase")
        if len(entries) != int(suite.attrib["tests"]):
            raise ValueError(f"Incomplete report: {path}")
        for case in entries:
            state = next((s for s in ("failure", "error", "skipped")
                          if case.find(s) is not None), "pass")
            cases[(module, case.get("classname", suite.get("name")), case.attrib["name"], state)] += 1
    if not cases or sum(cases.values()) != result["counts"]["tests"]:
        raise ValueError(f"Missing or duplicate reports: {directory}")
    return cases, sum(s["seconds"] for s in result["stages"])


def coverage(root):
    report = {}
    for path in sorted(root.rglob("jacoco.xml")):
        relative = path.relative_to(root).as_posix()
        report[relative] = {
            (p.attrib["name"], f.attrib["name"], int(line.attrib["nr"])):
                tuple(int(line.attrib[k]) for k in ("ci", "cb", "mi", "mb"))
            for p in ET.parse(path).getroot().findall("package")
            for f in p.findall("sourcefile")
            for line in f.findall("line")
        }
    if not report or not any(report.values()):
        raise ValueError(f"No coverage reports: {root}")
    return report


def compare_coverage(full, split):
    baseline, candidate = coverage(full), coverage(split)
    modules = {}
    for name in sorted(baseline.keys() | candidate.keys()):
        a, b = baseline.get(name, {}), candidate.get(name, {})
        common = a.keys() & b.keys()
        losses = [k for k in sorted(common)
                  if any(b[k][i] < a[k][i] for i in (0, 1))]
        modules[name] = {"missing_lines": len(a.keys() - b.keys()),
                         "extra_lines": len(b.keys() - a.keys()),
                         "loss_lines": losses,
                         "different_counters": sum(a[k] != b[k] for k in common),
                         "no_loss": a.keys() == b.keys() and not losses and name in baseline and name in candidate}
    return {"modules": modules,
            "no_loss": all(v["no_loss"] for v in modules.values()),
            "exact": all(v["no_loss"] and not v["different_counters"] for v in modules.values())}


def qualify(full, split):
    combinations = {}
    for os_name in PLATFORMS:
        for jdk in JDKS:
            key = f"{os_name}-{jdk}"
            try:
                a, full_time = inventory(full / f"tests-{key}-full", "full")
                b, standard_time = inventory(split / f"tests-{key}-standard", "standard")
                c, acceptance_time = inventory(split / f"tests-{key}-acceptance", "acceptance")
                observed = b + c
                missing, extra = a - observed, observed - a
                nonpass = sum(n for k, n in (a + observed).items() if k[3] != "pass")
                combinations[key] = {"full_cases": sum(a.values()), "split_cases": sum(observed.values()),
                                     "missing": sum(missing.values()), "extra": sum(extra.values()),
                                     "missing_examples": list(missing.items())[:20],
                                     "extra_examples": list(extra.items())[:20],
                                     "nonpass": nonpass, "full_seconds": full_time,
                                     "split_critical_path_seconds": max(standard_time, acceptance_time),
                                     "split_total_seconds": standard_time + acceptance_time,
                                     "pass": not missing and not extra and not nonpass}
            except (OSError, ValueError, KeyError, ET.ParseError) as e:
                combinations[key] = {"pass": False, "error": str(e)}
    identities = [load_json(root / name / "identity.json") for root, name in
                  [(full, "coverage-input-full"), (split, "coverage-input-standard"),
                   (split, "coverage-input-acceptance")]]
    identity_pass = all(x == identities[0] for x in identities) and bool(identities[0]["classes"]) and identities[0]["source"] == SOURCE
    cov = compare_coverage(full / "coverage-reports", split / "coverage-reports")
    result = {"source": SOURCE, "combinations": combinations, "class_identity_pass": identity_pass,
              "coverage": cov, "inventory_pass": all(v["pass"] for v in combinations.values()),
              "note": "Same OS/JDK full-reactor command versus split candidate. Timing excludes runner scheduling, setup and merge. Coverage counter variations are reported, never silently waived."}
    result["strict_no_loss_pass"] = result["inventory_pass"] and identity_pass and cov["no_loss"]
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("full", type=Path)
    p.add_argument("split", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = qualify(args.full, args.split)
    text = json.dumps(result, indent=2)
    args.output.write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(0 if result["strict_no_loss_pass"] else 1)
