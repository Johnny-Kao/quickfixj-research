#!/usr/bin/env python3
"""Research-only audit; compare split lanes with the previously verified per-OS JDK21 inventory."""
import json
import sys
from pathlib import Path
from native_experiment import cases, SOURCE

def audit(evidence, refs):
    results = {}
    for os_name in ("ubuntu-latest", "macOS-15", "windows-latest"):
        reference = refs / ("native-" + os_name + "-baseline")
        ref = cases(reference, ["full"])
        for java in (8, 11, 21):
            key = f"{os_name}-{java}"
            try:
                standard = evidence / ("matrix-" + key + "-standard")
                acceptance = evidence / ("matrix-" + key + "-acceptance")
                paths = [standard, acceptance]
                for p in paths + [reference]:
                    if (p / "source-sha.txt").read_text().strip() != SOURCE:
                        raise ValueError("Source mismatch")
                    timing = json.loads((p / "timing.json").read_text())
                    if not timing or any(v["exit"] != 0 for v in timing.values()):
                        raise ValueError("Unsuccessful command")
                versions = [(p / "java-version.log").read_text().strip() for p in paths]
                if versions[0] != versions[1]:
                    raise ValueError("Different Java versions")
                manifests = [json.loads((p / "classes.json").read_text()) for p in paths]
                if not manifests[0] or manifests[0] != manifests[1]:
                    raise ValueError("Different Core class identities")
                current = cases(standard, ["standard"]) + cases(acceptance, ["acceptance"])
                missing, extra = ref - current, current - ref
                nonpass = sum(n for k, n in current.items() if k[3] != "pass")
                times = [sum(v["seconds"] for v in json.loads((p / "timing.json").read_text()).values())
                         for p in paths]
                results[key] = {
                    "reference_java": 21, "reference_cases": sum(ref.values()),
                    "candidate_cases": sum(current.values()), "missing": sum(missing.values()),
                    "extra": sum(extra.values()), "nonpass": nonpass,
                    "missing_examples": list(missing.items())[:20],
                    "extra_examples": list(extra.items())[:20],
                    "class_identity_match": True, "lane_command_seconds": times,
                    "critical_path_seconds": max(times),
                    "pass": not missing and not extra and not nonpass,
                }
            except (OSError, ValueError, KeyError) as e:
                results[key] = {"pass": False, "error": str(e)}
    return {"reference": "Per-platform original JDK21 baseline; not a fresh original baseline on JDK8 or 11.",
            "coverage": "Individual execution data and reports retained; this audit does not assert merged coverage equivalence.",
            "combinations": results, "pass": all(v["pass"] for v in results.values())}

if __name__ == "__main__":
    report = audit(Path(sys.argv[1]), Path(sys.argv[2]))
    rendered = json.dumps(report, indent=2)
    Path(sys.argv[3]).write_text(rendered)
    print(rendered)
    raise SystemExit(0 if report["pass"] else 1)
