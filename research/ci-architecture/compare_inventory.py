#!/usr/bin/env python3
"""Compare named Surefire case inventories, including duplicate multiplicities and outcomes."""
import argparse
import json
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET
import tempfile


def inventory(root, core_only=False):
    cases = Counter()
    reports = 0
    for path in sorted(Path(root).rglob("TEST-*.xml")):
        if core_only and "quickfixj-core" not in path.parts:
            continue
        suite = ET.parse(path).getroot()
        if suite.tag != "testsuite":
            raise ValueError(f"Unexpected report root: {path}")
        entries = suite.findall("testcase")
        if len(entries) != int(suite.attrib["tests"]):
            raise ValueError(f"Inconsistent testcase count: {path}")
        reports += 1
        for case in entries:
            state = next((s for s in ("error", "failure", "skipped")
                          if case.find(s) is not None), "pass")
            cases[(case.get("classname", suite.get("name", "")),
                   case.attrib["name"], state)] += 1
    if not reports or not cases:
        raise ValueError(f"No matching test reports: {root}")
    return cases


def compare(reference, observed, allow_subset=False):
    missing = reference - observed
    extra = observed - reference
    nonpass = sum(n for key, n in observed.items() if key[2] in ("error", "failure"))
    return {
        "reference_cases": sum(reference.values()),
        "observed_cases": sum(observed.values()),
        "missing_cases": sum(missing.values()),
        "unexpected_cases": sum(extra.values()),
        "observed_failures_or_errors": nonpass,
        "missing": [{"case": k, "count": n} for k, n in sorted(missing.items())],
        "unexpected": [{"case": k, "count": n} for k, n in sorted(extra.items())],
        "pass": not extra and not nonpass and (allow_subset or not missing),
        "subset_only": allow_subset,
    }


def self_test():
    a = Counter({("A", "test", "pass"): 2, ("B", "test", "pass"): 1})
    b = Counter({("A", "test", "pass"): 2})
    assert compare(a, a)["pass"]
    assert not compare(a, b)["pass"]
    assert compare(a, b, True)["pass"]
    assert not compare(a, a + b)["pass"]
    assert not compare(a, Counter({("A", "test", "failure"): 2,
                                   ("B", "test", "pass"): 1}))["pass"]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "quickfixj-core" / "target" / "surefire-reports"
        p.mkdir(parents=True)
        (p / "TEST-A.xml").write_text(
            '<testsuite name="A" tests="2"><testcase classname="A" name="test"/>'
            '<testcase classname="A" name="test"/></testsuite>')
        assert inventory(d, True) == b
        try:
            inventory(Path(d) / "absent")
        except ValueError:
            pass
        else:
            raise AssertionError("Missing reports accepted")
    print("7 inventory comparison checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--reference")
    parser.add_argument("--shard", action="append", default=[])
    parser.add_argument("--subset", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        if not args.reference or not args.shard:
            parser.error("--reference and at least one --shard are required")
        reference = inventory(args.reference, core_only=True)
        observed = Counter()
        for shard in args.shard:
            observed.update(inventory(shard))
        result = compare(reference, observed, args.subset)
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["pass"] else 1)
