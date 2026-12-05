#!/usr/bin/env python3
"""Run only the Windows-missing Surefire classes through the CI output adapter."""
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import ci
import ci_integration as integration

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(os.environ.get(
    "CI_RESULTS", str(ROOT.parent / "windows-surefire-probe")
)).resolve()

EXPECTED = {
    "quickfix.SessionTest": 81,
    "quickfix.SLF4JLogTest": 4,
    "quickfix.SleepycatStoreTest": 7,
    "quickfix.SocketAcceptorTest": 7,
    "quickfix.SocketInitiatorTest": 10,
    "quickfix.test.acceptance.RegularExpressionTest": 1,
    "quickfix.test.acceptance.resynch.ResynchTest": 3,
    "quickfix.test.util.ExpectedTestFailureTest": 3,
}


def main():
    ci.configure_stdout()
    integration.configure(ROOT)

    class_list = ",".join(name.rsplit(".", 1)[-1] for name in EXPECTED)
    ci.LANES["windows-probe"] = [
        (
            "bootstrap",
            ["install", "-DskipTests", "-DskipAT=true"],
        ),
        (
            "probe",
            [
                "-pl", "quickfixj-core",
                f"-Dtest={class_list}",
                "-Dsurefire.failIfNoSpecifiedTests=false",
                "-DskipAT=true",
                "surefire:test",
            ],
        ),
    ]

    result = integration.execute_lane(ROOT, "windows-probe", OUTPUT)
    report_root = ROOT / "quickfixj-core" / "target" / "surefire-reports"
    found = {}
    for path in report_root.glob("TEST-*.xml"):
        suite = ET.parse(path).getroot()
        name = suite.attrib.get("name")
        if name in EXPECTED:
            found[name] = int(suite.attrib.get("tests", "0"))

    missing = sorted(set(EXPECTED) - set(found))
    count_mismatches = {
        name: {"expected": EXPECTED[name], "actual": found.get(name)}
        for name in EXPECTED
        if found.get(name) != EXPECTED[name]
    }
    summary = {
        "status": result.get("status"),
        "error": result.get("error"),
        "counts": result.get("counts"),
        "expected_classes": len(EXPECTED),
        "found_classes": len(found),
        "missing_classes": missing,
        "count_mismatches": count_mismatches,
        "reports": found,
        "stdout_encoding": sys.stdout.encoding,
    }
    print(json.dumps(summary, indent=2, sort_keys=True), flush=True)

    if result.get("status") != "PASS":
        return 1
    if missing or count_mismatches:
        return 1
    if result.get("counts", {}).get("tests") != sum(EXPECTED.values()):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
