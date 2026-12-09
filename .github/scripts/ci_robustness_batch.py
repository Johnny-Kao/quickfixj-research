"""Research-only, isolated, batched listener regression screening."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import ci
import selective_ci

ROOT = ci.ROOT
SOURCE = Path("quickfixj-core/src/main/java/quickfix/ListenerSupport.java")
MUTATIONS = {
    "control": None,
    "onConnect": ('            for (Object listener : listeners) {',
                  '            if ("onConnect".equals(method.getName())) return null;\n            for (Object listener : listeners) {'),
    "onDisconnect": ('            for (Object listener : listeners) {',
                     '            if ("onDisconnect".equals(method.getName())) return null;\n            for (Object listener : listeners) {'),
    "onReset": ('            for (Object listener : listeners) {',
                '            if ("onReset".equals(method.getName())) return null;\n            for (Object listener : listeners) {'),
    "onLogon": ('            for (Object listener : listeners) {',
                '            if ("onLogon".equals(method.getName())) return null;\n            for (Object listener : listeners) {'),
    "remove_noop": ('        listeners.remove(listener);', '        // mutation: removal omitted'),
    "add_duplicate": ('        listeners.add(listener);', '        listeners.add(listener);\n        listeners.add(listener);'),
    "first_only": ('                method.invoke(listener, args);', '                method.invoke(listener, args);\n                break;'),
}

def mutate(source, case):
    edit = MUTATIONS[case]
    if edit is None:
        return source
    before, after = edit
    if source.count(before) != 1:
        raise ValueError("Mutation anchor not unique: " + case)
    return source.replace(before, after, 1)

def run_steps(steps, folder):
    records = []
    for name, args in steps:
        start = time.monotonic()
        with (folder / (name + ".log")).open("w", encoding="utf-8") as out:
            code = subprocess.run(ci.wrapper() + args, cwd=ROOT, stdout=out,
                                  stderr=subprocess.STDOUT).returncode
        records.append({"name": name, "exit": code, "seconds": round(time.monotonic()-start, 2)})
        if code:
            break
    return records

def clear_reports():
    for pattern in ("**/target/surefire-reports", "**/target/failsafe-reports"):
        for p in ROOT.glob(pattern):
            shutil.rmtree(p)
    # Force this changed source to be recompiled; retain unaffected generated outputs.
    for p in (ROOT / "quickfixj-core/target/classes/quickfix").glob("ListenerSupport*.class"):
        p.unlink()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("lane", choices=["old", "standard", "acceptance", "selected"])
    p.add_argument("cases", help="comma-separated mutation IDs")
    p.add_argument("output", type=Path)
    p.add_argument("--environment", required=True)
    a = p.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    src = ROOT / SOURCE
    original = src.read_bytes()
    if subprocess.check_output(["git","diff","--name-only"],cwd=ROOT).strip():
        raise RuntimeError("Expected clean tracked checkout")
    source_sha = subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    results = []
    try:
        for case in a.cases.split(","):
            folder = out / case
            folder.mkdir()
            clear_reports()
            changed = mutate(original.decode("utf-8"), case).encode("utf-8")
            src.write_bytes(changed)
            paths = subprocess.check_output(["git","diff","--name-only"],cwd=ROOT,text=True).splitlines()
            expected = [] if case == "control" else [SOURCE.as_posix()]
            if paths != expected:
                raise RuntimeError(f"Unexpected tracked changes: {paths}")
            plan = selective_ci.resolve(paths or [SOURCE.as_posix()], ROOT)
            if plan["mode"] != "core-tests":
                raise RuntimeError("Mapping unexpectedly failed closed")
            if a.lane == "selected":
                common = ["-B","-V","-Dmaven.javadoc.skip=true","-PskipBundlePlugin,minimal-fix-latest"]
                tests = ",".join(plan["selected_tests"])
                steps = [("build",common+["clean","install","-DskipTests","-DskipAT=true"]),
                         ("selected",common+["-pl","quickfixj-core","-Dtest="+tests,
                          "-Dsurefire.failIfNoSpecifiedTests=true","jacoco:prepare-agent","surefire:test","jacoco:report"])]
            else:
                native = "full" if a.lane == "old" else a.lane
                steps = [(name,ci.COMMON+(["clean"] if i == 0 else [])+args)
                         for i,(name,args) in enumerate(ci.LANES[native])]
            records = run_steps(steps, folder)
            totals, failures = ci.report_results(ROOT)
            report_files = list(ci.reports(ROOT))
            for f in report_files:
                dest = folder / "reports" / f.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f,dest)
            if a.lane == "selected":
                seen = {f.stem.removeprefix("TEST-").rsplit(".",1)[-1] for f in report_files
                        if "quickfixj-core" in f.parts}
                exact = set(plan["selected_tests"]) == seen
            else:
                exact = True
            failed = bool(totals["failed"] or totals["errors"])
            status = ("TEST_FAILED" if failed else "PASS" if records and
                      all(x["exit"] == 0 for x in records) and
                      totals["tests"] > totals["skipped"] and exact else "INCONCLUSIVE")
            # A selected compilation failure, missing tests, or non-test exit is not a mutation kill.
            if not exact or (failed and not any(x["exit"] != 0 for x in records)):
                status = "INCONCLUSIVE"
            result = {"case":case,"lane":a.lane,"environment":a.environment,"status":status,
                      "source_sha":source_sha,"mutation_sha256":hashlib.sha256(changed).hexdigest(),
                      "counts":totals,"failures":failures,"stages":records,"plan":plan,
                      "control_forced_mapping":case=="control","incremental_screening":False}
            results.append(result)
            (folder/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
            print(case,a.lane,status,totals,flush=True)
            src.write_bytes(original)
    finally:
        src.write_bytes(original)
        (out/"batch.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    return int(any(r["status"]=="INCONCLUSIVE" or
                   (r["case"]=="control" and r["status"]!="PASS") for r in results))

if __name__ == "__main__":
    sys.exit(main())
