"""Audit native-full capacity pilot against the promoted split baseline."""
import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def read_lane(folder, lane):
    result = json.loads((folder / "ci-results/result.json").read_text(encoding="utf-8"))
    assert result["lane"] == lane and result["status"] == "PASS", folder
    assert result["stages"] and all(s["exit"] == 0 for s in result["stages"]), folder
    rows = Counter()
    for path in sorted(folder.glob("**/target/surefire-reports/TEST-*.xml")):
        relative = path.relative_to(folder).parts
        module = "/".join(relative[:relative.index("target")])
        root = ET.parse(path).getroot()
        tests = root.findall("testcase")
        assert len(tests) == int(root.attrib["tests"]), path
        for test in tests:
            outcome = next((s for s in ("failure", "error", "skipped")
                            if test.find(s) is not None), "passed")
            rows[(module, test.get("classname", ""), test.attrib["name"], outcome)] += 1
    assert rows and sum(rows.values()) == result["counts"]["tests"], folder
    assert not any(row[3] != "passed" for row in rows), folder
    assert result["counts"]["passed"] == sum(rows.values()), folder
    seconds = sum(s["seconds"] for s in result["stages"])
    assert seconds > 0
    return rows, seconds


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    results, errors = [], []
    for os_name in ("macOS-15", "windows-latest"):
        for jdk in (8, 11, 21):
            name = f"tests-{os_name}-{jdk}-"
            try:
                standard, s = read_lane(a.baseline / (name + "standard"), "standard")
                acceptance, t = read_lane(a.baseline / (name + "acceptance"), "acceptance")
                native, n = read_lane(a.candidate / (name + "full"), "full")
                expected = standard + acceptance
                missing, extra = expected - native, native - expected
                if missing or extra:
                    errors.append(dict(os=os_name, jdk=jdk, missing=list(missing.items()),
                                       extra=list(extra.items())))
                results.append(dict(os=os_name, jdk=jdk,
                                    matched=not missing and not extra,
                                    expected_tests=sum(expected.values()),
                                    native_tests=sum(native.values()),
                                    standard_seconds=s, acceptance_seconds=t,
                                    split_total_seconds=round(s+t,2),
                                    split_critical_seconds=max(s,t),
                                    native_seconds=n,
                                    work_reduction_pct=round(100*(1-n/(s+t)),2)))
            except Exception as e:
                errors.append(dict(os=os_name, jdk=jdk, error=repr(e)))
    report = dict(baseline_run=48552569065, baseline_sha="fdc949549b8f08483a3eb3b83155fab99f76dd57",
                  scope="macOS/Windows native Full, Linux split unchanged by design",
                  results=results, errors=errors,
                  note="Historical split comparison: Maven stage seconds; not matched runner load, billed cost or workflow wall time. No coverage equivalence or new Linux execution in this pilot.")
    a.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))
    return int(bool(errors) or len(results)!=6)


if __name__ == "__main__":
    raise SystemExit(main())
