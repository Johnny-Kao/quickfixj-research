"""Lifecycle-preserving V4 pilot: only skip Surefire tests in omitted leaf modules."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import selective_module_policy as v4
from selective_v4_ab import CASES, load_ci, report_rows

BASE_CASES = ["base-test-green", "base-test-red"]
MESSAGE_CASES = ["message-test-green", "message-test-red"]
OS = ["ubuntu-latest", "macOS-15", "windows-latest"]
JDK = [8, 11, 21]
LANES = [("full", "standard"), ("full", "acceptance"), ("selective", "standard")]


def jobs():
    for cid in BASE_CASES + MESSAGE_CASES:
        for os_name in (OS if cid in BASE_CASES else ["ubuntu-latest"]):
            for jdk in (JDK if cid in BASE_CASES else [21]):
                for policy, lane in LANES:
                    yield (cid, os_name, jdk, policy, lane)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def overlay(pom):
    """Change exactly one project property; validate XML structure after removal."""
    raw = pom.read_bytes()
    model = ET.fromstring(raw)
    ns = v4.NS
    props = model.find("m:properties", ns)
    if model.findall(".//m:skipTests", ns):
        raise ValueError("existing skipTests setting")
    # These are audited leaf POMs with tab-indented top-level sections.
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    if props is None:
        anchor = eol + b"\t<dependencies>"
        insertion = (eol + b"\t<properties>" + eol +
                     b"\t\t<skipTests>true</skipTests>" + eol +
                     b"\t</properties>" + eol + b"\t<dependencies>")
    else:
        anchor = eol + b"\t<properties>"
        insertion = anchor + eol + b"\t\t<skipTests>true</skipTests>"
    if raw.count(anchor) != 1:
        raise ValueError("ambiguous root POM insertion point")
    modified = raw.replace(anchor, insertion, 1)
    check = ET.fromstring(modified)
    new_props = check.find("m:properties", ns)
    skip = new_props.find("m:skipTests", ns)
    if skip is None or skip.text != "true":
        raise ValueError("overlay did not set root property")
    new_props.remove(skip)
    if props is None:
        check.remove(new_props)
    def signature(e):
        return (e.tag, tuple(sorted(e.attrib.items())), (e.text or "").strip(),
                tuple(signature(x) for x in e))
    if signature(check) != signature(model):
        raise ValueError("overlay changed unrelated XML")
    return raw, modified


def execute(a):
    c = CASES[a.case]
    root, out = a.source.resolve(), a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    r = dict(case=a.case, os=a.os, jdk=a.jdk, policy=a.policy, lane=a.lane,
             source=c["sha"], status="INCONCLUSIVE", rows=[], overlay=[])
    saved = {}
    try:
        if (a.case, a.os, a.jdk, a.policy, a.lane) not in set(jobs()):
            raise ValueError("unexpected job")
        head = v4.git(root, "rev-parse", "HEAD").decode().strip()
        if head != c["sha"] or v4.git(root, "status", "--porcelain").strip():
            raise ValueError("unexpected source checkout")
        r["java"] = subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT,
                                            text=True)
        inventory, owner = v4.read_inventory(root)
        plan = v4.classify(v4.verify_refs(root, v4.BASELINE, head), inventory, owner)
        r["plan"] = plan
        if (plan["mode"] != "module-stage-candidate" or plan["acceptance_required"] or
                plan["standard_test_modules"] != [c["module"]]):
            raise ValueError("plan does not match test-only candidate")
        modules = inventory["modules"]
        selected = modules[c["module"]]["path"]
        test_modules = {name for name, data in modules.items() if data["test_java_sources"]}
        if test_modules != {"quickfixj-base", "quickfixj-core", "quickfixj-messages-all"}:
            raise ValueError("test module inventory changed")
        r["selected_path"] = selected
        if a.policy == "selective":
            for name in sorted(test_modules - {c["module"]}):
                pom = root / modules[name]["path"] / "pom.xml"
                raw, modified = overlay(pom)
                saved[pom] = raw
                pom.write_bytes(modified)
                r["overlay"].append(dict(path=pom.relative_to(root).as_posix(),
                                         before=sha(raw), after=sha(modified)))
        # Native lifecycle, same flags and same Maven adapter as Full.
        ci = load_ci(root)
        code = ci.run_lane(a.lane, out)
        r["exit"] = code
        r["rows"] = report_rows(root)
        stages = json.loads((out / "stages.json").read_text())
        r["maven_seconds"] = sum(s["seconds"] for s in stages)
        failures = [row for row in r["rows"] if row[3] in ("failure", "error")]
        expected = [row for row in failures if row[1] == c["cls"] and
                    row[2].split("[", 1)[0] == c["method"] and row[3] == "failure"]
        if a.policy == "selective" and any(row[0] != selected for row in r["rows"]):
            raise ValueError("unselected test reports exist")
        if code == 0 and not failures and any(row[3] == "passed" for row in r["rows"]):
            r["status"] = "PASS"
        elif code and expected and len(expected) == len(failures):
            r["status"] = "EXPECTED_FAILURE"
        elif code and failures:
            r["status"] = "TEST_FAILURE"
        r["expected_match"] = bool(expected)
    except Exception as exc:
        r["diagnostic"] = repr(exc)
        print(r["diagnostic"], file=sys.stderr)
    finally:
        for pom, raw in saved.items():
            pom.write_bytes(raw)
        r["elapsed_seconds"] = round(time.monotonic() - start, 2)
        (out / "result.json").write_text(json.dumps(r, indent=2)+"\n")
    print(a.case, a.os, a.jdk, a.policy, a.lane, r["status"], len(r["rows"]),
          r.get("maven_seconds"), flush=True)
    return int(r["status"] == "INCONCLUSIVE")


def audit(folder):
    records, errors, comparisons = {}, [], []
    for f in folder.rglob("result.json"):
        r = json.loads(f.read_text())
        k = (r["case"], r["os"], r["jdk"], r["policy"], r["lane"])
        if k in records:
            errors.append([k, "duplicate report"])
        records[k] = r
    expected_jobs = set(jobs())
    for k in sorted(expected_jobs - records.keys()):
        errors.append([k, "missing evidence"])
    for k in sorted(records.keys() - expected_jobs):
        errors.append([k, "unexpected evidence"])
    for key in sorted({k[:3] for k in expected_jobs}):
        cid, os_name, jdk = key
        c = CASES[cid]
        keys = [key + p for p in LANES]
        if any(k not in records for k in keys):
            continue
        full, acceptance, sel = [records[k] for k in keys]
        want = "EXPECTED_FAILURE" if c["red"] else "PASS"
        ok = True
        def fail(reason):
            nonlocal ok
            ok = False
            errors.append([key, reason])
        if any(r["source"] != c["sha"] for r in (full, acceptance, sel)):
            fail("source mismatch")
        if full["status"] != want or sel["status"] != want or acceptance["status"] != "PASS":
            fail(["outcome", full["status"], sel["status"], acceptance["status"], want])
        if full.get("java") != sel.get("java") or full.get("java") != acceptance.get("java"):
            fail("Java runtime mismatch")
        if len(sel.get("overlay", [])) != 2 or full.get("overlay") or acceptance.get("overlay"):
            fail("overlay evidence mismatch")
        full_rows = [row for row in full["rows"] if row[0] == sel.get("selected_path")]
        if not full_rows or Counter(map(tuple, full_rows)) != Counter(map(tuple, sel["rows"])):
            fail("selected module test inventory/outcome mismatch")
        full_seconds = full.get("maven_seconds", 0) + acceptance.get("maven_seconds", 0)
        sel_seconds = sel.get("maven_seconds", 0)
        comparisons.append(dict(case=cid, os=os_name, jdk=jdk, accepted=ok,
                                full_standard=full["status"], full_acceptance=acceptance["status"],
                                selective_standard=sel["status"], selected_tests=len(sel["rows"]),
                                full_tests=len(full["rows"]), full_maven_seconds=full_seconds,
                                selective_maven_seconds=sel_seconds,
                                reduction_pct=round(100*(1-sel_seconds/full_seconds),2)
                                if ok and full_seconds else None))
    data = dict(expected_jobs=len(expected_jobs), received=len(records),
                comparisons=comparisons, errors=errors,
                note="Stage seconds, not billed runner minutes. Coverage aggregation not verified.")
    print(json.dumps(data, indent=2))
    (folder / "audit.json").write_text(json.dumps(data, indent=2)+"\n")
    return int(bool(errors))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--case", choices=BASE_CASES + MESSAGE_CASES)
    p.add_argument("--os", choices=OS)
    p.add_argument("--jdk", type=int, choices=JDK)
    p.add_argument("--policy", choices=("full", "selective"))
    p.add_argument("--lane", choices=("standard", "acceptance"))
    p.add_argument("--source", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--audit", action="store_true")
    a = p.parse_args()
    sys.exit(audit(a.output) if a.audit else execute(a))
