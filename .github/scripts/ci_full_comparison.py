"""Research-only clean, paired regression benchmark. Never persist modified Java sources."""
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

ROOT = ci.ROOT
OLD_TEST_REF = "6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602"
MANIFEST = ROOT / "docs/ci/full-ci-comparison-cases.json"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def historical_test_tree():
    # Only historical tests/fixtures are restored. Production code remains identical.
    paths = [p.decode("utf-8") for p in git("diff", "--name-only", "--no-renames", "-z",
                                          OLD_TEST_REF, "HEAD").split(b"\0")
             if b"/src/test/" in p]
    if not paths:
        raise RuntimeError("Historical test set difference unexpectedly empty")
    for path in paths:
        subprocess.run(["git", "restore", "--source=" + OLD_TEST_REF,
                        "--staged", "--worktree", "--", path], cwd=ROOT, check=True)
    return paths


def run_case(lane, case, folder, source_sha, old_paths):
    folder.mkdir(parents=True)
    path = ROOT / case["path"] if case else None
    original = path.read_bytes() if path else None
    changed = None
    try:
        if path:
            raw = original.decode("utf-8")
            normalized = raw.replace("\r\n", "\n")
            if normalized.count(case["before"]) != 1:
                raise RuntimeError("Nonunique case anchor: " + case["id"])
            changed = normalized.replace(case["before"], case["after"], 1)
            path.write_bytes((changed.replace("\n", "\r\n") if "\r\n" in raw
                              else changed).encode("utf-8"))
        actual = [p.decode("utf-8") for p in git("diff", "--name-only", "-z").split(b"\0") if p]
        if actual != ([case["path"]] if case else []):
            raise RuntimeError("Unexpected unstaged changes: " + repr(actual))
        # Start every case from a clean reactor; never reuse test output.
        for pattern in ("**/target/surefire-reports", "**/target/failsafe-reports"):
            for p in ROOT.glob(pattern):
                shutil.rmtree(p)
        native = "full" if lane.startswith("old-") else lane
        stages = []
        for i, (name, args) in enumerate(ci.LANES[native]):
            start = time.monotonic()
            command = ci.wrapper() + ci.COMMON + (["clean"] if i == 0 else []) + args
            with (folder / (name + ".log")).open("w", encoding="utf-8") as out:
                code = subprocess.run(command, cwd=ROOT, stdout=out,
                                      stderr=subprocess.STDOUT).returncode
            stages.append({"name": name, "exit": code, "seconds": round(time.monotonic() - start, 2)})
            if code:
                break
        totals, failures = ci.report_results(ROOT)
        for report in ci.reports(ROOT):
            dest = folder / "reports" / report.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(report, dest)
        failed_exit = any(s["exit"] != 0 for s in stages)
        if failed_exit and totals["failed"]:
            status = "DETECTED"
        elif failed_exit and totals["errors"]:
            status = "TEST_ERROR"
        elif not failed_exit and totals["tests"] > totals["skipped"] and not (
                totals["failed"] or totals["errors"]):
            status = "PASS"
        else:
            status = "INCONCLUSIVE"
        return {"case": case["id"] if case else "control", "lane": lane,
                "source_sha": source_sha, "historical_test_ref": OLD_TEST_REF if old_paths else None,
                "historical_test_paths": old_paths,
                "mutation_sha256": hashlib.sha256(changed.encode("utf-8")).hexdigest()
                                    if changed is not None else "control",
                "status": status, "counts": totals, "failures": failures, "stages": stages}
    finally:
        if path:
            path.write_bytes(original)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("lane", choices=["old-historical", "old-shared", "standard", "acceptance"])
    p.add_argument("cases")
    p.add_argument("output", type=Path)
    p.add_argument("--environment", required=True)
    p.add_argument("--shard", required=True)
    a = p.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise RuntimeError("Expected clean tracked checkout")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cases = {r["id"]: r for r in manifest}
    if len(cases) != 30 or len(manifest) != 30:
        raise RuntimeError("Expected exactly 30 distinct cases")
    source_sha = git("rev-parse", "HEAD").decode().strip()
    old_paths = historical_test_tree() if a.lane == "old-historical" else []
    rows = []
    try:
        for key in ["control", *a.cases.split(",")]:
            try:
                row = run_case(a.lane, None if key == "control" else cases[key],
                               out / key, source_sha, old_paths)
            except Exception as e:
                row = {"case": key, "lane": a.lane, "status": "INCONCLUSIVE",
                       "source_sha": source_sha, "reason": str(e)}
            row.update(environment=a.environment, shard=a.shard)
            rows.append(row)
            (out / "batch.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
            print(a.environment, a.shard, a.lane, key, row["status"], row.get("counts"), flush=True)
            if key == "control" and row["status"] != "PASS":
                break
    finally:
        if old_paths:
            subprocess.run(["git", "restore", "--source=HEAD", "--staged", "--worktree",
                            "--", *old_paths], cwd=ROOT, check=True)
    return 0 if len(rows) == len(a.cases.split(",")) + 1 else 1


if __name__ == "__main__":
    sys.exit(main())
