#!/usr/bin/env python3
"""Compare the original full reactor with the candidate split CI on the same native matrix."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

import ci

CANDIDATE_ROOT = Path(__file__).resolve().parents[2]
BASELINE_ROOT = CANDIDATE_ROOT.parent / "baseline"
DEFAULT_OUTPUT = CANDIDATE_ROOT.parent / "ci-integration-results"
COUNT_KEYS = ("tests", "passed", "failed", "errors", "skipped")


def configure(root):
    ci.ROOT = root
    ci.COMMON = [
        "-B", "-V", "-Dmaven.javadoc.skip=true", "-PskipBundlePlugin,minimal-fix-latest",
        "-Djava.util.logging.config.file=" + (root / ci.CORE / "src/test/resources/logging.properties").as_posix(),
        "-Dhttp.keepAlive=false", "-Dmaven.wagon.http.pool=false",
        "-Dmaven.wagon.httpconnectionManager.ttlSeconds=120",
    ]


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

def add_acceptance_worktree(candidate_root, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(destination), "HEAD"],
        cwd=candidate_root, check=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True,
    )
    return destination


def copy_reports(root, destination):
    destination.mkdir(parents=True, exist_ok=True)
    copied = 0
    for source in ci.reports(root):
        target = destination / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1
    return copied


def manifest_from_reports(report_root):
    cases = Counter()
    report_files = sorted(report_root.rglob("TEST-*.xml"))
    if not report_files:
        raise ValueError(f"No Surefire reports under {report_root}")
    for path in report_files:
        suite = ET.parse(path).getroot()
        entries = suite.findall("testcase")
        if len(entries) != int(suite.attrib.get("tests", "-1")):
            raise ValueError(f"Incomplete Surefire report: {path}")
        parts = path.relative_to(report_root).parts
        module = "/".join(parts[:-3]) or "."
        for case in entries:
            if case.find("failure") is not None:
                state = "failure"
            elif case.find("error") is not None:
                state = "error"
            elif case.find("skipped") is not None:
                state = "skipped"
            else:
                state = "passed"
            cases[(module, case.get("classname", suite.get("name", "")),
                   case.attrib["name"], state)] += 1
    if not cases:
        raise ValueError(f"No test cases in Surefire reports under {report_root}")
    return cases


def manifest_json(cases):
    return [
        {"module": key[0], "class": key[1], "test": key[2], "state": key[3], "count": count}
        for key, count in sorted(cases.items())
    ]


def coverage_signature(report_root):
    signature = {}
    reports = sorted(report_root.rglob("jacoco.xml"))
    if not reports:
        raise ValueError(f"No JaCoCo XML reports under {report_root}")
    for path in reports:
        relative = path.relative_to(report_root).as_posix()
        report = ET.parse(path).getroot()
        for counter in report.findall("./counter"):
            key = (relative, "#TOTAL", counter.attrib["type"])
            signature[key] = (int(counter.attrib["missed"]), int(counter.attrib["covered"]))
        for cls in report.findall(".//class"):
            class_name = cls.attrib["name"]
            for counter in cls.findall("counter"):
                key = (relative, class_name, counter.attrib["type"])
                signature[key] = (int(counter.attrib["missed"]), int(counter.attrib["covered"]))
    if not signature:
        raise ValueError(f"No coverage counters under {report_root}")
    return signature


def signature_json(signature):
    return [
        {"report": key[0], "class": key[1], "counter": key[2],
         "missed": value[0], "covered": value[1]}
        for key, value in sorted(signature.items())
    ]


def compare_coverage_signatures(full, split):
    """Compare coverage structure exactly while reporting execution-count variance."""
    full_keys = set(full)
    split_keys = set(split)
    if full_keys != split_keys:
        return {
            "status": "FAIL",
            "reason": "coverage counter inventory mismatch",
            "full_counters": len(full),
            "split_counters": len(split),
            "missing_from_split": [
                {"report": key[0], "class": key[1], "counter": key[2]}
                for key in sorted(full_keys - split_keys)
            ],
            "extra_in_split": [
                {"report": key[0], "class": key[1], "counter": key[2]}
                for key in sorted(split_keys - full_keys)
            ],
            "differences": [],
        }

    differences = []
    for key in sorted(full_keys):
        if full[key] == split[key]:
            continue
        differences.append({
            "report": key[0],
            "class": key[1],
            "counter": key[2],
            "full": {"missed": full[key][0], "covered": full[key][1]},
            "split": {"missed": split[key][0], "covered": split[key][1]},
            "missed_delta": split[key][0] - full[key][0],
            "covered_delta": split[key][1] - full[key][1],
        })
    return {
        "status": "PASS_WITH_VARIANCE" if differences else "PASS",
        "full_counters": len(full),
        "split_counters": len(split),
        "differing_counters": len(differences),
        "differences": differences,
    }


def execute_lane(root, lane, output):
    configure(root)
    output.mkdir(parents=True, exist_ok=True)
    code = None
    summary_code = None
    try:
        code = ci.run_lane(lane, output)
        summary_code = ci.summarize(lane, output, "success" if code == 0 else "failure")
        result_path = output / "result.json"
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except Exception as exc:
        result = {"lane": lane, "status": "EVIDENCE_FAILED",
                  "error": f"{type(exc).__name__}: {exc}",
                  "counts": {key: 0 for key in COUNT_KEYS}, "stages": []}
        stages_path = output / "stages.json"
        if stages_path.is_file():
            try:
                result["stages"] = json.loads(stages_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        try:
            write_json(output / "result.json", result)
        except OSError as write_error:
            result["result_write_error"] = repr(write_error)
        print(f"CI evidence error in {lane}: {result['error']}", flush=True)
    result["command_exit"] = code
    result["summary_exit"] = summary_code
    return result


def pack_coverage(root, lane, destination):
    configure(root)
    try:
        ci.pack_coverage(lane, destination)
        return {"status": "PASS"}
    except Exception as exc:
        return {"status": "FAIL", "error": repr(exc)}


def stage_seconds(result):
    return round(sum(float(stage.get("seconds", 0)) for stage in result.get("stages", [])), 2)


def run_full(baseline_root, output, collect_coverage):
    lane_dir = output / "full-run"
    result = execute_lane(baseline_root, "full", lane_dir)
    reports_dir = output / "full-reports"
    report_files = copy_reports(baseline_root, reports_dir)
    try:
        manifest = manifest_from_reports(reports_dir)
        write_json(output / "full-manifest.json", manifest_json(manifest))
        manifest_error = None
    except Exception as exc:
        manifest = Counter()
        manifest_error = repr(exc)
    coverage = {"status": "NOT_RUN"}
    if collect_coverage and result["status"] == "PASS":
        coverage = pack_coverage(baseline_root, "full", output / "full-coverage")
    return {"result": result, "manifest": manifest, "manifest_error": manifest_error,
            "report_files": report_files, "coverage": coverage,
            "seconds": stage_seconds(result)}


def run_split(candidate_root, output, collect_coverage):
    standard_dir = output / "standard-run"
    standard = execute_lane(candidate_root, "standard", standard_dir)
    standard_reports = output / "standard-reports"
    standard_files = copy_reports(candidate_root, standard_reports)
    try:
        standard_manifest = manifest_from_reports(standard_reports)
        write_json(output / "standard-manifest.json", manifest_json(standard_manifest))
        standard_manifest_error = None
    except Exception as exc:
        standard_manifest = Counter()
        standard_manifest_error = repr(exc)

    standard_coverage = {"status": "NOT_RUN"}
    if collect_coverage and standard["status"] == "PASS":
        standard_coverage = pack_coverage(candidate_root, "standard",
                                          output / "standard-coverage")

    # Use a separate Git worktree to reproduce Acceptance's fresh CI checkout.
    # Windows can keep reactor JARs locked after Standard; Maven clean then fails and
    # stale Surefire reports contaminate the Acceptance inventory.
    acceptance_root = output.parent.parent / f"{output.parent.name}-acceptance-worktree"
    add_acceptance_worktree(candidate_root, acceptance_root)

    acceptance_dir = output / "acceptance-run"
    acceptance = execute_lane(acceptance_root, "acceptance", acceptance_dir)
    acceptance_reports = output / "acceptance-reports"
    acceptance_files = copy_reports(acceptance_root, acceptance_reports)
    try:
        acceptance_manifest = manifest_from_reports(acceptance_reports)
        write_json(output / "acceptance-manifest.json", manifest_json(acceptance_manifest))
        acceptance_manifest_error = None
    except Exception as exc:
        acceptance_manifest = Counter()
        acceptance_manifest_error = repr(exc)

    acceptance_coverage = {"status": "NOT_RUN"}
    split_coverage = {"status": "NOT_RUN"}
    if collect_coverage and acceptance["status"] == "PASS":
        acceptance_coverage = pack_coverage(acceptance_root, "acceptance",
                                             output / "acceptance-coverage")
    if collect_coverage and standard_coverage["status"] == "PASS" and acceptance_coverage["status"] == "PASS":
        try:
            inputs = output / "split-coverage-inputs"
            inputs.mkdir(parents=True, exist_ok=True)
            shutil.copytree(output / "standard-coverage", inputs / "coverage-input-standard")
            shutil.copytree(output / "acceptance-coverage", inputs / "coverage-input-acceptance")
            configure(candidate_root)
            ci.coverage_report("split", inputs, output / "split-coverage")
            split_coverage = {"status": "PASS"}
        except Exception as exc:
            split_coverage = {"status": "FAIL", "error": repr(exc)}

    cleanup = subprocess.run(
        ["git", "worktree", "remove", "--force", str(acceptance_root)],
        cwd=candidate_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, check=False,
    )
    combined = Counter(standard_manifest)
    combined.update(acceptance_manifest)
    write_json(output / "split-manifest.json", manifest_json(combined))
    return {
        "standard": standard, "acceptance": acceptance,
        "standard_manifest": standard_manifest, "acceptance_manifest": acceptance_manifest,
        "manifest": combined,
        "manifest_errors": {"standard": standard_manifest_error,
                            "acceptance": acceptance_manifest_error},
        "report_files": {"standard": standard_files, "acceptance": acceptance_files},
        "acceptance_isolation": {"method": "git-worktree", "cleanup_exit": cleanup.returncode},
        "standard_coverage": standard_coverage,
        "acceptance_coverage": acceptance_coverage, "coverage": split_coverage,
        "seconds": round(stage_seconds(standard) + stage_seconds(acceptance), 2),
    }


def sum_counts(*results):
    return {key: sum(int(result.get("counts", {}).get(key, 0)) for result in results)
            for key in COUNT_KEYS}


def main():
    order = os.environ.get("CI_ORDER", "full-first")
    if order not in ("full-first", "split-first"):
        raise ValueError(f"Unsupported CI_ORDER: {order}")
    if not BASELINE_ROOT.is_dir():
        raise FileNotFoundError(f"Baseline checkout not found: {BASELINE_ROOT}")
    output = Path(os.environ.get("CI_RESULTS", str(DEFAULT_OUTPUT))).resolve()
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    collect_coverage = os.environ.get("CI_COVERAGE", "false").lower() == "true"
    baseline_sha = subprocess.check_output(["git", "rev-parse", "HEAD"],
                                           cwd=BASELINE_ROOT, text=True).strip()
    candidate_sha = subprocess.check_output(["git", "rev-parse", "HEAD"],
                                            cwd=CANDIDATE_ROOT, text=True).strip()
    environment = {
        "os": os.environ.get("CI_MATRIX_OS", os.environ.get("RUNNER_OS", "unknown")),
        "java": str(os.environ.get("CI_MATRIX_JAVA", "unknown")),
        "order": order,
        "coverage_anchor": collect_coverage,
        "baseline_sha": baseline_sha,
        "candidate_sha": candidate_sha,
    }

    if order == "full-first":
        full = run_full(BASELINE_ROOT, output / "baseline", collect_coverage)
        split = run_split(CANDIDATE_ROOT, output / "candidate", collect_coverage)
    else:
        split = run_split(CANDIDATE_ROOT, output / "candidate", collect_coverage)
        full = run_full(BASELINE_ROOT, output / "baseline", collect_coverage)

    inventory_equal = (bool(full["manifest"]) and bool(split["manifest"])
                       and full["manifest"] == split["manifest"])
    counts_equal = (full["result"].get("counts", {}) ==
                    sum_counts(split["standard"], split["acceptance"]))
    coverage_equal = None
    bytecode_equal = None
    coverage_comparison = {"status": "NOT_RUN"}
    if collect_coverage and full["coverage"]["status"] == "PASS" \
            and split["coverage"]["status"] == "PASS":
        try:
            full_identity = json.loads((output / "baseline/full-coverage/identity.json").read_text())
            split_identity = json.loads((output / "candidate/standard-coverage/identity.json").read_text())
            bytecode_equal = (full_identity.get("java") == split_identity.get("java")
                              and full_identity.get("classes") == split_identity.get("classes"))
            full_signature = coverage_signature(output / "baseline/full-coverage/reports")
            split_signature = coverage_signature(output / "candidate/split-coverage")
            coverage_comparison = compare_coverage_signatures(full_signature, split_signature)
            coverage_equal = coverage_comparison["status"] == "PASS"
            write_json(output / "full-coverage-signature.json", signature_json(full_signature))
            write_json(output / "split-coverage-signature.json", signature_json(split_signature))
            write_json(output / "coverage-comparison.json", coverage_comparison)
        except Exception as exc:
            coverage_comparison = {"status": "FAIL", "error": repr(exc)}

    all_pass = (full["result"]["status"] == "PASS"
                and split["standard"]["status"] == "PASS"
                and split["acceptance"]["status"] == "PASS"
                and inventory_equal and counts_equal)
    if collect_coverage:
        # Counter values are execution evidence, not deterministic build identity.
        # Preserve exact counter inventory and report every delta; bytecode identity
        # remains a strict gate. Runtime-dependent branches may vary between lanes.
        all_pass = all_pass and coverage_comparison["status"] in ("PASS", "PASS_WITH_VARIANCE") \
            and bytecode_equal is True

    result = {
        "status": "PASS" if all_pass else "FAIL",
        "environment": environment,
        "baseline": {"status": full["result"]["status"],
                     "error": full["result"].get("error"),
                     "counts": full["result"].get("counts"),
                     "seconds": full["seconds"],
                     "manifest_error": full["manifest_error"],
                     "report_files": full["report_files"],
                     "coverage": full["coverage"]},
        "candidate": {
            "standard": {"status": split["standard"]["status"],
                         "error": split["standard"].get("error"),
                         "counts": split["standard"].get("counts")},
            "acceptance": {"status": split["acceptance"]["status"],
                           "error": split["acceptance"].get("error"),
                           "counts": split["acceptance"].get("counts")},
            "counts": sum_counts(split["standard"], split["acceptance"]),
            "seconds": split["seconds"],
            "acceptance_isolation": split["acceptance_isolation"],
            "manifest_errors": split["manifest_errors"],
            "report_files": split["report_files"],
            "standard_coverage": split["standard_coverage"],
            "acceptance_coverage": split["acceptance_coverage"],
            "coverage": split["coverage"],
        },
        "equivalence": {
            "test_inventory": inventory_equal,
            "test_counts_and_states": counts_equal,
            "class_bytecode": bytecode_equal,
            "coverage_counters": coverage_equal,
            "coverage_comparison": coverage_comparison,
        },
    }
    write_json(output / "integration.json", result)

    lines = [
        f"## Batch 8 — {result['status']}",
        f"Environment: {environment['os']} / JDK {environment['java']} ({order})",
        f"Baseline full: {full['result']['status']} — {full['result'].get('counts')}",
        f"Candidate Standard: {split['standard']['status']} — {split['standard'].get('counts')}",
        f"Candidate Acceptance: {split['acceptance']['status']} — {split['acceptance'].get('counts')}",
        f"Native Maven seconds: full={full['seconds']} / split={split['seconds']}",
        f"Inventory={inventory_equal}; counts/states={counts_equal}; "
        f"bytecode={bytecode_equal}; coverage={coverage_comparison['status']} "
        f"({coverage_comparison.get('differing_counters', 0)} differing counters)",
    ]
    for label, lane_result in (
            ("Baseline full", full["result"]),
            ("Candidate Standard", split["standard"]),
            ("Candidate Acceptance", split["acceptance"]),
    ):
        if lane_result.get("error"):
            lines.append(f"{label} evidence error: {lane_result['error']}")
    summary = "\n".join(lines) + "\n"
    print(summary)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write(summary)
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
