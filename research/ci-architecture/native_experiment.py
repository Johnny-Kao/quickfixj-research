#!/usr/bin/env python3
"""Native reactor experiment; no changes to production sources or upstream required checks."""
import argparse
import hashlib
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

CORE = Path("quickfixj-core")
CONTRACT = "SessionSettingsTest,MessageTest,MessageUtilsTest,SessionTest"
SOURCE = "6f20b7ed1f6b85c2bbe05d5ab6212c9766fd5602"
JACOCO = "0.8.16"


def run_experiment(source, output, mode):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    source, output = source.resolve(), output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    if actual != SOURCE:
        raise RuntimeError(f"Unexpected source: {actual}")
    wrapper = ["cmd.exe", "/d", "/c", "mvnw.cmd"] if os.name == "nt" else ["./mvnw"]
    common = [
        "-B", "-V", "-Dmaven.javadoc.skip=true", "-PskipBundlePlugin,minimal-fix-latest",
        "-Djava.util.logging.config.file=" + (source / CORE / "src/test/resources/logging.properties").as_posix(),
        "-Dhttp.keepAlive=false", "-Dmaven.wagon.http.pool=false",
        "-Dmaven.wagon.httpconnectionManager.ttlSeconds=120",
    ]
    timing = {}

    def run(name, command):
        start = time.monotonic()
        with (output / (name + ".log")).open("w", encoding="utf-8") as log:
            p = subprocess.Popen(command, cwd=source, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace")
            for line in p.stdout:
                print(line, end="", flush=True)
                log.write(line)
            status = p.wait()
        timing[name] = {"seconds": round(time.monotonic() - start, 3), "exit": status}
        (output / "timing.json").write_text(json.dumps(timing, indent=2))
        if status:
            raise RuntimeError(f"{name} failed with exit {status}")

    def mvn(name, *args):
        run(name, wrapper + common + list(args))

    def preserve(phase):
        dest = output / "inventory" / phase
        for report in sorted(source.rglob("target/surefire-reports")):
            if report.is_dir():
                target = dest / report.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(report), str(target))

    def save_coverage(phase):
        target = source / CORE / "target"
        dest = output / "coverage" / phase
        dest.mkdir(parents=True, exist_ok=True)
        for file in (target / "jacoco.exec", target / "site/jacoco/jacoco.xml"):
            if not file.is_file():
                raise RuntimeError(f"Missing coverage: {file}")
            shutil.copy2(file, dest / file.name)

    def reset_coverage():
        for file in source.rglob("target/jacoco.exec"):
            file.unlink()

    (output / "source-sha.txt").write_text(actual)
    run("java-version", ["java", "-version"])
    try:
        if mode == "baseline":
            mvn("full-reactor", "install")
            save_coverage("full")
            preserve("full")
        elif mode in ("standard", "acceptance"):
            if mode == "standard":
                mvn("standard-all-modules", "install", "-DskipAT=true")
            else:
                mvn("build-once", "install", "-DskipTests")
                preserve("build-only")
                reset_coverage()
                mvn("acceptance", "-pl", "quickfixj-core", "-Dtest=AcceptanceTestSuite",
                    "jacoco:prepare-agent", "surefire:test", "jacoco:report")
            preserve(mode)
            save_coverage(mode)
            classes = source / CORE / "target/classes"
            manifest = {p.relative_to(classes).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in sorted(classes.rglob("*.class"))}
            if not manifest:
                raise RuntimeError("Missing compiled Core classes")
            (output / "classes.json").write_text(json.dumps(manifest, sort_keys=True))
        elif mode == "incremental":
            mvn("cold-build", "install", "-DskipTests")
            try:
                mvn("unchanged-rebuild", "install", "-DskipTests")
            except RuntimeError:
                # Control: same source and runner, discard generated outputs only via Maven clean.
                mvn("clean-recovery", "clean", "install", "-DskipTests")
                raise
            # This measures the current incremental-build cost, not an implemented fix.
        elif mode == "reuse":
            # Preserve the native lifecycle for all non-Core tests and generated dependencies.
            # Only separate the acceptance suite after the successful native install.
            mvn("standard-all-modules", "install", "-DskipAT=true")
            preserve("standard")
            save_coverage("standard")
            reset_coverage()
            goals = ["jacoco:prepare-agent", "surefire:test", "jacoco:report"]
            mvn("contract-feedback", "-pl", "quickfixj-core", "-Dtest=" + CONTRACT, *goals)
            preserve("contract")
            save_coverage("contract")
            reset_coverage()
            mvn("acceptance", "-pl", "quickfixj-core", "-Dtest=AcceptanceTestSuite", *goals)
            preserve("acceptance")
            save_coverage("acceptance")
            cli_dir = output / "cli"
            cli_dir.mkdir(exist_ok=True)
            mvn("resolve-jacoco-cli", "-N", "dependency:copy",
                "-Dartifact=org.jacoco:org.jacoco.cli:" + JACOCO + ":jar:nodeps",
                "-DoutputDirectory=" + cli_dir.as_posix())
            jars = list(cli_dir.glob("*nodeps.jar"))
            if len(jars) != 1:
                raise RuntimeError("Expected exactly one JaCoCo CLI")
            merged = source / CORE / "target/jacoco.exec"
            run("merge-execution-data", ["java", "-jar", str(jars[0]), "merge",
                str(output / "coverage/standard/jacoco.exec"),
                str(output / "coverage/acceptance/jacoco.exec"),
                "--destfile", str(merged)])
            mvn("merged-report", "-pl", "quickfixj-core", "jacoco:report")
            save_coverage("merged")
            shutil.rmtree(cli_dir)
        else:
            raise ValueError(mode)
    finally:
        preserve("last-available")
        (output / "timing.json").write_text(json.dumps(timing, indent=2))


def cases(root, phases):
    result = Counter()
    for phase in phases:
        files = sorted((root / "inventory" / phase).rglob("TEST-*.xml"))
        if not files:
            raise ValueError(f"No reports for {phase}")
        for f in files:
            rel = f.relative_to(root / "inventory" / phase)
            module = "/".join(rel.parts[:rel.parts.index("target")]) or "."
            suite = ET.parse(f).getroot()
            entries = suite.findall("testcase")
            if len(entries) != int(suite.attrib["tests"]):
                raise ValueError(f"Incomplete report {f}")
            for c in entries:
                outcome = next((v for v in ("error", "failure", "skipped")
                                if c.find(v) is not None), "pass")
                result[(module, c.get("classname", suite.get("name")),
                        c.attrib["name"], outcome)] += 1
    return result


def coverage(path):
    root = ET.parse(path).getroot()
    return {(p.attrib["name"], f.attrib["name"], int(line.attrib["nr"])):
            tuple(int(line.attrib[k]) for k in ("ci", "cb", "mi", "mb"))
            for p in root.findall("package") for f in p.findall("sourcefile")
            for line in f.findall("line")}


def compare(reference, candidate):
    ref = cases(reference, ["full"])
    current = cases(candidate, ["standard", "acceptance"])
    focused = cases(candidate, ["contract"])
    missing, extra = ref - current, current - ref
    ref_cov = coverage(reference / "coverage/full/jacoco.xml")
    cur_cov = coverage(candidate / "coverage/merged/jacoco.xml")
    if not ref_cov or not cur_cov:
        raise ValueError("Empty coverage inventory")
    loss = [k for k, v in ref_cov.items()
            if k not in cur_cov or any(cur_cov[k][i] < v[i] for i in (0, 1))]
    changed = [k for k in ref_cov.keys() | cur_cov.keys() if ref_cov.get(k) != cur_cov.get(k)]
    outcome = {
        "reference_cases": sum(ref.values()), "candidate_cases": sum(current.values()),
        "missing_cases": sum(missing.values()), "extra_cases": sum(extra.values()),
        "missing_example": list(missing.items())[:20], "extra_example": list(extra.items())[:20],
        "contract_cases": sum(focused.values()), "contract_unexpected": sum((focused-ref).values()),
        "coverage_source_lines_reference": len(ref_cov), "coverage_source_lines_merged": len(cur_cov),
        "coverage_different_lines": len(changed), "coverage_loss_lines": len(loss),
        "coverage_loss_example": loss[:20],
    }
    outcome["inventory_pass"] = not missing and not extra and not (focused-ref)
    outcome["coverage_no_loss"] = not loss and ref_cov.keys() == cur_cov.keys()
    outcome["coverage_exact_counters"] = not changed
    outcome["reference_timing"] = json.loads((reference / "timing.json").read_text())
    outcome["candidate_timing"] = json.loads((candidate / "timing.json").read_text())
    return outcome


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["baseline", "reuse", "incremental", "standard", "acceptance", "compare"], required=True)
    p.add_argument("--source", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--reference", type=Path)
    p.add_argument("--candidate", type=Path)
    args = p.parse_args()
    if args.mode == "compare":
        result = compare(args.reference, args.candidate)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["inventory_pass"] and result["coverage_no_loss"] else 1)
    run_experiment(args.source, args.output, args.mode)
